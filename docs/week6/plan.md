# Week 6 plan: queries and API

## 1a. Questions the app asks

| Question | Who asks | Requirement | Kind of query |
| --- | --- | --- | --- |
| Who is waiting, with name, service, window and priority? | Staff (Ms. Elena) | FR-03, FR-09 | JOIN of four tables |
| What number am I, out of how many in my line? | Student (Eddie) | FR-02 | Window function (priority first) |
| How many joined, were served, no-show or left each day? | Registrar head and staff | FR-06 | Aggregate with FILTER, in a CTE |
| Which services had tickets today, including ones with none? | Staff | FR-06 | LEFT JOIN with GROUP BY |
| Who has waited longer than average? | Staff | FR-03 | Scalar subquery |
| How many people left before being served, per service per day? (my staff persona's report) | Staff | FR-14 | GROUP BY with FILTER |

## 1b. API endpoints

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /api/v1/services` | List active services | 200 | | FR-01 |
| `GET /api/v1/windows` | List windows (my setting's own resource) | 200 | | FR-08 |
| `POST /api/v1/windows` | Add a window | 201 | 400, 422 | FR-08 |
| `GET /api/v1/tickets?status=waiting&service_id=1` | List tickets, filtered and paged | 200 | 400 | FR-03, FR-09 |
| `POST /api/v1/tickets` | Join the queue (name, optional student_id, service_id, is_priority) | 201 | 400, 422 | FR-01, FR-11 |
| `GET /api/v1/tickets/{id}` | One ticket with its position | 200 | 404 | FR-02 |
| `PATCH /api/v1/tickets/{id}` | Change status (serve, no-show, leave) | 200 | 404, 409, 422 | FR-03, FR-10 |
| `DELETE /api/v1/tickets/{id}` | Remove a mistaken ticket | 204 | 404 | FR-13 |
| `POST /api/v1/services/{id}/call-next` | Call the next waiting ticket for a service, with a window | 200 | 404, 409, 422 | FR-03, FR-08 |