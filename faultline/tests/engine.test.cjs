const assert = require("node:assert/strict");
const fs = require("node:fs");
const test = require("node:test");
const engine = require("../web/engine.js");
const html = fs.readFileSync("FaultLine.html", "utf8");
const data = JSON.parse(html.match(/<script id="data" type="application\/json">(.+?)<\/script>/s)[1]);
const { cases, model, reference, results } = data;
const published = fs.readFileSync("results/predictions.csv", "utf8").trim().split(/\r?\n/).slice(1);

test("the checked-in standalone file includes the current web sources", () => {
  for (const asset of ["style.css", "motor.svg", "engine.js", "app.js"]) {
    assert.ok(html.includes(fs.readFileSync("web/" + asset, "utf8")), asset);
  }
  assert.equal(html.includes("{{BUNDLE}}"), false);
  assert.deepEqual(results, JSON.parse(fs.readFileSync("results/metrics.json")));
});

test("browser inference agrees with Python for all 2,000 observations", () => {
  assert.equal(cases.length, 2000);
  assert.equal(published.length, 2000);
  cases.forEach((row, i) => {
    const [id, truth, pythonScore] = published[i].split(",").map(Number);
    assert.equal(id, i + data.startId);
    assert.equal(truth, row[6]);
    assert.equal(pythonScore, row[7]);
    assert.ok(Math.abs(engine.infer(model, row.slice(0, 6)) - pythonScore) <= 1e-9, "ID " + id);
  });
});

test("Shapley contributions sum to the score difference across the full test set", () => {
  for (const row of cases) {
    const { score, changes, baseline } = engine.explain(model, reference, row.slice(0, 6));
    const sum = changes.reduce((acc, x) => acc + x, baseline);
    assert.ok(Math.abs(sum - score) < 1e-10);
    changes.forEach((delta, i) => {
      if (row[i] === reference[i]) assert.equal(delta, 0);
    });
  }
});

test("both threshold presets reproduce the recorded outcomes", () => {
  const final = results.models.at(-1);
  for (const [threshold, expected] of [[final.threshold, final.test], [0.5, results.default_0_5]]) {
    const { cells } = engine.evaluate(cases, threshold);
    for (const [key, group] of Object.entries(cells)) assert.equal(group.length, expected[key]);
    assert.equal(new Set(Object.values(cells).flat()).size, cases.length);
  }
});

test("invalid model input and thresholds fail, inclusive boundaries alert", () => {
  assert.throws(() => engine.infer(model, ["X", 1, 2, 3, 4, 5]), TypeError);
  assert.throws(() => engine.infer(model, ["L", 1, 2, NaN, 4, 5]), TypeError);
  assert.throws(() => engine.evaluate(cases, -1), RangeError);
  assert.throws(() => engine.evaluate(cases, NaN), RangeError);
  assert.equal(engine.evaluate([cases[0]], cases[0][7]).cells.fp.length, 1);
});
