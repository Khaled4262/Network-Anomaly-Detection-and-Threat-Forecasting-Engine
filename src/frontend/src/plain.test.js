import test from "node:test";
import assert from "node:assert/strict";
import { ATTACK_NOTES, ATTACK_STORIES } from "./attacks.js";
import { ALL_FIELDS, EXAMPLE_ATTACK, EXAMPLE_NORMAL } from "./fields.js";
import { CLUES, describe, findClues, size, time } from "./plain.js";

test("every model feature belongs to exactly one clue", () => {
  const grouped = CLUES.flatMap((clue) => clue.features).sort();
  assert.deepEqual(grouped, ALL_FIELDS.map((field) => field.name).sort());
});

test("every attack type has a plain explanation", () => {
  assert.deepEqual(Object.keys(ATTACK_STORIES).sort(), Object.keys(ATTACK_NOTES).sort());
});

test("records read as sentences", () => {
  assert.deepEqual(describe(EXAMPLE_NORMAL), {
    kind: "A web page visit.",
    detail: "215 bytes went out and 45 KB came back. It ended normally.",
  });
  assert.equal(describe(EXAMPLE_ATTACK).detail, "No data was exchanged. Nobody ever answered.");
  assert.equal(describe({ ...EXAMPLE_NORMAL, service: "gopher" }).kind, 'A connection to the "gopher" service.');
});

test("sizes and times stay readable", () => {
  assert.equal(size(1), "1 byte");
  assert.equal(size(283618), "284 KB");
  assert.equal(time(0), "less than a second");
  assert.equal(time(280), "5 minutes");
});

test("a clue describes the feature that moved the trees", () => {
  const contributions = ALL_FIELDS.map((field) => ({ feature: field.name, contribution: 0 }));
  contributions.find((c) => c.feature === "dst_host_same_src_port_rate").contribution = 0.2;
  contributions.find((c) => c.feature === "dst_host_same_srv_rate").contribution = -0.1;
  const record = { ...EXAMPLE_NORMAL, dst_host_same_src_port_rate: 0.9 };
  assert.equal(findClues(contributions, record).attack[0].text, "90% of recent connections to this computer came from the same port.");
});

test("clues split by direction and drop the ones that didn't matter", () => {
  const contributions = ALL_FIELDS.map((field) => ({ feature: field.name, contribution: 0 }));
  const set = (name, value) => { contributions.find((c) => c.feature === name).contribution = value; };
  set("flag", 0.2);
  set("src_bytes", -0.1);
  set("dst_bytes", -0.05);
  set("duration", 0.001);
  const clues = findClues(contributions, EXAMPLE_NORMAL);
  assert.deepEqual(clues.attack.map((clue) => clue.title), ["How it ended"]);
  assert.deepEqual(clues.normal.map((clue) => [clue.title, Math.round(clue.points)]), [["Data exchanged", -15]]);
});
