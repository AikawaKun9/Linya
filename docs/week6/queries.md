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

**Check:** I made 3 tickets for one service (#9, #10 and #11), with #11 as priority. My place showed "You're next!" for #11, "You are number 2 of 3 in line" for #9 and "You are number 3 of 3 in line" for #10, which matches the order from `SELECT ... ORDER BY is_priority DESC, created_at, id`. After I called and served tickets, the numbers behind them dropped within 10 seconds.


## 3. Daily summary: GROUP BY, FILTER and a CTE (FR-06)

```sql
WITH daily AS (
    SELECT (created_at AT TIME ZONE 'Asia/Manila')::date AS day,
           COUNT(*) AS joined,
           COUNT(*) FILTER (WHERE status = 'served')  AS served,
           COUNT(*) FILTER (WHERE status = 'no-show') AS no_show,
           COUNT(*) FILTER (WHERE status = 'left')    AS left_queue
    FROM tickets GROUP BY 1
)
SELECT day, joined, served, no_show, left_queue,
       ROUND(100.0 * served / joined, 1) AS served_pct
FROM daily ORDER BY day DESC LIMIT 7
```

## 4. Today by service: LEFT JOIN (FR-06)

The date condition is in `ON`, not `WHERE`, so services with no tickets today still appear.

## 5. Waiting longer than average: scalar subquery (FR-03)

`t.status = 'waiting' AND t.created_at < now() - (SELECT AVG(called_at - created_at) FROM tickets WHERE called_at IS NOT NULL)`

## 6. People who left before being served: GROUP BY and HAVING (FR-14)

This is the report my staff persona wants. `HAVING` keeps only the days and services where someone left.

## Check by hand

I created five tickets today, served three, let one leave, and left one waiting. I worked out the expected numbers on paper first, then read the Reports page.

| Query | Expected (by hand) | Actual (Reports page) | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 5, served 3, no-show 0, left 1, served % 60.0 | joined 5, served 3, no-show 0, left 1, served % 60.0 | [ ✅ ] |
| Today by service | Enrollment concerns 2, Submit requirements 3, Transcript of Records 0, Certificates 0 | Enrollment concerns 3	
Submit requirements	2	
Certificates (enrollment, good moral, etc.)	0	
Transcript of Records (TOR)	0	 | [ ✅ ] |
| People who left, today | 1 person left, from Enrollment concerns | 1 | [ ✅ ] |