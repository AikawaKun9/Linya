# Week 6 queries

## 1. Staff dashboard: one join (FR-03, FR-09)

```sql
SELECT t.id, v.name AS person, s.name AS service, t.service_id,
       w.number AS window_number, t.is_priority, t.status, t.created_at
FROM tickets t
JOIN visitors v     ON v.id = t.visitor_id
JOIN services s     ON s.id = t.service_id
LEFT JOIN windows w ON w.id = t.window_id
WHERE t.status IN ('waiting', 'called')
  AND (CAST(:service_id AS integer) IS NULL OR t.service_id = :service_id)
ORDER BY (t.status = 'called') DESC, t.is_priority DESC, t.created_at, t.id
```

| | SELECT statements for one dashboard load | Tickets on the page |
| --- | --- | --- |
| Before (lazy loading) | 9 | 5 |
| After (one join) | 3 | 8 |

The "before" count grew with every ticket (the N+1 problem). After the join it stays constant when I add more tickets.

**Row-count check:** `SELECT count(*) FROM tickets WHERE status IN ('waiting','called')` returned 8, and the dashboard showed 8 rows with all services selected. 

I used a LEFT JOIN to `windows` because a ticket has no window until it is called, and an inner join would have hidden every waiting ticket.


## 2. Position in line: window function (FR-02)

```sql
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (PARTITION BY service_id
                              ORDER BY is_priority DESC, created_at, id) AS position,
           COUNT(*)     OVER (PARTITION BY service_id)                   AS in_line
    FROM tickets
    WHERE status = 'waiting'
)
SELECT position, in_line FROM line WHERE id = :ticket_id
```

- `PARTITION BY service_id` restarts the numbering for each service's line.
- `ORDER BY is_priority DESC, created_at, id` follows my priority-lane rule, then first come first served, with `id` breaking ties.
- The CTE is needed because `WHERE` runs before window functions. Without it, the filter would leave one row and every ticket would be number 1.
- Only waiting tickets are numbered, so called, served and left tickets are not counted.

**Check:** I made 3 tickets for one service (9, 10, 11), with ticket 11 as priority. My place showed you'r next for ticket 11, "You are number 2 of 3 in line (Ticket 9)", and "You are number 3 of 3 in line (Ticket 10)" , which matches the order from `SELECT ... ORDER BY is_priority DESC, created_at, id`. After I called and served tickets, the numbers behind them dropped within 10 seconds.