# Reserving 500 seats at 10:00

An authenticated endpoint takes the person ID from the session. The event's configured opening timestamp represents 10:00 in its local time zone. The reservation service and database are the only path to allocate or confirm a seat. The prototype runs the service directly from Python against a local SQLite file.

```text
Signed-in attendee → Hold or confirm endpoint → Reservation service → Database
```

## Data

For this single event, seed one row for each of the 500 seats. Each row stores the seat ID, person ID, hold token, and expiration timestamp. A free seat has no person or token. A held seat has a deadline, and a confirmed seat keeps its person and token with the deadline cleared. The seat ID is the primary key. Unique constraints on person ID and hold token enforce one seat per person and identify a particular hold. A production event record would store its opening timestamp and scope the seat and person constraints to that event.

## Hold and confirm

1. **Hold.** Begin a write transaction and read the server clock after acquiring the lock. Reject requests before opening. Clear expired holds, then look up the person. A retry returns their existing reservation and leaves its deadline intact. Otherwise, assign the lowest free seat with a fresh token and a deadline five minutes from the clock reading. If every seat is held or confirmed, return unavailable. Respond after committing.
2. **Confirm.** In a write transaction, match the authenticated person and the specific hold token. A hold is confirmable only before its deadline. Clear the deadline to confirm it and allow retries with the same token to succeed. If the seat is released and held again, it has a new token, so a delayed confirmation cannot confirm the new hold.

## The decision I was least sure about

I chose `BEGIN IMMEDIATE` to serialize allocation and confirmation in SQLite. The concurrent test checks whether the last seats are assigned correctly across separate connections. The first run hit SQLite's default lock timeout, so I enabled write-ahead logging and gave writers up to 30 seconds to acquire the lock. Under sustained lock contention, I'd try PostgreSQL with row-level locking and keep database uniqueness constraints as the final guard.

At ten times the crowd, I'd put a waiting room in front of the reservation endpoint and admit requests at a measured rate. I'd measure lock wait and tail latency before changing the database. The inventory is still 500 seats, so bounded admission helps even with more database capacity.
