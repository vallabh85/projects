import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { BookingError } from "./catalog.ts";
import { runRace } from "./race.ts";
import type { Store } from "./store.ts";

const files: [string, [string, string]][] = [
  ["/", ["index.html", "text/html; charset=utf-8"]],
  ["/app.js", ["app.js", "text/javascript; charset=utf-8"]],
  ["/styles.css", ["styles.css", "text/css; charset=utf-8"]],
  ["/horizon.svg", ["horizon.svg", "image/svg+xml"]],
  ["/icon.svg", ["icon.svg", "image/svg+xml"]],
];
const assets = new Map(files.map(([path, [file, mime]]) => [
  path, { mime, bytes: readFileSync(new URL("../public/" + file, import.meta.url)) },
] as const));

function send(response: ServerResponse, status: number, value: unknown) {
  response.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  response.end(JSON.stringify(value));
}

function session(req: IncomingMessage, res: ServerResponse) {
  const token = req.headers.cookie?.match(/(?:^|;\s*)sl_session=([0-9a-f-]{36})(?:;|$)/)?.[1];
  if (token) return token;
  if (req.method !== "GET") {
    throw new BookingError(401, "session", "Enable cookies and reload the page.");
  }
  const owner = randomUUID();
  const secure = process.env.SECURE_COOKIE === "1" ? "; Secure" : "";
  res.setHeader("Set-Cookie", `sl_session=${owner}; Path=/; Max-Age=86400; HttpOnly; SameSite=Strict${secure}`);
  return owner;
}

async function jsonBody(req: IncomingMessage): Promise<Record<string, unknown>> {
  if (req.headers["content-type"]?.split(";")[0]?.trim().toLowerCase() !== "application/json") {
    throw new BookingError(415, "media_type", "Send a JSON object.");
  }
  const parts: Buffer[] = [];
  let size = 0;
  for await (const part of req) {
    size += part.length;
    if (size > 4096) throw new BookingError(413, "too_large", "Request exceeds 4 KiB.");
    parts.push(part);
  }
  try {
    const payload = JSON.parse(Buffer.concat(parts).toString("utf8"));
    if (payload && typeof payload === "object" && !Array.isArray(payload)) return payload;
  } catch { /* Malformed JSON and non-object inputs share the same client error. */ }
  throw new BookingError(400, "bad_body", "Send a valid JSON object.");
}

function sameSite(req: IncomingMessage) {
  const { origin, host } = req.headers;
  return !origin || origin === "https://" + host || origin === "http://" + host;
}

export function createApp(store: Store) {
  let raceRunning = false;
  let nextRace = 0;
  return createServer({ requestTimeout: 10_000 }, async (req, res) => {
    res.setHeader("Cache-Control", "no-store");
    res.setHeader("X-Content-Type-Options", "nosniff");
    res.setHeader("Referrer-Policy", "no-referrer");
    res.setHeader("Content-Security-Policy",
      "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'");
    try {
      const path = (req.url ?? "").split("?")[0];
      if (req.method === "GET" && path === "/healthz") return send(res, 200, { ok: true });
      const asset = assets.get(path);
      if (req.method === "GET" && asset) {
        if (path === "/") session(req, res);
        res.writeHead(200, { "Content-Type": asset.mime });
        res.end(asset.bytes);
        return;
      }

      const match = /^\/api\/shows\/([a-z]+)$/.exec(path);
      if (req.method === "GET" && match) {
        return send(res, 200, store.snapshot(session(req, res), match[1]));
      }
      if (req.method === "POST") {
        if (!sameSite(req)) throw new BookingError(403, "origin", "Unexpected origin.");
        const owner = session(req, res);
        const body = await jsonBody(req);
        if (path === "/api/holds") {
          const key = req.headers["idempotency-key"];
          const result = store.hold(owner, typeof key === "string" ? key : "", body.showId, body.seats);
          return send(res, result.replay ? 200 : 201, result);
        }
        const action = /^\/api\/holds\/([a-f0-9-]{36})\/(confirm|release)$/.exec(path);
        if (action) {
          const operation = action[2] === "confirm" ? "confirm" : "release";
          return send(res, 200, store.transition(owner, action[1], operation));
        }
        if (path === "/api/race") {
          if (raceRunning || Date.now() < nextRace) {
            throw new BookingError(429, "busy", "The lab is busy. Try again in a moment.");
          }
          raceRunning = true;
          nextRace = Date.now() + 2_000;
          try {
            return send(res, 200, await runRace());
          } finally {
            raceRunning = false;
          }
        }
      }
      throw new BookingError(404, "missing", "Unknown route.");
    } catch (error) {
      if (error instanceof BookingError) {
        return send(res, error.status, { code: error.code, message: error.message });
      }
      if (error instanceof Error && "errcode" in error && error.errcode === 5) {
        return send(res, 503, { code: "busy", message: "Database busy. Retry shortly." });
      }
      console.error("Request failed", error instanceof Error ? error.name : "Unknown");
      return send(res, 500, { code: "server", message: "Unable to process this request." });
    }
  });
}
