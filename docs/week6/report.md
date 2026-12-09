# Linya: Week 6 report

## 1. Title details

| | |
| --- | --- |
| **App** | Linya, a queue system for the campus registrar |
| **Setting** | Campus registrar (Transcript of Records and other requests) |
| **Student** | Winchester Dela Vega |
| **Student ID** | 2024-0673 |
| **Section** | [  ] |
| **Date** | December 9, 2026 |
| **Pull request** | https://github.com/AikawaKun9/Linya/pull/6 |

## 2. Plan

Before writing code I listed the questions my app must answer, who asks them, and the API endpoints, each tied to a requirement ID: [plan.md](plan.md). The API is documented in [docs/api.md](../api.md).

## 3. Queries

**Staff dashboard: one join (FR-03, FR-09).** In Week 4 the dashboard loaded the tickets and then one visitor per ticket: 9 SELECTs for 5 tickets (the N+1 problem). It is now one join over `tickets`, `visitors`, `services` and a LEFT JOIN to `windows` (a waiting ticket has no window yet). After the change one page load runs 3 SELECTs, and the number does not grow when I add tickets.

```sql
SELECT t.id, v.name AS person, s.name AS service, t.service_id,
       w.number AS window_number, t.is_priority, t.status, t.created_at
FROM tickets t
JOIN visitors v     ON v.id = t.visitor_id
JOIN services s     ON s.id = t.service_id
LEFT JOIN windows w ON w.id = t.window_id
WHERE t.status IN ('waiting', 'called')
ORDER BY (t.status = 'called') DESC, t.is_priority DESC, t.created_at, t.id
```

![Staff dashboard](screenshots/dashboard.png)

**Position in line: window function (FR-02).** `ROW_NUMBER() OVER (PARTITION BY service_id ...)` numbers each service's line, priority first and then oldest, and `COUNT(*) OVER` gives the total. A CTE is needed, because `WHERE` runs before window functions: filtering to one ticket in the same query would make every ticket number 1.

```sql
WITH line AS (
    SELECT id,
           ROW_NUMBER() OVER (PARTITION BY service_id
                              ORDER BY is_priority DESC, created_at, id) AS position,
           COUNT(*)     OVER (PARTITION BY service_id) AS in_line
    FROM tickets WHERE status = 'waiting'
)
SELECT position, in_line FROM line WHERE id = :ticket_id
```

![My place](screenshots/my-place.png)

**Daily summary: GROUP BY, FILTER and a CTE (FR-06).** One row per Philippine day with joined, served, no-show and left counts. `100.0` makes the percentage decimal, because integer division would turn 55/64 into 0.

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

**Today by service: LEFT JOIN (FR-06).** Every service is listed, even one with no tickets today, because the date condition is in `ON` and not `WHERE` (in `WHERE` it would turn the LEFT JOIN back into an inner join). It also gives the average wait and the average time at the window.

```sql
SELECT s.name, COUNT(t.id) AS tickets,
       AVG(t.called_at - t.created_at)  AS avg_wait,
       AVG(t.finished_at - t.called_at) AS avg_service
FROM services s
LEFT JOIN tickets t ON t.service_id = s.id
 AND (t.created_at AT TIME ZONE 'Asia/Manila')::date = (now() AT TIME ZONE 'Asia/Manila')::date
GROUP BY s.name ORDER BY tickets DESC, s.name
```

**Waiting longer than average: scalar subquery (FR-03).** The inner query returns one value, the average wait of tickets called so far, and the dashboard shows a "Waiting long" badge on waiting tickets older than that.

```sql
t.status = 'waiting' AND t.created_at < now() - (
    SELECT AVG(called_at - created_at) FROM tickets WHERE called_at IS NOT NULL)
```

**People who left before being served: GROUP BY and HAVING (FR-14).** This is the report my staff persona wants: per service per day, only for days when somebody left.

```sql
SELECT (t.created_at AT TIME ZONE 'Asia/Manila')::date AS day, s.name AS service,
       COUNT(*) AS joined,
       COUNT(*) FILTER (WHERE t.status = 'left') AS left_queue,
       ROUND(100.0 * COUNT(*) FILTER (WHERE t.status = 'left') / COUNT(*), 1) AS left_pct
FROM tickets t JOIN services s ON s.id = t.service_id
GROUP BY 1, s.name
HAVING COUNT(*) FILTER (WHERE t.status = 'left') > 0
ORDER BY day DESC, left_queue DESC, s.name LIMIT 20
```

![Reports page](screenshots/reports.png)

## 4. Correctness

I checked the reports by hand on a small dataset I could count: I created five tickets, served some and let one leave, worked out the numbers on paper, and compared them with the Reports page.

| Query | Expected (by hand) | Actual (Reports page) | Match? |
| --- | --- | --- | --- |
| Daily summary, today | joined 5, served 3, no-show 0, left 1, served % 60.0 | joined 5, served 3, no-show 0, left 1, served % 60.0 | [ ✅ ] |
| Today by service | Enrollment concerns 2, Submit requirements 3, Transcript of Records 0, Certificates 0 | Enrollment concerns 3	
Submit requirements	2	
Certificates (enrollment, good moral, etc.)	0	
Transcript of Records (TOR)	0	 | [ ✅ ] |
| People who left, today | 1 person left, from Enrollment concerns | 1 | [ ✅ ] |

## 5. Concurrency

Without a lock, two staff pressing Call next at the same moment can both read the same oldest waiting ticket before either one saves, so one person is called twice and the next person is skipped. I tested it with two psql terminals. With a plain `SELECT ... FOR UPDATE`, the second terminal hung until I ran `ROLLBACK;` in the first, and then returned the same ticket. With `FOR UPDATE SKIP LOCKED`, terminal 1 returned ticket #3 and held its lock, and terminal 2 did not wait and returned the next ticket, #1.

