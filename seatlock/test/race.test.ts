import assert from "node:assert/strict";
import { test } from "node:test";
import { runRace } from "../src/race.ts";

test("eight independent connections contend for one seat in five synchronized rounds",
  { timeout: 30_000 }, async () => {
    const result = await runRace(5);
    assert.equal(result.attempts.length, 40);
    assert.equal(result.booked, 5);
    assert.equal(result.conflicts, 35);
    for (const seat of new Set(result.attempts.map(a => a.seat))) {
      const group = result.attempts.filter(a => a.seat === seat);
      assert.equal(new Set(group.map(a => a.buyer)).size, 8);
      assert.equal(group.filter(a => a.outcome === "booked").length, 1);
    }
  });
