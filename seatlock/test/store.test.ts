import assert from "node:assert/strict";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test, type TestContext } from "node:test";
import { HOLD_MS, SEATS, suggest } from "../src/catalog.ts";
import { seed } from "../src/seed.ts";
import { Store } from "../src/store.ts";

function fixture(t: TestContext) {
  let now = 1_000;
  const store = new Store(":memory:", () => now);
  t.after(() => store.close());
  const view = (owner = "ana") => store.snapshot(owner, "evening");
  const hold = (seats: string[], owner = "ana", key = "request1") =>
    store.hold(owner, key, "evening", seats).reservation;
  const advance = (ms: number) => { now += ms; };
  return { store, view, hold, advance };
}

test("canonical seat order and server prices on a mixed-tier booking", t => {
  const { hold, view } = fixture(t);
  const reservation = hold(["E10", "A3", "E2"]);
  assert.deepEqual(reservation.seats, ["A3", "E2", "E10"]);
  assert.equal(reservation.total, 700);
  assert.equal(view().seats.filter(s => s.state === "mine").length, 3);
  assert.equal(view("bob").seats.filter(s => s.state === "held").length, 3);
  assert.equal(view("bob").hold, null);
});

test("reject malformed requests before touching the inventory", t => {
  const { store, view } = fixture(t);
  for (const invalid of [null, [], ["A0"], ["C9", "C9"], [7], "A2",
    ["A1", "A2", "A3", "A4", "A5", "A6", "A7"]]) {
    assert.throws(() => store.hold("u", "request1", "evening", invalid), { code: "bad_seats" });
  }
  assert.throws(() => store.hold("u", "bad", "evening", ["C2"]), { code: "bad_key" });
  assert.throws(() => store.hold("u", "request1", "night", ["C2"]), { code: "unknown_show" });
  assert.ok(view().seats.every(s => s.state === "available"));
});

test("one conflicting seat rejects the entire group", t => {
  const { hold } = fixture(t);
  hold(["E7"]);
  assert.throws(() => hold(["E6", "E7", "E8"], "bob"), { code: "seat_taken" });
  assert.equal(hold(["E6", "E8"], "carol").total, 520);
});

test("reordered retries return the original id and never extend the deadline", t => {
  const { hold, advance, store } = fixture(t);
  const one = hold(["B6", "A6"]);
  advance(33_000);
  const replay = store.hold("ana", "request1", "evening", ["A6", "B6"]);
  assert.ok(replay.replay);
  assert.deepEqual(replay.reservation, one);
  assert.throws(() => hold(["A5"]), { code: "key_reused" });
  assert.throws(() => store.hold("ana", "request1", "late", ["A6", "B6"]), { code: "key_reused" });
  assert.throws(() => hold(["A2"], "ana", "request2"), { code: "already_held" });
});

test("independent showtimes can sell the same seat to different people", t => {
  const { store, hold } = fixture(t);
  const early = hold(["A1"]);
  const late = store.hold("bob", "request1", "late", ["A1"]).reservation;
  assert.notEqual(early.id, late.id);
  assert.equal(store.snapshot("bob", "late").hold?.id, late.id);
});

test("release is idempotent and a delayed retry cannot resurrect it", t => {
  const { hold, store } = fixture(t);
  const { id } = hold(["E1", "E2"]);
  for (let i = 0; i < 2; i++) assert.equal(store.transition("ana", id, "release").state, "released");
  const replacement = hold(["E1", "E2"], "bob");
  assert.equal(hold(["E1", "E2"]).state, "released");
  assert.throws(() => store.transition("ana", id, "confirm"), { code: "closed" });
  assert.equal(store.transition("bob", replacement.id, "confirm").state, "booked");
});

test("only the owner can confirm or release a reservation", t => {
  const { hold, store, view } = fixture(t);
  const { id } = hold(["A3"]);
  for (const action of ["release", "confirm"] as const) {
    assert.throws(() => store.transition("bob", id, action), { status: 404 });
  }
  assert.equal(view().hold?.id, id);
  assert.ok(!JSON.stringify(view("bob")).includes(id));
});

