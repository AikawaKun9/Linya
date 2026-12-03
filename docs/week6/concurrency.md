# Concurrency: Call next

## The problem

Without a lock, two staff pressing **Call next** at the same moment can both read the same oldest waiting ticket before either one saves, so the same person is called twice and the next person is skipped.

## Test A: `FOR UPDATE`

In terminal 1 I ran `BEGIN;` and a `SELECT ... FOR UPDATE` for the next waiting ticket. In terminal 2 I ran the same query, and it hung until I ran `ROLLBACK;` in terminal 1. Then it returned the same ticket as given in terminal 1.

![Terminal 2 waiting](screenshots/lock-wait.png)

## Test B: `FOR UPDATE SKIP LOCKED`

Terminal 1 returned ticket #3 and held its lock. Terminal 2 did **not** wait, and returned the next ticket, #1.

![SKIP LOCKED](screenshots/skip-locked.png)

## How my app uses it

`call_next()` in `queries.py` selects the next waiting ticket (priority first, then oldest) with `with_for_update(skip_locked=True)`, sets it to called with the window and time, and commits, which releases the lock. If something fails before the commit, the transaction is rolled back and nothing changes.

## A race in my own setting

**Two students joining with the same student ID at the same moment.** Both requests check whether a visitor with that ID exists, both see none, and both try to create one. The `UNIQUE` constraint on `visitors.student_id` protects it: the second insert fails with an `IntegrityError`. `join()` rolls back and shows "Something went wrong saving your ticket. Please try again.", so there is never a duplicate visitor.

The two races are protected by different things: a **row lock** for Call next (so two staff pick different rows), and a **UNIQUE constraint** for the join (so the database refuses the second copy).