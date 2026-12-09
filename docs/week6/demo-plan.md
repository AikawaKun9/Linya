# Demo plan: 7 minutes (web app and API)

| Time | Part | What I will show |
| --- | --- | --- |
| 1 min | **Problem** | The registrar queue, my personas Eddie and Ms. Elena, the problem, and my MVP |
| 2 min | **User flow** | Join the queue on a phone-width screen, see "You are number N of M" on My place, then call and serve a ticket on the staff page, choosing a window |
| 1 min | **Data** | My ERD, one row in psql, and the Reports page |
| 2 min | **API** | Run my Bruno collection (every test green), then send one request that must fail (a 422 or a 409) |
| 1 min | **Code** | One query or route, explained in my own words: `queue_position()` or `call_next()` |

**For 16 December I add 2 to 3 minutes** for the Flutter app, and the fixes from the feedback I get.

## Failure plan

- Start Docker, check `docker compose ps` says healthy, and run `flask --app app seed` before my turn.
- Have 4 or 5 tickets ready (one priority) and Window 5 already added or removed, so request 22 behaves.
- Keep screenshots of the dashboard, My place, the Reports page, the Bruno results and the restart test ready in case the network or Docker fails.

## Questions I might get, and my answers

*Data: why these tables, and what happens on delete?* Four tables: `visitors` (a name and an optional student ID, no email, to keep only the minimum data), `services`, `windows`, and `tickets`, one row per visit. Every foreign key uses RESTRICT, so I cannot delete a service, window or visitor that old tickets still point to, which protects the history.

*Queries: walk me through the join, and where is your index used?* The dashboard query reads each ticket together with its visitor's name and its service name (two inner joins), and uses a LEFT JOIN to `windows`, because a waiting ticket has no window yet and an inner join would hide it. It replaces one extra query per ticket (the N+1 problem). The index `ix_tickets_waiting` is partial (waiting rows only) and composite (`service_id`, `created_at`, `id`), so the waiting line for one service is an Index Only Scan with no sort.

*Concurrency: what if two staff press Call next at the same moment?* `call_next` selects the next waiting ticket with `FOR UPDATE SKIP LOCKED`. The first request locks its row, the second skips it and gets the next ticket, and `commit()` releases the lock.

*API design: why this status code, why PATCH and not PUT?* PATCH changes part of a ticket (its status), while PUT would replace the whole ticket. 400 means the body cannot be read, 422 means it is valid JSON with a wrong value, and 409 means the request contradicts the ticket's current state, like leaving twice.

*Validation: what stops bad data if someone skips your form?* Flask checks every field again, and the database refuses anything my code misses: CHECK for the status and the student ID format, UNIQUE for the student ID, foreign keys for services and windows.

*Process: show the issue, branch and pull request.* On GitHub, in the Linya repository, I open the Week 6 issue, the `feature/week6-api` branch and the merged pull request with its commits.

I will rehearse this once with a timer.