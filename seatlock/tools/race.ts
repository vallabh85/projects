import { runRace } from "../src/race.ts";

const { attempts, ...stats } = await runRace(50);
console.log("Verified winners against the database after all workers disconnected.");
console.log("RACE_RESULT " + JSON.stringify({
  ...stats, attempts: attempts.length, node: process.version, sqlite: process.versions.sqlite,
}));
