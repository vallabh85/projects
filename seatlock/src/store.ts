import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import {
  BLOCKS, BookingError, HOLD_MS, MAX_SEATS, SEATS, SHOWS, checkShow, selection, suggest,
} from "./catalog.ts";

const schema = readFileSync(new URL("./schema.sql", import.meta.url), "utf8");
type State = "held" | "expired" | "released" | "booked";
type Row = {
  id: string;
  show_id: string;
  seat_list: string;
  total: number;
  state: State;
  expires_at: number;
};

function receipt(row: Row) {
  return {
    id: row.id, showId: row.show_id, seats: JSON.parse(row.seat_list) as string[],
    total: row.total, state: row.state, expiresAt: row.expires_at,
  };
}

export class Store {
  private readonly db: DatabaseSync;
  private readonly clock: () => number;

  constructor(path: string, clock: () => number = Date.now) {
    this.db = new DatabaseSync(path);
    this.db.exec(schema);
    this.clock = clock;
  }

  close() { this.db.close(); }

  /** No network calls or awaits while the connection holds a transaction. */
  private transaction<T>(write: boolean, operation: (now: number) => T): T {
    this.db.exec(write ? "BEGIN IMMEDIATE" : "BEGIN");
    try {
      // A writer may have waited in SQLite. Check the deadline after acquiring the lock.
      const now = this.clock();
      if (write) {
        this.db.prepare(
          "UPDATE reservations SET state = 'expired' WHERE state = 'held' AND expires_at <= ?",
        ).run(now);
      }
      const result = operation(now);
      this.db.exec("COMMIT");
      return result;
    } catch (error) {
      if (this.db.isTransaction) this.db.exec("ROLLBACK");
      throw error;
    }
  }

  hold(owner: string, key: string, show: unknown, input: unknown) {
    checkShow(show);
    const { seats, total } = selection(input);
    if (!/^[a-zA-Z0-9_-]{8,100}$/.test(key)) {
      throw new BookingError(400, "bad_key", "Supply an Idempotency-Key of 8–100 characters.");
    }
    const list = JSON.stringify(seats);
    return this.transaction(true, now => {
      const prior = this.db.prepare(
        "SELECT * FROM reservations WHERE owner = ? AND request_key = ?",
      ).get(owner, key) as Row | undefined;
      if (prior) {
        if (prior.show_id !== show || prior.seat_list !== list) {
          throw new BookingError(409, "key_reused", "This key belongs to another request.");
        }
        return { reservation: receipt(prior), replay: true };
      }

      const active = this.db.prepare(
        "SELECT 1 FROM reservations WHERE owner = ? AND show_id = ? AND state = 'held'",
      ).get(owner, show);
      if (active) {
        throw new BookingError(409, "already_held", "Finish or release your existing hold first.");
      }
      const taken = this.db.prepare(
        "SELECT seat FROM claims WHERE show_id = ? AND seat IN (SELECT value FROM json_each(?))",
      ).all(show, list);
      if (taken.length) {
        const conflict = taken.map(row => row.seat).join(", ");
        throw new BookingError(409, "seat_taken", `Seats unavailable (${conflict}). Pick again.`);
      }

      const reservation = this.insert(owner, key, show, { seats, total }, "held", now);
      return { reservation, replay: false };
    });
  }

  private insert(
    owner: string, key: string, show: string, choice: ReturnType<typeof selection>,
    state: "held" | "booked", now: number,
  ) {
    const { seats, total } = choice;
    const id = randomUUID();
    const expiresAt = now + HOLD_MS;
    this.db.prepare(`
      INSERT INTO reservations
      (id, owner, request_key, show_id, seat_list, total, state, created_at, expires_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(id, owner, key, show, JSON.stringify(seats), total, state, now, expiresAt);
    const insert = this.db.prepare(
      "INSERT INTO claims (show_id, seat, reservation_id) VALUES (?, ?, ?)",
    );
    for (const seat of seats) insert.run(show, seat, id);
    return { id, showId: show, seats, total, state, expiresAt };
  }

  /** Load the entire sample programme atomically, and only into an unused database. */
  seedIfEmpty(groups: { show: string; seats: string[] }[]) {
    this.transaction(true, now => {
      if (this.db.prepare("SELECT 1 FROM reservations LIMIT 1").get()) return;
      for (const [i, group] of groups.entries()) {
        checkShow(group.show);
        this.insert("demo", "fixture-" + i, group.show, selection(group.seats), "booked", now);
      }
    });
  }

  /** Confirm and release are both idempotent. Terminal states cannot change again. */
  transition(owner: string, id: string, action: "confirm" | "release") {
    return this.transaction(true, () => {
      const row = this.db.prepare(
        "SELECT * FROM reservations WHERE owner = ? AND id = ?",
      ).get(owner, id) as Row | undefined;
      if (!row) throw new BookingError(404, "missing", "No such hold for this session.");
      const next = action === "confirm" ? "booked" : "released";
      if (row.state === next) return receipt(row);
      if (row.state === "expired") {
        throw new BookingError(410, "expired", "Your hold expired. Choose seats again.");
      }
      if (row.state !== "held") {
        throw new BookingError(409, "closed", "This reservation is already closed.");
      }
      this.db.prepare("UPDATE reservations SET state = ? WHERE id = ?").run(next, id);
      return receipt({ ...row, state: next });
    });
  }

  /** Filter expired rows on reads so idle shows need no cleanup timer. */
  snapshot(owner: string, show: unknown) {
    checkShow(show);
    return this.transaction(false, now => {
      const rows = this.db.prepare(`
        SELECT c.seat, r.state, r.owner = ? AS mine
        FROM claims c JOIN reservations r ON r.id = c.reservation_id
        WHERE c.show_id = ? AND (r.state = 'booked' OR (r.state = 'held' AND r.expires_at > ?))
      `).all(owner, show, now);
      const states = new Map(rows.map(row => [
        String(row.seat), row.mine && row.state === "held" ? "mine" : String(row.state),
      ]));
      const myHold = this.db.prepare(`
        SELECT * FROM reservations
        WHERE owner = ? AND show_id = ? AND state = 'held' AND expires_at > ?
      `).get(owner, show, now) as Row | undefined;
      const tickets = this.db.prepare(`
        SELECT * FROM reservations WHERE owner = ? AND state = 'booked'
        ORDER BY created_at DESC, rowid DESC
      `).all(owner) as Row[];
      const unavailable = new Set(states.keys());
      return {
        showId: show, shows: SHOWS, now, holdMs: HOLD_MS, maxSeats: MAX_SEATS,
        aislesAfter: BLOCKS.slice(0, -1).map(block => block.at(-1)),
        seats: SEATS.map(seat => ({ ...seat, state: states.get(seat.id) ?? "available" })),
        suggestions: Array.from({ length: MAX_SEATS }, (_, i) => suggest(unavailable, i + 1)),
        hold: myHold ? receipt(myHold) : null,
        tickets: tickets.map(receipt),
      };
    });
  }
}