![Terminal 2 waiting](screenshots/lock-wait.png)
![SKIP LOCKED](screenshots/skip-locked.png)

`call_next()` in `queries.py` uses `with_for_update(skip_locked=True)`, so the staff page and the API are equally safe, and `commit()` releases the lock.

**A race in my own setting:** two students joining with the same new student ID at the same moment. Both requests find no visitor and both try to create one, but the `UNIQUE` constraint on `visitors.student_id` refuses the second. The web form shows a friendly message, and the API answers 409. The two races are protected by different things: a row lock for Call next, and a UNIQUE constraint for the join. Full notes: [concurrency.md](concurrency.md)

## 6. Performance

I filled my development database with about 400,000 test tickets over 90 days and measured the waiting line for one service with `EXPLAIN ANALYZE`, before and after adding the partial composite index `ix_tickets_waiting` (migration `9a7bb1cc31a7_add_ticket_indexes.py`, which also adds indexes on `visitor_id` and `created_at`).

| | Before | After |
| --- | --- | --- |
| Scan | Parallel Seq Scan (2 workers) | Index Only Scan on `ix_tickets_waiting` |
| Rows removed by the filter | about 133,000 per process | none |
| Sort step | Yes | No |
| Planning time | 3.085 ms | 0.238 ms |
| Execution time | 31.152 ms | 0.191 ms |
| Rows returned | 538 | 538 |

![Before](screenshots/seq-scan.png)
![After](screenshots/index-scan.png)

The query became about 160 times faster and returned the same 538 rows. The sort step disappeared because the index is already in `created_at, id` order, which is my queue order. `Heap Fetches: 0` shows the index alone answered the query, because I included `id` in it. The index is partial (waiting rows only), so it stays small as old tickets pile up. Each index also costs disk space and slows inserts a little, so I only claim this one measurement. Full notes: [performance.md](performance.md)

## 7. API

| Method and path | Purpose | Success | Errors |
| --- | --- | --- | --- |
| `GET /api/v1/services` | List active services | 200 | 405 |
| `GET /api/v1/windows` | List windows (my own resource) | 200 | 405 |
| `GET /api/v1/windows/{id}` | One window | 200 | 404 |
| `POST /api/v1/windows` | Add a window | 201 | 400, 409, 422 |
| `GET /api/v1/tickets` | List tickets, filtered and paged | 200 | 400 |
| `GET /api/v1/tickets/{id}` | One ticket with its position | 200 | 404 |
| `POST /api/v1/tickets` | Join the queue | 201 | 400, 409, 422 |
| `PATCH /api/v1/tickets/{id}` | Serve, mark no-show or leave | 200 | 404, 409, 422 |
| `DELETE /api/v1/tickets/{id}` | Remove a ticket made by mistake | 204 | 404 |
| `POST /api/v1/services/{id}/call-next` | Call the next ticket for a service | 200 | 404, 409, 422 |

Every error has the same JSON shape (`title`, `status`, and `errors` for field problems), including wrong URLs and methods under `/api/v1`, while my HTML pages keep Flask's normal error pages. Three decisions I made:

- **Ticket JSON never includes a name or student ID.** There is no login until Week 11 and the API is open, so I keep the minimum data (RA 10173).
- **`PATCH` cannot set `called`.** Calling needs a window and the row lock, so it only happens through `call-next`.
- **Lists are limited and ordered.** At most 100 items, waiting tickets priority first and then oldest, with `id` as a tiebreaker, so paging is stable.

Full documentation with real success and error examples: [docs/api.md](../api.md)

![A success response](screenshots/api-success.png)
![An error response](screenshots/api-error.png)

## 8. Tests

I tested every endpoint with a Bruno collection ([linya-api](linya-api/)): 25 requests with 40 checks, a success and a failure request for every endpoint, covering status codes, response fields and the `Location` header. Requests save ids (`ticket_id`, `priority_id`, `called_id`, `window_id`) so the collection runs in order: create, read, leave, call next, serve, delete, then check the 404. Every check passes in the Bruno runner. I used Bruno instead of Postman because Postman would not open on my laptop, and Thunder Client's free version locked the collection import.

![Bruno runner](screenshots/test.png)
![Bruno runner](screenshots/test1.png)

## 9. Reflection

**Hardest this week:** the tools, more than the SQL. Postman would not open, Thunder Client's free version blocked importing a collection, and I had to switch to Bruno. PowerShell also mangled the quotes in my `curl` command, so the API received a broken body and correctly answered 400. A few times I typed a command at the wrong prompt, such as a `curl` command inside psql. The part I understood slowest was why the position query needs a CTE: `WHERE` runs before window functions, so filtering in the same query would make every ticket number 1.

**One thing I would change in my API before my Flutter app uses it:** anyone can list, change or delete any ticket, because there is no login. Before the app uses it, a student should only be able to read and leave their own ticket, so I would add authentication (planned for Week 11) and a ticket token returned when the ticket is created. I would also compute the positions of a whole list in one window-function query, because `ticket_json` currently calls `queue_position` once per ticket.

## 10. Declaration

For this Week 6 activity I used Claude (an AI assistant) to help plan the queries and endpoints, write and adapt the SQL (the join, window function, reports, subquery and locking query), the Flask API blueprint, `docs/api.md`, the Bruno test collection files and the demo plan, explain the errors I ran into, and draft parts of this report. I decided how it fits my own setting (no email, priority first, windows as my own resource), ran every query, test and command myself, took the screenshots, and checked each result.