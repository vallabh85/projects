/* Standalone numeric inference. No network, dependencies or executable model files. */
const FaultLine = (() => {
  "use strict";

  function flatten(input) {
    if (!Array.isArray(input) || input.length !== 6 ||
        !["L", "M", "H"].includes(input[0]) || !input.slice(1).every(Number.isFinite)) {
      throw new TypeError("Expected grade and five finite sensor values");
    }
    const [grade, air, process, rpm, torque, wear] = input;
    // scikit-learn converts decision-tree inputs to float32 before comparing splits.
    return [
      +(grade === "L"), +(grade === "M"), +(grade === "H"),
      air, process, rpm, torque, wear,
      process - air, rpm * torque * (Math.PI / 30), wear * torque,
    ].map(Math.fround);
  }

  function infer(model, input) {
    const vector = flatten(input);
    let logit = model.bias;
    for (const tree of model.trees) {
      let node = tree[0];
      while (typeof node !== "number") {
        const [feature, split, left, right] = node;
        node = tree[vector[feature] <= split ? left : right];
      }
      logit += node;
    }
    return Math.round(1e9 / (1 + Math.exp(-logit))) / 1e9;
  }

  /**
   * Exact Shapley values for a game in which absent inputs come from one reference
   * observation. Derived measurements are recomputed for every one of 2^6 subsets.
   */
  function explain(model, reference, input) {
    const value = [];
    for (let mask = 0; mask < 64; mask++) {
      value.push(infer(model, input.map((x, i) => mask & (1 << i) ? x : reference[i])));
    }
    const combinations = [1, 5, 10, 10, 5, 1]; // binomial coefficients C(5, k)
    const changes = input.map((_, i) => {
      let sum = 0;
      const bit = 1 << i;
      for (let mask = 0; mask < 64; mask++) {
        if (mask & bit) continue;
        let size = 0;
        for (let remaining = mask; remaining; remaining &= remaining - 1) size++;
        sum += (value[mask | bit] - value[mask]) / (6 * combinations[size]);
      }
      return sum;
    });
    return { baseline: value[0], score: value[63], changes };
  }

  function evaluate(cases, threshold) {
    if (!Number.isFinite(threshold) || threshold < 0 || threshold > 1) {
      throw new RangeError("Threshold outside [0, 1]");
    }
    const cells = { tp: [], fp: [], tn: [], fn: [] };
    cases.forEach((row, i) => {
      const positive = row[6] === 1;
      const alert = row[7] >= threshold;
      const cell = alert ? (positive ? "tp" : "fp") : (positive ? "fn" : "tn");
      cells[cell].push(i);
    });
    const { tp, fp, fn } = cells;
    const precision = tp.length / Math.max(1, tp.length + fp.length);
    const recall = tp.length / Math.max(1, tp.length + fn.length);
    return { cells, precision, recall };
  }

  return { flatten, infer, explain, evaluate };
})();

if (typeof module !== "undefined") module.exports = FaultLine;
