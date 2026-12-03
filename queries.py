"""SQL queries for the queue, written with text() and named parameters."""
from sqlalchemy import func, text

from models import Ticket, db

WAITING_LIST = text("""
    SELECT t.id,
           v.name       AS person,
           s.name       AS service,
           t.service_id,
           w.number     AS window_number,
           t.is_priority,
           t.status,
           t.created_at,
           (t.status = 'waiting'
            AND t.created_at < now() - (
                SELECT AVG(called_at - created_at)
                FROM tickets
                WHERE called_at IS NOT NULL
            )) AS waiting_long
    FROM tickets t
    JOIN visitors v     ON v.id = t.visitor_id
    JOIN services s     ON s.id = t.service_id
    LEFT JOIN windows w ON w.id = t.window_id
    WHERE t.status IN ('waiting', 'called')
      AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
    ORDER BY (t.status = 'called') DESC, t.is_priority DESC, t.created_at, t.id
""")


def waiting_list(service_id=None):
    return db.session.execute(WAITING_LIST, {"service_id": service_id}).mappings().all()


POSITION = text("""
    WITH line AS (
        SELECT id,
               ROW_NUMBER() OVER (PARTITION BY service_id
                                  ORDER BY is_priority DESC, created_at, id) AS position,
               COUNT(*)     OVER (PARTITION BY service_id)                   AS in_line
        FROM tickets
        WHERE status = 'waiting'
    )
    SELECT position, in_line FROM line WHERE id = :ticket_id
""")


def queue_position(ticket_id):
    """Return (position, in_line) for a waiting ticket, or (None, None) if it is not waiting."""
    row = db.session.execute(POSITION, {"ticket_id": ticket_id}).first()
    return (row.position, row.in_line) if row else (None, None)


DAILY_SUMMARY = text("""
    WITH daily AS (
        SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
               COUNT(*)                                     AS joined,
               COUNT(*) FILTER (WHERE status = 'served')    AS served,
               COUNT(*) FILTER (WHERE status = 'no-show')   AS no_show,
               COUNT(*) FILTER (WHERE status = 'left')      AS left_queue
        FROM tickets
        GROUP BY 1
    )
    SELECT day, joined, served, no_show, left_queue,
           ROUND(100.0 * served / joined, 1) AS served_pct
    FROM daily
    ORDER BY day DESC
    LIMIT 7
""")


def daily_summary():
    return db.session.execute(DAILY_SUMMARY).mappings().all()


SERVICES_TODAY = text("""
    SELECT s.name,
           COUNT(t.id)                          AS tickets,
           AVG(t.called_at - t.created_at)      AS avg_wait,
           AVG(t.finished_at - t.called_at)     AS avg_service
    FROM services s
    LEFT JOIN tickets t
           ON t.service_id = s.id
          AND (t.created_at AT TIME ZONE 'Asia/Manila')::date
              = (now() AT TIME ZONE 'Asia/Manila')::date
    GROUP BY s.name
    ORDER BY tickets DESC, s.name
""")


def services_today():
    return db.session.execute(SERVICES_TODAY).mappings().all()


LEFT_REPORT = text("""
    SELECT (t.created_at AT TIME ZONE 'Asia/Manila')::date              AS day,
           s.name                                                       AS service,
           COUNT(*)                                                     AS joined,
           COUNT(*) FILTER (WHERE t.status = 'left')                    AS left_queue,
           ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'left')
                 / COUNT(*), 1)                                         AS left_pct
    FROM tickets t
    JOIN services s ON s.id = t.service_id
    GROUP BY 1, s.name
    HAVING COUNT(*) FILTER (WHERE t.status = 'left') > 0
    ORDER BY day DESC, left_queue DESC, s.name
    LIMIT 20
""")


def left_report():
    """FR-14: how many people left before being served, per service per day."""
    return db.session.execute(LEFT_REPORT).mappings().all()


def call_next(window, service_id=None):
    """Call the next waiting ticket: priority first, then the oldest.

    FOR UPDATE SKIP LOCKED locks the row we pick, so two staff pressing the
    button at the same moment get two different tickets, never the same one.
    """
    stmt = (db.select(Ticket)
            .where(Ticket.status == "waiting")
            .order_by(Ticket.is_priority.desc(), Ticket.created_at, Ticket.id)
            .limit(1)
            .with_for_update(skip_locked=True))
    if service_id:
        stmt = stmt.where(Ticket.service_id == service_id)
    t = db.session.scalars(stmt).first()
    if t is None:
        return None
    t.status = "called"
    t.window = window
    t.called_at = func.now()  # the database fills in the time
    db.session.commit()       # commit releases the lock
    return t