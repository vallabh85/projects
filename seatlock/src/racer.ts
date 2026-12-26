import { parentPort, workerData } from "node:worker_threads";
import { BookingError } from "./catalog.ts";
import { Store } from "./store.ts";

export type Attempt = {
  buyer: number;
  seat: string;
  outcome: "booked" | "conflict";
  ms: number;
};

type Input = {
  path: string;
  buyer: number;
  seats: string[];
  count: number;
  barrier: SharedArrayBuffer;
};

// Each round gets its own counter. No worker attempts the hold until all are ready.
function waitForBuyers(counters: Int32Array, round: number, count: number) {
  if (Atomics.add(counters, round, 1) + 1 === count) {
    Atomics.notify(counters, round);
    return;
  }
  for (;;) {
    const observed = Atomics.load(counters, round);
    if (observed >= count) return;
    if (Atomics.wait(counters, round, observed, 15_000) === "timed-out") {
      throw new Error("A buyer failed to reach the start barrier.");
    }
  }
}

function compete({ path, buyer, seats, count, barrier }: Input) {
  const connection = new Store(path);
  const counters = new Int32Array(barrier);
  const owner = "buyer-" + buyer;
  const attempts: Attempt[] = [];
  try {
    for (const [round, seat] of seats.entries()) {
      waitForBuyers(counters, round, count);
      const start = performance.now();
      let outcome: Attempt["outcome"];
      try {
        const { reservation } = connection.hold(owner, `request-${round}`, "evening", [seat]);
        connection.transition(owner, reservation.id, "confirm");
        outcome = "booked";
      } catch (error) {
        if (!(error instanceof BookingError && error.code === "seat_taken")) throw error;
        outcome = "conflict";
      }
      attempts.push({ buyer, seat, outcome, ms: +(performance.now() - start).toFixed(2) });
    }
    return attempts;
  } finally {
    connection.close();
  }
}

if (parentPort) parentPort.postMessage(compete(workerData));
