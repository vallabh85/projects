import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { DatabaseSync } from "node:sqlite";
import { Worker } from "node:worker_threads";
import { SEATS } from "./catalog.ts";
import { Store } from "./store.ts";
import type { Attempt } from "./racer.ts";

const BUYERS = 8;

function collect(worker: Worker): Promise<Attempt[]> {
  return new Promise((resolve, reject) => {
    let attempts: Attempt[] | undefined;
    worker.once("message", output => { attempts = output; });
    worker.once("error", reject);
    worker.once("exit", code => {
      if (code || !attempts) reject(new Error(`Buyer exited with code ${code}`));
      else resolve(attempts);
    });
  });
}

/** Verify actual committed rows as well as worker responses, independently per seat. */
function verify(path: string, seats: string[], attempts: Attempt[]) {
  const db = new DatabaseSync(path, { readOnly: true });
  try {
    const bookings = db.prepare(`
      SELECT c.seat, r.owner FROM reservations r JOIN claims c ON r.id = c.reservation_id
      WHERE r.state = 'booked' AND c.show_id = 'evening'
    `).all();
    const count = db.prepare("SELECT count(*) AS n FROM reservations").get()?.n;
    if (count !== seats.length || bookings.length !== seats.length) {
      throw new Error("Unexpected number of persisted reservations or seat claims.");
    }
    for (const seat of seats) {
      const group = attempts.filter(a => a.seat === seat);
      const winners = group.filter(a => a.outcome === "booked");
      const row = bookings.find(b => b.seat === seat);
      if (group.length !== BUYERS || winners.length !== 1 ||
          row?.owner !== "buyer-" + winners[0].buyer) {
        throw new Error(`Inconsistent winner for ${seat}`);
      }
    }
    return bookings.length;
  } finally {
    db.close();
  }
}

/** Use a fresh local database per experiment. The demo's inventory is never touched. */
export async function runRace(rounds = 1) {
  if (!Number.isInteger(rounds) || rounds < 1 || rounds > SEATS.length) {
    throw new RangeError("Choose one round per seat or fewer.");
  }
  const seats = ["E6", ...SEATS.map(s => s.id).filter(id => id !== "E6")].slice(0, rounds);
  const directory = mkdtempSync(join(tmpdir(), "seatlock-"));
  const path = join(directory, "lab.sqlite");
  const workers: Worker[] = [];
  try {
    new Store(path).close();
    const barrier = new SharedArrayBuffer(rounds * Int32Array.BYTES_PER_ELEMENT);
    for (let buyer = 1; buyer <= BUYERS; buyer++) {
      workers.push(new Worker(new URL("./racer.ts", import.meta.url), {
        workerData: { path, buyer, count: BUYERS, seats, barrier },
        execArgv: ["--disable-warning=ExperimentalWarning"],
      }));
    }
    const attempts = (await Promise.all(workers.map(collect))).flat();
    const booked = verify(path, seats, attempts);
    const conflicts = attempts.filter(result => result.outcome === "conflict").length;
    return { rounds, buyers: BUYERS, attempts, booked, conflicts };
  } finally {
    await Promise.all(workers.map(worker => worker.terminate()));
    rmSync(directory, { recursive: true, force: true });
  }
}
