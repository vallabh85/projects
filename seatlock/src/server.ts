import { mkdirSync } from "node:fs";
import { dirname } from "node:path";
import { createApp } from "./http.ts";
import { seed } from "./seed.ts";
import { Store } from "./store.ts";

const port = Number(process.env.PORT ?? 3000);
const host = process.env.HOST ?? "127.0.0.1";
const path = process.env.DB_PATH ?? "data/seatlock.sqlite";
if (path !== ":memory:") mkdirSync(dirname(path), { recursive: true });
const db = new Store(path);
if (process.env.SEED_DEMO !== "0") seed(db);
const server = createApp(db);

server.listen(port, host, () => console.log(`SeatLock listening at http://${host}:${port}`));
for (const signal of ["SIGINT", "SIGTERM"]) {
  process.once(signal, () => server.close(() => db.close()));
}
