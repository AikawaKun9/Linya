"""SQL queries for the queue, written with text() and named parameters."""
from sqlalchemy import text

from models import db

WAITING_LIST = text("""
    SELECT t.id,
           v.name       AS person,
           s.name       AS service,
           t.service_id,
           w.number     AS window_number,
           t.is_priority,
           t.status,
           t.created_at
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