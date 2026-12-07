# Linya API

Base URL (development): `http://127.0.0.1:5000/api/v1`

## Conventions

- JSON in and out. Send `Content-Type: application/json` with every request body.
- Keys are `snake_case`. Dates are ISO 8601 with a time zone (UTC), for example `2026-12-05T08:06:07+00:00`.
- Lists are limited (default 20, at most 100) and in a stable order: waiting tickets come out **priority first, then oldest**; other statuses come out newest first.
- There is no login yet (planned for Week 11). Tickets never include a person's name or student ID.
- Every error has the same shape: `{"title": "...", "status": 422, "errors": {"field": "message"}}`. `errors` appears only for field problems.

| Status | Meaning |
| --- | --- |
| 200 OK | Success |
| 201 Created | Something was created; the `Location` header points to it |
| 204 No Content | Success with an empty body |
| 400 Bad Request | The body is not a JSON object, or a query value cannot be read |
| 404 Not Found | The URL or the id does not exist |
| 405 Method Not Allowed | The URL exists, but not for that method |
| 409 Conflict | Valid request, but it contradicts the current state |
| 422 Unprocessable Entity | Valid JSON, but a value is wrong (field errors are listed) |
| 500 Internal Server Error | Something broke on the server (details stay in the server log) |

## Endpoints

| Method and path | Purpose | Success | Errors | Requirement |
| --- | --- | --- | --- | --- |
| `GET /services` | List active services | 200 | 405 | FR-01 |
| `GET /windows` | List windows | 200 | 405 | FR-08 |
| `GET /windows/{id}` | One window | 200 | 404 | FR-08 |
| `POST /windows` | Add a window | 201 | 400, 409, 422 | FR-08 |
| `GET /tickets` | List tickets, filtered and paged | 200 | 400 | FR-03, FR-09 |
| `GET /tickets/{id}` | One ticket with its position | 200 | 404 | FR-02 |
| `POST /tickets` | Join the queue | 201 | 400, 409, 422 | FR-01, FR-11 |
| `PATCH /tickets/{id}` | Serve, mark no-show, or leave | 200 | 404, 409, 422 | FR-03, FR-10 |
| `DELETE /tickets/{id}` | Remove a ticket made by mistake | 204 | 404 | FR-13 |
| `POST /services/{id}/call-next` | Call the next waiting ticket for a service | 200 | 404, 409, 422 | FR-03, FR-08 |

### A ticket

```json
{ "id": 57, "status": "waiting", "is_priority": false, "service_id": 1,
  "service": "Transcript of Records (TOR)", "window": null, "position": 4, "in_line": 4,
  "created_at": "2026-12-05T08:06:07+00:00", "called_at": null }
```

`position` and `in_line` are only filled in while the status is `waiting`. They are computed with a window function, priority first, and are never stored.

---

### GET /services

Lists the active services.

**200 OK**

```json
[  
  { "avg_minutes": 10, "id": 2, "name": "Certificates (enrollment, good moral, etc.)" },
  { "avg_minutes": 10, "id": 3, "name": "Enrollment concerns" },
  { "avg_minutes": 5, "id": 4, "name": "Submit requirements" },
  { "avg_minutes": 15, "id": 1, "name": "Transcript of Records (TOR)" }
]
```

**405 Method Not Allowed** (for example `DELETE /services`)

```json
{ 
    "status": 405, 
    "title": "Method Not Allowed" 
}

```

### GET /windows

Lists the windows, by number.

**200 OK**

```json
[
  { "id": 1, "number": 1 },
  { "id": 2, "number": 2 },
  { "id": 3, "number": 3 },
  { "id": 4, "number": 4 }, 
  { "id": 5, "number": 5 }
]
```

**405 Method Not Allowed** (for example `DELETE /windows`)

```json
{ 
    "status": 405, 
    "title": "Method Not Allowed" 
}
```

### GET /windows/{id}

**200 OK**

```json
  { "id": 1, "number": 1 }
  { "id": 2, "number": 2 }
  { "id": 3, "number": 3 }
  { "id": 4, "number": 4 }
  { "id": 5, "number": 5 }
```

**404 Not Found** (for example `/windows/99999`)

```json
{ 
    "status": 404, 
    "title": "Not Found"
}
```

### POST /windows

Adds a window.

**Body**

```json
{ 
    "number": 6 
}
```

`number` is required, a whole number from 1 to 99, and must not exist yet.

**201 Created** · `Location: /api/v1/windows/5`

```json
{ 
    "id": 6, 
    "number": 6 
}
```

**422 Unprocessable Entity** (body `{"number": 0}`)

```json
{ 
    "errors": { 
      "number": "Required whole number from 1 to 99." 
    },
    "status": 422,
    "title": "Invalid window."
}
```

**409 Conflict** (the window already exists)

```json
{ 
    "status": 409, 
    "title": "Window 6 already exists." 
}
```

**400 Bad Request** (no JSON body)

```json
{ 
    "status": 400, 
    "title": "Body must be a JSON object." 
}
```

### GET /tickets

Lists tickets with one status.

| Query parameter | Meaning |
| --- | --- |
| `status` | `waiting` (default), `called`, `served`, `no-show` or `left` |
| `service_id` | Only tickets for this service |
| `limit` | 1 to 100, default 20 |
| `offset` | Where to start, default 0 |

**200 OK** (`GET /tickets?status=waiting&service_id=1&limit=2`)

