# SeatLock

[![SeatLock checks](https://github.com/vallabh85/projects/actions/workflows/seatlock.yml/badge.svg?branch=main)](https://github.com/vallabh85/projects/actions/workflows/seatlock.yml)

**Eight people click the same seat. Who gets the ticket?**

SeatLock is a cinema reservation service built with **TypeScript, Node.js and SQLite**. Select seats together, hold them for two minutes and confirm the booking. Open **Race lab** to watch eight independent buyers compete for one seat in an isolated database.

[Quick start](#quick-start) · [Experiment](#concurrency-experiment) · [API](#api) · [Design notes](docs/interview.md) · [Mobile view](docs/mobile.png)

![Two adjacent premium seats selected in SeatLock on a desktop browser](docs/desktop.png)

## Quick start

Use Node.js **24.12 or later in the 24.x line**. The server and core tests use only built-in Node modules. No install, API keys or database setup are required to start.

```sh
git clone https://github.com/vallabh85/projects.git
cd projects/seatlock
npm start
```

Open [localhost:3000](http://localhost:3000). The film, venue and tickets are fictional. There is no payment step.

1. Select **Auto-pick** on the evening show. On a fresh database it finds E6 and E7, together in the central block.
2. Click **Hold seats**. Open the same site in a private window to see the other buyer's view. Two ordinary tabs share a session.
3. Confirm the booking or release it. To test expiry, let the countdown reach zero. The server enforces the deadline even if the browser sleeps.
4. Run **Race lab**. The experiment uses a separate database so it never touches the cinema tickets.

## Concurrency experiment

```sh
npm test
npm run race
```

[Recorded GitHub Actions run](https://github.com/vallabh85/projects/actions/runs/51980650805) · [Experiment code](src/race.ts) · [Worker code](src/racer.ts) · [Race lab preview](docs/lab.png)

| Measurement | Observed |
| --- | ---: |
| Synchronized rounds | 50 |
| Buyers per round | 8 |
| Total attempts | 400 |
| Confirmed reservations | 50 |
| Seat conflicts | 350 |
| Rounds with more than one winner | 0 |

Each thread opens its own SQLite connection. A shared counter releases all eight workers once they reach the same round. Everyone tries to hold and then confirm the same seat. The next round targets a fresh seat. After the workers exit, the verifier opens the database read-only and matches each reported winner to its committed reservation and claim. Unexpected exceptions, missing winners and duplicate sales fail the run.

These are **single-host correctness measurements**. They give no production throughput or latency guarantee. The lab reports per-worker elapsed times, so a worker that sees an existing claim can finish faster than the buyer completing both writes. A separate HTTP test starts 16 requests against one Node process. The worker test matters because a single Node event loop executes synchronous SQL one handler at a time.

## How a hold works

```mermaid
stateDiagram-v2
    [*] --> Held: All seats claimed
    Held --> Booked: Owner confirms before expiry
    Held --> Released: Owner gives up seats
    Held --> Expired: Deadline reached
    Released --> [*]
    Expired --> [*]
    Booked --> [*]
```

- **One buyer per seat.** The [schema](src/schema.sql) gives claims a composite primary key on `(show_id, seat)`. The same seat is available independently at each show.
- **All seats or none.** [Store](src/store.ts) starts `BEGIN IMMEDIATE` before checking availability, then inserts the reservation and every claim in one transaction. A failure rolls back the group.
- **Retries.** Every successful hold has an owner-scoped request key. Retrying with seats in another order returns the original reservation and deadline. Reusing the key for a different request returns HTTP 409.
- **Expiry.** Reads ignore past-deadline holds immediately. The next committed write marks them expired and a trigger removes their claims. Confirmation and release are repeatable and restricted to the owner.
- **Seat recommendations.** The [selection algorithm](src/catalog.ts) scans each block, resetting at aisles and occupied seats. It ranks contiguous windows by distance to the middle of row E. A six-seat cap keeps the scan linear in the number of seats for each group size. The UI shows the total before placing a hold.

## API

First fetch a show to obtain the session cookie, then send that cookie on subsequent calls. POST requests accept JSON objects up to 4 KiB. The server sets prices, deadlines and ownership.

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/shows/{showId}` | Seat map, suggestions, current hold, tickets and server time |
| POST | `/api/holds` | Reserve one to six seats with an `Idempotency-Key` header |
| POST | `/api/holds/{id}/confirm` | Convert an active hold into a ticket |
| POST | `/api/holds/{id}/release` | Give up an active hold |
| POST | `/api/race` | Run one isolated eight-buyer experiment |
| GET | `/healthz` | Process liveness |

A hold request uses a payload such as `{"showId":"evening","seats":["E6","E7"]}`. Choose `matinee`, `evening` or `late`. Supply a unique key of 8 to 100 letters, digits, underscores or hyphens. Send `{}` for confirm, release and race. Expect 201 for a new hold, 200 for a successful retry, 409 for a conflict and 410 for an expired hold. An unknown reservation or the wrong owner gets 404.

## Run in Docker

From the `seatlock` directory, run the following commands.

```sh
docker build -t seatlock .
docker run --rm -p 127.0.0.1:3000:3000 -v seatlock-data:/app/data seatlock
```

The container runs as a non-root user. The named volume preserves bookings. For a fresh demo, choose a different volume name.

| Variable | Local default | Purpose |
| --- | --- | --- |
| `HOST` | `127.0.0.1` | Bind address. The container uses `0.0.0.0` internally. |
| `PORT` | `3000` | HTTP port |
| `DB_PATH` | `data/seatlock.sqlite` | Use `:memory:` for a disposable instance. |
| `SEED_DEMO` | `1` | Set to `0` to start with empty shows on a new database. |
| `SECURE_COOKIE` | `0` | Set to `1` when serving over HTTPS. |

## Development and verification

```sh
npm ci
npm run typecheck
npx playwright install chromium --only-shell
npm run test:ui
```

The [workflow](../.github/workflows/seatlock.yml) runs 20 core tests, the 50-round experiment, strict TypeScript checks, a two-session browser test and a Docker smoke test. The browser test checks a 1320 px desktop and a 390 px mobile viewport, including a lost selection, hold recovery after reload, release, confirmation and the isolated race. Set `CHROME_BIN` to use an existing Chrome binary or `PREVIEW_DIR` to write synthetic UI previews.

## Limits and next steps

This demo serves a single fictional cinema with three shows and 96 seats per show. Session cookies last 24 hours. Clearing the cookie loses access to the session's tickets. Committed bookings stay on disk. The app collects no names or payment information. It does not provide account recovery, payments, a data retention policy or comprehensive abuse controls.

SQLite permits one writer at a time. The synchronous driver can block the event loop during lock contention. Availability refreshes roughly every three seconds, so the screen can briefly be stale. The transaction decides who wins. A larger deployment would need a shared database, row-level locking, operational metrics, authentication and a payment reconciliation strategy.
