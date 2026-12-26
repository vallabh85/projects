import assert from "node:assert/strict";
import { once } from "node:events";
import { test, type TestContext } from "node:test";
import { HOLD_MS } from "../src/catalog.ts";
import { createApp } from "../src/http.ts";
import { Store } from "../src/store.ts";

type HoldResponse = { reservation: { id: string; total: number } };
type Snapshot = ReturnType<Store["snapshot"]>;

async function start(t: TestContext) {
  let now = 10_000;
  const db = new Store(":memory:", () => now);
  const server = createApp(db);
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  t.after(() => {
    server.close();
    server.closeAllConnections();
    db.close();
  });
  const address = server.address();
  assert.ok(address && typeof address !== "string");
  const base = "http://127.0.0.1:" + address.port;
  async function buyer() {
    const home = await fetch(base);
    assert.equal(home.status, 200);
    assert.match(await home.text(), /The Last Signal/);
    const cookie = home.headers.get("set-cookie")!;
    assert.match(cookie, /HttpOnly; SameSite=Strict/);
    const headers = { cookie: cookie.split(";")[0] };
    const view = () => fetch(base + "/api/shows/evening", { headers }).then(r => r.json() as Promise<Snapshot>);
    const post = (path: string, body: unknown = {}, extra: Record<string, string> = {}) =>
      fetch(base + path, {
        method: "POST", headers: { ...headers, "Content-Type": "application/json", ...extra },
        body: typeof body === "string" ? body : JSON.stringify(body),
      });
    const hold = (seats: string[]) => post("/api/holds", {
      seats, showId: "evening", total: 1,
    }, { "Idempotency-Key": "test-key" });
    return { view, post, hold };
  }
  return { base, buyer, expire: () => { now += HOLD_MS; } };
}

test("HTTP reservation flow uses server totals, session ownership and replay status", async t => {
  const { buyer } = await start(t);
  const a = await buyer(), b = await buyer();
  const created = await a.hold(["E6", "E7"]);
  assert.equal(created.status, 201);
  const { reservation } = await created.json() as HoldResponse;
  assert.equal(reservation.total, 520);
  const retry = await a.hold(["E7", "E6"]);
  assert.equal(retry.status, 200);
  assert.equal((await retry.json() as HoldResponse).reservation.id, reservation.id);
  const path = "/api/holds/" + reservation.id + "/confirm";
  assert.equal((await b.post(path)).status, 404);
  assert.equal((await a.post(path)).status, 200);
  assert.equal((await a.post(path)).status, 200);
  assert.equal((await a.view()).tickets.length, 1);
  assert.equal((await b.view()).tickets.length, 0);
  assert.equal((await b.hold(["E7"])).status, 409);
});

test("an expired hold returns 410 and the next buyer can take over", async t => {
  const { buyer, expire } = await start(t);
  const a = await buyer(), b = await buyer();
  const { reservation } = await (await a.hold(["A1"])).json() as HoldResponse;
  expire();
  assert.equal((await a.post("/api/holds/" + reservation.id + "/confirm")).status, 410);
  assert.equal((await b.hold(["A1"])).status, 201);
});

test("JSON boundaries, origin checks and the static file allowlist", async t => {
  const { buyer, base } = await start(t);
  const { post } = await buyer();
  const url = "/api/holds";
  assert.equal((await fetch(base + url, { method: "POST" })).status, 401);
  assert.equal((await post(url, {}, { origin: "https://example.invalid" })).status, 403);
  assert.equal((await post(url, {}, { "Content-Type": "text/plain" })).status, 415);
  assert.equal((await post(url, "{")).status, 400);
  assert.equal((await post(url, { huge: "x".repeat(5000) })).status, 413);
  assert.equal((await post(url, { showId: "evening", seats: ["A1"] })).status, 400);
  assert.equal((await fetch(base + "/src/schema.sql")).status, 404);
  assert.equal((await fetch(base + "/healthz")).status, 200);
});

test("16 concurrent HTTP clients get one success and 15 seat conflicts", async t => {
  const { buyer } = await start(t);
  const clients = await Promise.all(Array.from({ length: 16 }, () => buyer()));
  const replies = await Promise.all(clients.map(c => c.hold(["B1"])));
  assert.equal(replies.filter(res => res.status === 201).length, 1);
  assert.equal(replies.filter(res => res.status === 409).length, 15);
  for (const response of replies.filter(res => res.status === 409)) {
    assert.equal((await response.json() as { code: string }).code, "seat_taken");
  }
});

test("race lab runs on an isolated database and limits overlapping requests", async t => {
  const { buyer } = await start(t);
  const a = await buyer();
  const before = await a.view();
  const results = await Promise.all([a.post("/api/race"), a.post("/api/race")]);
  assert.deepEqual(results.map(x => x.status).sort(), [200, 429]);
  const race = await results.find(x => x.ok)!.json() as { booked: number; conflicts: number };
  assert.equal(race.booked, 1);
  assert.equal(race.conflicts, 7);
  assert.deepEqual(await a.view(), before);
});
