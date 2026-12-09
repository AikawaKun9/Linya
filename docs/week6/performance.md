# Performance: indexes and EXPLAIN ANALYZE

## Test data

I added 50 test visitors and 400,000 (ran the generator twice) tickets over 90 days in my development database, then ran `ANALYZE tickets`. About 0.5% were waiting.

## The query

The waiting line for one service, in queue order. It is the query behind Call next and the position in line.

```sql
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id;
```

## Before (no index)

![Before_Seqscan](screenshots/seq-scan.png)


Execution time: 31.152 ms. The plan used a `Seq Scan on tickets`, reading every row.

## Indexes added (migration `9a7bb1cc31a7_add_ticket_indexes.py`)

| Index | For which query | Why this shape |
| --- | --- | --- |
| `ix_tickets_visitor_id` | The dashboard join, and counting a visitor's other tickets | Foreign keys are not indexed automatically |
| `ix_tickets_waiting` | The waiting line per service, position in line, and Call next | Partial (waiting rows only) and composite (`service_id`, then `created_at`, `id` to match the ORDER BY) |
| `ix_tickets_created_at` | The daily summary | A grouping on a date |

## After (with `ix_tickets_waiting`)

![After_IndexOnlyScan](screenshots/index-scan.png)

Execution time: 0.191 ms. The plan used Index Only Scan on `ix_tickets_waiting`.

## Comparison

| | Before | After |
| --- | --- | --- |
| Scan | Parallel Seq Scan | Index Only Scan |
| Sort step | Yes | No |
| Planning time | 3.085 ms | 0.238 ms |
| Execution time | 31.152 ms | 0.191 ms |
| Rows returned | 538 | 538 |

The execution time dropped from 31.152 ms to 0.191 ms, about 160 times faster, and the query returned the same 538 rows. The plan changed from reading the whole table with two helper workers to reading only the waiting tickets for this service from a small index. The sort step disappeared, because the index already returns rows in `created_at, id` order, which is my queue order. `Heap Fetches: 0` shows the query was answered from the index alone: I included `id` in the index so it covers the query. The index is partial (`WHERE status = 'waiting'`), so it stays small even when old served tickets pile up.

## Trade-off

Each index uses disk space and makes every INSERT and UPDATE a little slower, so I added indexes only for queries my app runs. I measured only the waiting-line query here, so I do not claim that `ix_tickets_created_at` or `ix_tickets_visitor_id` made other queries faster.