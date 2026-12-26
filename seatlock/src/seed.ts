import type { Store } from "./store.ts";
import { SHOWS } from "./catalog.ts";

/** Example bookings for the demo cinema only. Never seed a test or race database. */
export function seed(store: Store) {
  const groups = [
    ["A2 A3 B7 B8", "D5 D6 E2 F10 F11", "G8 G9 H4 H5 H6"],
    ["A3 A8 A9 B5 B6", "B11 B12 C1 C2 C8 C9", "D4 D5 D6 D10 D11",
     "E2 E3 E8 E9 F5 F6", "F11 F12 G1 G2 G8 G9", "H4 H5 H6 H7 H10 H11"],
    ["A7 B9 C4 C5 C6", "D2 D3 E5 E6 F8", "G12 H3 H4 H5"],
  ];
  for (const [i, show] of SHOWS.entries()) {
    for (const [j, group] of groups[i].entries()) {
      const owner = "demo-" + show.id + "-" + j;
      const { reservation } = store.hold(owner, "fixture-v1", show.id, group.split(" "));
      store.transition(owner, reservation.id, "confirm");
    }
  }
}
