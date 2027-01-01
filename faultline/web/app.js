(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const payload = JSON.parse($("data").textContent);
  const { model, cases, results, reference, referenceId, bounds, startId } = payload;
  const labels = ["Product grade", "Air temperature", "Process temperature", "Rotational speed", "Torque", "Tool wear"];
  const units = ["", "K", "K", "rpm", "Nm", "min"];
  const decimals = [0, 1, 1, 0, 1, 0];
  const tuned = results.models.at(-1).threshold;
  const fmt = value => Number(value).toLocaleString("en-US");
  const percent = value => (100 * value).toFixed(1) + "%";
  const points = value => (100 * value).toFixed(2);
  let threshold = tuned;
  let activeId = +$("example").value;
  let input;
  let outcomes;
  const cursors = { tp: 0, tn: 0, fp: 0, fn: 0 };

  function make(tag, text = "", cls = "") {
    const node = document.createElement(tag);
    node.textContent = text;
    node.className = cls;
    return node;
  }

  function paintSlider(slider) {
    const fraction = (slider.valueAsNumber - Number(slider.min)) / (slider.max - slider.min);
    slider.style.setProperty("--pct", (100 * fraction) + "%");
  }

  function setupSensors() {
    for (const button of document.querySelectorAll("[data-grade]")) {
      button.onclick = () => { input[0] = button.dataset.grade; refresh(); };
    }
    bounds.forEach(([min, max], index) => {
      const i = index + 1;
      const container = make("div", "", "sensor");
      const row = make("div", "", "row");
      const slider = make("input");
      slider.type = "range";
      slider.id = "sensor" + i;
      slider.min = min;
      slider.max = max;
      slider.step = decimals[i] ? 0.1 : 1;
      const name = make("label", labels[i]);
      name.htmlFor = slider.id;
      const output = make("output");
      output.id = "reading" + i;
      output.setAttribute("for", slider.id);
      slider.oninput = () => { input[i] = slider.valueAsNumber; refresh(); };
      row.append(name, output);
      container.append(row, slider);
      $("sensorList").append(container);
    });
  }

  function renderExplanation(explanation) {
    const { baseline, changes } = explanation;
    $("relative").textContent = `Contribution from each input relative to training record #${referenceId} (${points(baseline)} points).`;
    const ordered = changes.map((value, i) => ({ value, name: labels[i] }))
      .sort((a, b) => Math.abs(b.value) - Math.abs(a.value));
    const max = Math.abs(ordered[0].value) || 1;
    $("drivers").replaceChildren();
    for (const { name, value } of ordered) {
      const sign = value < 0 ? "−" : value > 0 ? "+" : "";
      const kind = value < 0 ? "negative" : value > 0 ? "positive" : "zero";
      const row = make("div", "", "driver " + kind);
      const track = make("div", "", "track");
      const bar = make("div", "", "bar");
      bar.style.width = (50 * Math.abs(value) / max) + "%";
      track.append(bar);
      const amount = value && Math.abs(value) < 0.00005 ? "<0.01" : points(Math.abs(value));
      row.append(make("span", name), track, make("b", sign + amount));
      $("drivers").append(row);
    }
  }

  function refresh() {
    const original = cases[activeId - startId];
    const edited = input.some((x, i) => x !== original[i]);
    for (const button of document.querySelectorAll("[data-grade]")) {
      button.setAttribute("aria-pressed", String(input[0] === button.dataset.grade));
    }
    for (let i = 1; i <= 5; i++) {
      const field = $("sensor" + i);
      field.value = input[i];
      paintSlider(field);
      const value = input[i].toFixed(decimals[i]);
      $("reading" + i).replaceChildren(value, make("span", units[i]));
      field.setAttribute("aria-valuetext", value + " " + units[i]);
    }
    const explanation = FaultLine.explain(model, reference, input);
    const flagged = explanation.score >= threshold;
    $("score").textContent = points(explanation.score);
    $("limit").textContent = points(threshold);
    $("status").classList.toggle("flagged", flagged);
    $("status").innerHTML = flagged
      ? '<svg><use href="#alert"/></svg>Alert raised'
      : '<svg><use href="#check"/></svg>Below threshold';
    if (edited) {
      $("ground").replaceChildren("Edited case · ", make("b", "No recorded label"), " · Score " + points(explanation.score));
    } else {
      $("ground").replaceChildren("Recorded outcome · ", make("b", original[6] ? "Machine failure" : "No failure"));
    }
    renderExplanation(explanation);
  }

  function outcomeName(row) {
    if (row[7] >= threshold) return row[6] ? "Detected failure" : "False alarm";
    return row[6] ? "Missed failure" : "Normal reading";
  }

  function updateMenu() {
    for (const option of $("example").options) {
      const row = cases[Number(option.value) - startId];
      option.textContent = "#" + option.value + " · " + outcomeName(row);
    }
  }

  function load(id) {
    activeId = id;
    input = cases[id - startId].slice(0, 6);
    $("extra")?.remove();
    if (![...$("example").options].some(option => Number(option.value) === id)) {
      const extra = make("option");
      extra.value = id;
      extra.id = "extra";
      $("example").append(extra);
    }
    updateMenu();
    $("example").value = id;
    refresh();
  }

  function setThreshold(value) {
    threshold = value;
    $("cutValue").textContent = points(value) + " / 100";
    $("cut").value = 100 * value;
    $("cut").setAttribute("aria-valuetext", points(value) + " points");
    paintSlider($("cut"));
    $("tuned").setAttribute("aria-pressed", String(value === tuned));
    $("half").setAttribute("aria-pressed", String(value === 0.5));
    outcomes = FaultLine.evaluate(cases, value);
    const { cells, precision, recall } = outcomes;
    $("precision").textContent = cells.tp.length + cells.fp.length ? percent(precision) : "—";
    $("recall").textContent = percent(recall);
    $("alerts").textContent = fmt(cells.tp.length + cells.fp.length) + " alerts";
    for (const button of document.querySelectorAll("[data-group]")) {
      const key = button.dataset.group;
      button.querySelector("strong").textContent = fmt(cells[key].length);
      button.disabled = !cells[key].length;
      cursors[key] = 0;
    }
    updateMenu();
    refresh();
  }

  function tab(report) {
    $("sim").hidden = report;
    $("evaluation").hidden = !report;
    $("simTab").setAttribute("aria-pressed", String(!report));
    $("evalTab").setAttribute("aria-pressed", String(report));
    window.scrollTo(0, 0);
  }

  for (const { name, test } of results.models) {
    const row = make("tr");
    for (const cell of [
      name, test.average_precision.toFixed(4), test.tp + test.fp ? percent(test.precision) : "—",
      percent(test.recall), test.fp, test.fn,
    ]) {
      const td = make("td", cell);
      td.dataset.label = document.querySelectorAll("thead th")[row.children.length].textContent;
      row.append(td);
    }
    $("models").append(row);
  }
  for (const button of document.querySelectorAll("[data-group]")) {
    button.onclick = () => {
      const key = button.dataset.group;
      const indices = outcomes.cells[key];
      load(startId + indices[cursors[key]++ % indices.length]);
      tab(false);
    };
  }

  $("example").onchange = event => load(Number(event.target.value));
  $("reset").onclick = () => load(activeId);
  $("simTab").onclick = () => tab(false);
  $("evalTab").onclick = () => tab(true);
  document.querySelector(".thresholdLink").onclick = () => tab(true);
  $("tuned").onclick = () => setThreshold(tuned);
  $("half").onclick = () => setThreshold(0.5);
  $("cut").oninput = event => setThreshold(event.target.valueAsNumber / 100);
  $("explain").onclick = () => $("details").showModal();
  $("done").onclick = () => $("details").close();
  setupSensors();
  load(activeId);
  setThreshold(tuned);
})();