test("confirmation stays valid after expiry and duplicate confirmation", t => {
  const { hold, advance, store, view } = fixture(t);
  const { id } = hold(["A4"]);
  advance(HOLD_MS - 1);
  const ticket = store.transition("ana", id, "confirm");
  advance(2 * HOLD_MS);
  assert.deepEqual(store.transition("ana", id, "confirm"), ticket);
  assert.deepEqual(view().tickets, [ticket]);
  assert.deepEqual(view("bob").tickets, []);
  assert.throws(() => store.transition("ana", id, "release"), { code: "closed" });
  assert.throws(() => hold(["A4"], "bob"), { code: "seat_taken" });
  assert.equal(hold(["A4"]).state, "booked");
});

test("the exact expiry boundary frees seats and invalidates a stale confirmation", t => {
  const { hold, advance, store, view } = fixture(t);
  const old = hold(["C4"]);
  advance(HOLD_MS);
  assert.equal(view().hold, null);
  assert.ok(view().seats.every(s => s.state === "available"));
  assert.throws(() => store.transition("ana", old.id, "confirm"), { status: 410 });
  const replacement = hold(["C4"], "bob");
  assert.equal(hold(["C4"]).state, "expired");
  assert.throws(() => store.transition("ana", old.id, "confirm"), { status: 410 });
  assert.equal(view("bob").hold?.id, replacement.id);
});

test("adjacent seat search respects aisles, row boundaries and sold seats", () => {
  assert.deepEqual(suggest(new Set(), 2), ["E6", "E7"]);
  assert.deepEqual(suggest(new Set(["E6", "E7"]), 2), ["D6", "D7"]);
  const free = new Set(["E3", "E4", "F9", "F10", "A12", "B1"]);
  const blocked = new Set(SEATS.map(s => s.id).filter(id => !free.has(id)));
  assert.deepEqual(suggest(blocked, 2), []);
  blocked.delete("E5");
  assert.deepEqual(suggest(blocked, 2), ["E4", "E5"]);
});

test("a file-backed database preserves holds, tickets and request keys across restarts", t => {
  const dir = mkdtempSync(join(tmpdir(), "seatlock-test-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const path = join(dir, "test.sqlite");
  const first = new Store(path);
  const { reservation } = first.hold("ana", "request1", "late", ["G9"]);
  first.close();
  const second = new Store(path);
  assert.equal(second.snapshot("ana", "late").hold?.id, reservation.id);
  second.transition("ana", reservation.id, "confirm");
  second.close();
  const third = new Store(path);
  t.after(() => third.close());
  assert.equal(third.snapshot("ana", "late").tickets.length, 1);
  assert.ok(third.hold("ana", "request1", "late", ["G9"]).replay);
});

test("demo seed remains stable across repeated launches", t => {
  const { store, view } = fixture(t);
  seed(store);
  const first = view();
  seed(store);
  assert.deepEqual(view(), first);
  assert.equal(first.seats.length, 96);
  assert.deepEqual(first.suggestions[1], ["E6", "E7"]);
});

test("turning on demo data after real activity never replaces existing reservations", t => {
  const { store, hold, view } = fixture(t);
  hold(["A3"]);
  seed(store);
  assert.deepEqual(view().hold?.seats, ["A3"]);
  assert.equal(view().seats.filter(s => s.state === "booked").length, 0);
});

test("the database rejects duplicate claims and rolls back a failed batch", t => {
  const { store, view } = fixture(t);
  assert.throws(() => store.seedIfEmpty([
    { show: "evening", seats: ["E6", "E7"] },
    { show: "evening", seats: ["D3", "E7"] },
  ]), /UNIQUE constraint failed/);
  assert.ok(view().seats.every(s => s.state === "available"));
  seed(store);
  assert.ok(view().seats.some(s => s.state === "booked"));
});
