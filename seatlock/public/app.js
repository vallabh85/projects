const $ = id => document.getElementById(id);
const money = number => "₹" + number.toLocaleString("en-IN");

let showId = "evening";
let state;
let receivedAt;
let groupSize = 2;
let selected = new Set();
let pending;
let busy = false;
let offline = false;
let generation = 0;

function element(type, text = "", style = "") {
  const node = document.createElement(type);
  node.textContent = text;
  node.className = style;
  return node;
}

function notice(message = "") {
  $("notice").textContent = message;
  $("notice").hidden = !message;
}

async function request(path, body, key) {
  const options = { signal: AbortSignal.timeout(8000) };
  if (body) {
    options.method = "POST";
    options.headers = { "Content-Type": "application/json" };
    if (key) options.headers["Idempotency-Key"] = key;
    options.body = JSON.stringify(body);
  }
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw Object.assign(new Error(data.message), { status: response.status });
  return data;
}

function buildMap() {
  let row;
  let lastPrice;
  for (const { id, price } of state.seats) {
    if (price !== lastPrice) {
      const title = (lastPrice ? "Premium" : "Standard") + " · " + money(price);
      $("map").append(element("div", title, "tier"));
      lastPrice = price;
    }
    const letter = id[0];
    const number = Number(id.slice(1));
    if (number === 1) {
      row = element("div", "", "row");
      row.append(element("strong", letter));
      $("map").append(row);
    }
    const button = element("button");
    button.id = "seat-" + id;
    button.onclick = () => {
      if (busy || state.hold) return;
      notice();
      if (selected.has(id)) selected.delete(id);
      else if (selected.size < state.maxSeats) selected.add(id);
      else return notice("You can hold up to six seats at once.");
      render();
    };
    row.append(button);
    if (state.aislesAfter.includes(number)) row.append(element("span"));
  }
  for (const line of document.querySelectorAll(".row")) {
    line.append(line.firstChild.cloneNode(true));
  }
  for (const show of state.shows) {
    const button = element("button", show.time);
    button.id = "show-" + show.id;
    button.onclick = async () => {
      if (show.id === showId || state.hold || busy) return;
      busy = true;
      render();
      notice();
      await refresh(show.id);
      busy = false;
      render();
    };
    $("times").append(button);
  }
}

function secondsLeft() {
  if (!state?.hold) return 0;
  const elapsed = performance.now() - receivedAt;
  return Math.max(0, Math.ceil((state.hold.expiresAt - state.now - elapsed) / 1000));
}

function countdown() {
  const left = secondsLeft();
  $("timer").textContent = Math.floor(left / 60) + ":" + String(left % 60).padStart(2, "0");
}

function render() {
  if (!state) return;
  const hold = state.hold;
  const locked = busy || offline;
  const choices = new Set(hold ? hold.seats : selected);
  let total = 0;
  let available = 0;
  for (const { id, price, state: status } of state.seats) {
    const button = $("seat-" + id);
    const picked = choices.has(id);
    if (picked) total += price;
    if (status === "available") available++;
    button.disabled = locked || !!hold || status !== "available";
    const label = picked ? "selected" : status;
    button.className = "seat " + label;
    button.textContent = status === "booked" ? "×" : id.slice(1);
    button.setAttribute("aria-pressed", String(picked));
    button.setAttribute("aria-label", `${id}, ${money(price)}, ${label}`);
  }
  for (const show of state.shows) {
    const button = $("show-" + show.id);
    button.setAttribute("aria-pressed", String(show.id === showId));
    button.disabled = locked || !!hold;
  }
  $("available").textContent = offline ? "Offline" : available + " available";
  $("available").classList.toggle("off", offline);
  $("count").hidden = !state.tickets.length;
  $("count").textContent = state.tickets.length;
  $("size").textContent = groupSize;
  $("minus").disabled = locked || groupSize === 1;
  $("plus").disabled = locked || groupSize === state.maxSeats;
  $("picker").hidden = !!hold;
  $("timer-box").hidden = !hold;
  $("suggest").disabled = locked;
  $("clear").hidden = !!hold || !selected.size;
  $("chosen").replaceChildren(...Array.from(choices, id => element("span", id, "chip")));
  if (!choices.size) $("chosen").textContent = "Select on the map or use auto-pick.";
  $("total").textContent = money(total);
  $("action").textContent = hold ? "Confirm booking" : "Hold seats";
  $("submit").disabled = locked || !choices.size || (!!hold && !secondsLeft());
  $("release").hidden = !hold;
  $("release").disabled = locked;
  $("hint").textContent = hold ? "Demo booking · No payment required."
    : `Holds last ${state.holdMs / 60000} minutes. No payment required.`;
  countdown();
}

async function refresh(target = showId) {
  const current = ++generation;
  try {
    const update = await request("/api/shows/" + target);
    // Ignore a slow poll that finished after a mutation or a change of show.
    if (current !== generation) return;
    if (showId !== target || update.hold) selected.clear();
    if (!busy && state?.hold && !update.hold) {
      notice(secondsLeft() ? "Your hold changed in another tab." : "Your hold expired. Choose seats again.");
    }
    if (!update.hold && selected.size) {
      const available = new Set(update.seats.filter(s => s.state === "available").map(s => s.id));
      if ([...selected].some(id => !available.has(id))) {
        selected.clear();
        notice("Another buyer took a seat in your selection. Please choose again.");
      }
    }
    showId = target;
    const initial = !state;
    state = update;
    receivedAt = performance.now();
    if (initial) buildMap();
    $("sync").textContent = "Live availability";
    $("sync").classList.remove("off");
    if (offline) notice();
    offline = false;
  } catch {
    if (current !== generation) return;
    offline = true;
    $("sync").textContent = "Reconnecting…";
    $("sync").classList.add("off");
    $("available").textContent = "Offline";
    notice("Cinema unavailable. Retrying automatically.");
  }
  render();
}

