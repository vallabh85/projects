# Explaining SeatLock in an interview

## One-minute walkthrough

Open **Race lab** and run a round. Eight buyers are trying to book E6. Each uses a worker thread and its own connection to an isolated SQLite database. The first transaction to acquire the write lock can claim the seat. Every later writer checks inventory after getting the lock. It sees an existing claim and returns a conflict. A composite primary key supplies a second line of defence.

Now auto-pick two seats. At this stage nothing is reserved. Click **Hold seats**. They stay together for two minutes, even after a refresh. Confirmation converts the hold into a ticket. If a response is lost, retrying the same operation returns the existing result. The server decides when the hold expires.

## Questions worth practising

**What race would a simple SELECT followed by INSERT allow?**

Both buyers could read “available” before either writes. A uniqueness constraint still rejects the second insert, but a group can be partially booked if operations commit separately. SeatLock uses one transaction per group and a unique key on show ID and seat.

**Why start with BEGIN IMMEDIATE?**

It obtains SQLite's write lock before checking inventory. This serializes writers, including buyers interested in different seats. It also means the deadline must be checked after waiting for the lock.

**What happens if a client confirms exactly at the deadline?**

The hold is expired when the server clock reaches the deadline. The API returns HTTP 410. An old confirmation cannot take over a new buyer's reservation because each operation targets a particular reservation ID and owner.

**How do retries work?**

Each successful hold stores a session-scoped request key. The server sorts the seat IDs and compares the request with the original one. An identical retry returns the same reservation in its current state. Reusing the key for different seats or a different show returns a conflict. A retry never extends the deadline.

**Why use a synchronized worker test if there is already an HTTP test?**

The HTTP handler executes synchronous SQL on one Node event loop. Requests can arrive together but that handler runs one transaction at a time. Worker threads have separate connections and synchronize on a shared counter before trying to write. The worker test exercises contention at the database boundary.

**What does the result prove?**

Every tested round had one winner and seven rejected attempts. This is a correctness check on one host. It does not estimate requests per second, payment reliability or peak capacity.

**How would you scale it?**

Measure lock waits and tail latency first. At high contention, move claims to a shared database with row locks. Lock the requested seats in a stable order to reduce deadlocks. Keep the unique claim constraint, add bounded retries and keep payment calls outside the transaction. Make payment webhooks idempotent and define what to do when a payment arrives after expiry.

**How do you choose seats together?**

Walk each row in blocks separated by aisles. Reset the free run at every occupied seat. Score each valid window by squared distance from the preferred viewing point between E6 and E7. Row order breaks ties. With group size capped at six, one recommendation is linear in the number of seats.

## Hands-on exercises

1. Change the preferred row from E to F and update the recommendation test. Explain why the previous expectation changed.
2. Move the expiry check from `<=` to `<` in a scratch branch. Predict which boundary test fails, run it and revert the change.
3. Add an HTTP test where two sessions use the same request key on different seats. Explain why the pair of owner and key is unique.

## Resume wording

After running the demo and understanding the code, use a bullet that reflects your contribution.

> Tested a TypeScript and SQLite reservation service with 400 competing booking attempts across 50 synchronized rounds, verifying one confirmed reservation per round and zero double bookings.

Be clear about AI assistance if asked. Keep the test scope attached to the numbers.
