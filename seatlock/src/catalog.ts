/** One fictional programme. All prices are whole rupees, set by the server. */
export const SHOWS = [
  { id: "matinee", time: "2:30 PM" },
  { id: "evening", time: "6:15 PM" },
  { id: "late", time: "9:45 PM" },
] as const;

export const HOLD_MS = 120_000;
export const MAX_SEATS = 6;
export const ROWS = "ABCDEFGH";
export const BLOCKS = [[1, 2, 3], [4, 5, 6, 7, 8, 9], [10, 11, 12]];
export const SEATS = [...ROWS].flatMap((row, index) =>
  BLOCKS.flat().map(column => ({
    id: row + column, price: index < 4 ? 180 : 260,
  })),
);
const inventory = new Map(SEATS.map(seat => [seat.id, seat.price]));

export class BookingError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export function checkShow(show: unknown): asserts show is string {
  if (!SHOWS.some(item => item.id === show)) {
    throw new BookingError(404, "unknown_show", "Choose a listed showtime.");
  }
}

/** Sorting makes a retry insensitive to the order in which seats were picked. */
export function selection(input: unknown) {
  if (!Array.isArray(input) || input.length < 1 || input.length > MAX_SEATS ||
      new Set(input).size !== input.length ||
      !input.every(id => typeof id === "string" && inventory.has(id))) {
    throw new BookingError(400, "bad_seats", "Choose 1 to 6 different seats on the map.");
  }
  const chosen = new Set<string>(input);
  const sorted = SEATS.filter(seat => chosen.has(seat.id));
  return {
    seats: sorted.map(seat => seat.id),
    total: sorted.reduce((sum, seat) => sum + seat.price, 0),
  };
}

/**
 * Find a free contiguous window in one block. Prefer the viewing point E6.5.
 * An occupied seat or aisle resets the run. Row-major order breaks equal scores.
 */
export function suggest(unavailable: Set<string>, size: number): string[] {
  let best: string[] = [];
  let distance = Infinity;
  for (const [r, row] of [...ROWS].entries()) {
    for (const block of BLOCKS) {
      let run = 0;
      for (const column of block) {
        run = unavailable.has(row + column) ? 0 : run + 1;
        if (run < size) continue;
        const midpoint = column - (size - 1) / 2;
        const score = (r - 4) ** 2 + (midpoint - 6.5) ** 2;
        if (score < distance) {
          best = Array.from({ length: size }, (_, i) => row + (column - size + 1 + i));
          distance = score;
        }
      }
    }
  }
  return best;
}
