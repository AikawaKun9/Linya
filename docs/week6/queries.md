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