```json
{
  "items": [
    {
      "called_at": null,
      "created_at": "2026-12-07T00:19:55.259461+00:00",
      "id": 20,
      "in_line": 14,
      "is_priority": true,
      "position": 1,
      "service": "Transcript of Records (TOR)",
      "service_id": 1,
      "status": "waiting",
      "window": null
    },
    {
      "called_at": null,
      "created_at": "2026-12-03T12:01:30.151263+00:00",
      "id": 3,
      "in_line": 14,
      "is_priority": false,
      "position": 2,
      "service": "Transcript of Records (TOR)",
      "service_id": 1,
      "status": "waiting",
      "window": null
    }
  ],
  "limit": 2,
  "offset": 0,
  "total": 14
}
```

**400 Bad Request** (`GET /tickets?status=nope`)

```json
{
  "status": 400,
  "title": "Unknown status 'nope'."
}
```

### GET /tickets/{id}

**200 OK**: a ticket, as shown above.
```json
{
  "called_at": null,
  "created_at": "2026-12-03T12:01:30.151263+00:00",
  "id": 3,
  "in_line": 14,
  "is_priority": false,
  "position": 2,
  "service": "Transcript of Records (TOR)",
  "service_id": 1,
  "status": "waiting",
  "window": null
}
```

**404 Not Found** (`/tickets/99999`)

```json
{
  "status": 404,
  "title": "Not Found"
}
```

### POST /tickets

Joins the queue.

**Body**

```json
{ "name": "Magic", "student_id": "2024-1234", "service_id": 1, "is_priority": false }
```

`name` is required (up to 80 characters). `student_id` is optional and must look like `YYYY-####`. `service_id` is required and must be an active service. `is_priority` is optional (true or false, default false).

**201 Created** · `Location: /api/v1/tickets/21`

```json
{
  "called_at": null,
  "created_at": "2026-12-07T00:43:21.919352+00:00",
  "id": 21,
  "in_line": 15,
  "is_priority": false,
  "position": 15,
  "service": "Transcript of Records (TOR)",
  "service_id": 1,
  "status": "waiting",
  "window": null
}
```

**422 Unprocessable Entity** (body `{}`)

```json
{
  "errors": {
    "name": "Required, up to 80 characters.",
    "service_id": "Required whole number."
  },
  "status": 422,
  "title": "Invalid ticket."
}
```

**400 Bad Request** (no JSON body)

```json
{
  "status": 400,
  "title": "Body must be a JSON object."
}
```

**409 Conflict**: rare. Two requests with the same *new* `student_id` arrived at the same instant, and the database accepted only one (the `student_id` column is UNIQUE). Send the request again and it succeeds. Sending the same `student_id` one request after another is not an error: both get `201`, and both tickets belong to the same visitor.

### PATCH /tickets/{id}

Changes a ticket's status. Allowed changes: `waiting` to `left`; `called` to `served`, `no-show` or `left`. Calling a ticket is not allowed here, because it needs a window and a row lock: use `call-next`.

**Body**

```json
{ "status": "left" }

{ "status": "served" }

{ "status": "no-show" }
```

**200 OK**: the ticket with its new status.

```json
{
  "called_at": null,
  "created_at": "2026-12-07T00:43:21.919352+00:00",
  "id": 21,
  "in_line": null,
  "is_priority": false,
  "position": null,
  "service": "Transcript of Records (TOR)",
  "service_id": 1,
  "status": "left",
  "window": null
}

{
  "called_at": "2026-12-07T01:00:32.293601+00:00",
  "created_at": "2026-12-03T12:01:30.151263+00:00",
  "id": 3,
  "in_line": null,
  "is_priority": false,
  "position": null,
  "service": "Transcript of Records (TOR)",
  "service_id": 1,
  "status": "served",
  "window": 1
}

{
  "called_at": "2026-12-07T00:57:57.084146+00:00",
  "created_at": "2026-12-07T00:19:55.259461+00:00",
  "id": 20,
  "in_line": null,
  "is_priority": true,
  "position": null,
  "service": "Transcript of Records (TOR)",
  "service_id": 1,
  "status": "no-show",
  "window": 1
}
```

**409 Conflict** (sending `left` twice)

```json
{
  "status": 409,
  "title": "Cannot go from left to left."
}
```

**422 Unprocessable Entity** (body `{"status": "nope"}`)

```json
{
  "errors": {
    "status": "Must be one of ['called', 'left', 'no-show', 'served', 'waiting']."
  },
  "status": 422,
  "title": "Invalid change."
}
```

**404 Not Found**: the ticket does not exist.

```json
{
  "status": 404,
  "title": "Not Found"
}
```

### DELETE /tickets/{id}

Permanently removes a ticket made by mistake. If it was the visitor's last ticket, the visitor is removed too, so no personal data is kept without a purpose. To leave the queue normally, use `PATCH` with `left`.

**204 No Content**: empty body.

**404 Not Found** (deleting the same ticket again)

```json
{
  "status": 404,
  "title": "Not Found"
}
```

### POST /services/{id}/call-next

Calls the next waiting ticket for this service: priority first, then the oldest. It uses `FOR UPDATE SKIP LOCKED`, so two staff pressing it at the same moment get two different tickets.

**Body**

```json
{ "window": 1 }
```

**200 OK**: the ticket, now `called`, with `"window": 1` and `called_at` filled in.

```json
{
  "called_at": "2026-12-07T00:57:57.084146+00:00",
  "created_at": "2026-12-07T00:19:55.259461+00:00",
  "id": 20,
  "in_line": null,
  "is_priority": true,
  "position": null,
  "service": "Transcript of Records (TOR)",
  "service_id": 1,
  "status": "called",
  "window": 1
}
```

**422 Unprocessable Entity** (an unknown window)

```json
{
  "errors": {
    "window": "Required. Must be an existing window number."
  },
  "status": 422,
  "title": "Invalid window."
}
```

**409 Conflict** (nobody is waiting for this service)

```json
{
  "status": 409,
  "title": "No one is waiting for this service."
}
```

**404 Not Found**: the service does not exist. **400 Bad Request**: no JSON body.