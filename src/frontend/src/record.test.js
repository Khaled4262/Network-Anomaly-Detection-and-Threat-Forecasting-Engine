import test from "node:test";
import assert from "node:assert/strict";
import { EXAMPLE_NORMAL } from "./fields.js";
import { toFormValues, toPayload } from "./record.js";
import { isAlarm, outcome, percent, scoreAt, treesOnly } from "./verdict.js";

test("a record survives the trip through the form", () => {
  const { payload, errors } = toPayload(toFormValues(EXAMPLE_NORMAL));
  assert.deepEqual(errors, {});
  assert.equal(payload.src_bytes, 215);
  assert.equal(payload.service, "http");
});

test("bad values are reported, never sent as zero", () => {
  const values = { ...toFormValues(EXAMPLE_NORMAL), duration: "", src_bytes: "1.5", serror_rate: "2", hot: "-1" };
  const { payload, errors } = toPayload(values);
  assert.equal(payload, null);
  assert.deepEqual(Object.keys(errors).sort(), ["duration", "hot", "serror_rate", "src_bytes"]);
});

test("an unknown service is allowed up to the API's length limit", () => {
  const withService = (service) => toPayload({ ...toFormValues(EXAMPLE_NORMAL), service });
  assert.equal(withService("x".repeat(64)).payload.service.length, 64);
  assert.deepEqual(Object.keys(withService("x".repeat(65)).errors), ["service"]);
});

test("a score exactly on the threshold is not an alarm", () => {
  assert.equal(isAlarm(0.5, 50), false);
  assert.equal(isAlarm(0.29, 29), false);
  assert.equal(isAlarm(0.51, 50), true);
});

test("outcomes compare the alarm with the true label", () => {
  assert.equal(outcome(0.9, "neptune", 50), "caught");
  assert.equal(outcome(0.1, "neptune", 50), "missed");
  assert.equal(outcome(0.1, "normal", 50), "passed");
  assert.equal(outcome(0.9, "normal", 50), "false-alarm");
});

test("totals split seen and unseen attack types", () => {
  const evaluation = {
    normal: { total: 10, above: [5, 1] },
    attacks: [{ seen: true, total: 4, above: [4, 3] }, { seen: false, total: 2, above: [1, 0] }],
  };
  const score = scoreAt(evaluation, 1);
  assert.equal(score.missed, 3);
  assert.equal(score.precision, 0.75);
  assert.equal(score.seen.recall, 0.75);
  assert.equal(score.unseen.recall, 0);
});

test("the second check adds alarms on top of the tree vote", () => {
  assert.equal(outcome(0.1, "neptune", 50, true), "caught");
  assert.equal(outcome(0.1, "normal", 50, true), "false-alarm");
  const evaluation = {
    normal: { total: 10, above: [1], extra: [2] },
    attacks: [{ seen: true, total: 10, above: [4], extra: [5] }],
  };
  const score = scoreAt(evaluation, 0);
  assert.equal(score.caught, 9);
  assert.equal(score.falseAlarms, 3);
  assert.equal(score.accuracy, 0.8);
  assert.equal(scoreAt(treesOnly(evaluation), 0).caught, 4);
});

test("rounding never claims a perfect or empty result", () => {
  assert.equal(percent(0.9999), ">99%");
  assert.equal(percent(0.0001), "<1%");
  assert.equal(percent(1), "100%");
  assert.equal(percent(0), "0%");
});