async function reserve(action) {
  if (busy || offline || !state) return;
  const hold = state.hold;
  const body = { showId, seats: [...selected].sort() };
  if (!hold && !body.seats.length) return;
  ++generation;
  busy = true;
  notice();
  render();
  try {
    if (hold) {
      const receipt = await request(`/api/holds/${hold.id}/${action}`, {});
      if (action === "confirm") tickets([receipt], true);
    } else {
      const fingerprint = JSON.stringify(body);
      if (pending?.fingerprint !== fingerprint) {
        pending = { fingerprint, key: crypto.getRandomValues(new Uint32Array(4)).join("-") };
      }
      const result = await request("/api/holds", body, pending.key);
      pending = null;
      if (result.reservation.state !== "held") notice("This request has already closed. Try a new hold.");
    }
    selected.clear();
  } catch (error) {
    if (error.status && error.status < 500) pending = null;
    notice(error.status ? error.message : "Connection interrupted. Check your seats before retrying.");
  } finally {
    await refresh();
    if (state.hold) pending = null;
    busy = false;
    render();
  }
}

function dialog(title, label, onClick) {
  $("modal-title").textContent = title;
  $("content").replaceChildren();
  $("modal-action").textContent = label;
  $("modal-action").disabled = false;
  $("modal-action").onclick = onClick;
  if (!$("modal").open) $("modal").showModal();
}

function close() { $("modal").close(); }

function tickets(items, confirmed = false) {
  dialog(confirmed ? "Booking confirmed" : "My tickets", "Done", close);
  if (!items.length) $("content").append(element("p", "Your confirmed demo tickets will appear here."));
  for (const ticket of items) {
    const time = state.shows.find(s => s.id === ticket.showId).time;
    const card = element("div", "", "receipt");
    const details = element("div", "", "line");
    details.append(element("strong", time + " · Screen 2"), element("strong", money(ticket.total)));
    const seats = element("div", "", "line");
    seats.append(element("span", ticket.seats.join(", ")), element("code", "#" + ticket.id.slice(0, 8).toUpperCase()));
    card.append(element("div", "The Last Signal", "stub"), details, seats);
    $("content").append(card);
  }
  if (items.length) $("content").append(element("p", "Orion Cinemas, Hyderabad · Demo only. Tickets stay in this browser session for up to 24 hours."));
}

function raceLab() {
  dialog("Race lab", "Run the race", startRace);
  $("content").append(element("p",
    "Eight buyers try to book E6 at the same time. Each runs in a separate worker against a fresh SQLite database. Your cinema seats are safe."));
}

async function startRace() {
  const button = $("modal-action");
  button.disabled = true;
  button.textContent = "Racing…";
  try {
    const result = await request("/api/race", {});
    if (!$("modal").open || button.onclick !== startRace) return;
    const winner = result.attempts.find(item => item.outcome === "booked");
    $("content").replaceChildren(
      element("p", `Buyer ${winner.buyer} booked E6. The database has exactly one confirmed claim for this seat.`),
      element("p", `${result.booked} booking  ·  ${result.conflicts} conflicts`, "result"),
    );
    for (const item of result.attempts) {
      const won = item.outcome === "booked";
      const row = element("div", "", "line attempt" + (won ? " won" : ""));
      row.append(element("span", "Buyer " + item.buyer), element("span", won ? "Booked" : "Conflict"),
        element("span", item.ms.toFixed(2) + " ms"));
      $("content").append(row);
    }
  } catch (error) {
    if (button.onclick === startRace) {
      $("content").replaceChildren(element("p", error.status ? error.message : "Could not run the experiment."));
    }
  } finally {
    if (button.onclick === startRace) {
      button.textContent = "Done";
      button.disabled = false;
      button.onclick = close;
    }
  }
}

$("minus").onclick = () => { groupSize--; render(); };
$("plus").onclick = () => { groupSize++; render(); };
$("clear").onclick = () => { selected.clear(); notice(); render(); };
$("suggest").onclick = () => {
  const group = state.suggestions[groupSize - 1];
  if (!group.length) return notice("No adjacent seats for this group. Try another showtime or pick seats manually.");
  selected = new Set(group);
  notice();
  render();
};
$("submit").onclick = () => reserve("confirm");
$("release").onclick = () => reserve("release");
$("tickets").onclick = () => tickets(state?.tickets ?? []);
$("race").onclick = raceLab;
$("dismiss").onclick = close;
$("modal").addEventListener("click", event => {
  if (event.target !== $("modal")) return;
  const box = $("modal").getBoundingClientRect();
  if (event.clientX < box.left || event.clientX > box.right ||
      event.clientY < box.top || event.clientY > box.bottom) close();
});

await refresh();
let nextPoll = performance.now() + 3000;
let polling = false;
setInterval(async () => {
  if (busy || document.hidden || polling) return;
  countdown();
  if (performance.now() >= nextPoll || (!offline && state?.hold && !secondsLeft())) {
    polling = true;
    try {
      await refresh();
    } finally {
      nextPoll = performance.now() + 3000;
      polling = false;
    }
  }
}, 250);
document.addEventListener("visibilitychange", () => {
  if (!document.hidden && !busy) refresh();
});
