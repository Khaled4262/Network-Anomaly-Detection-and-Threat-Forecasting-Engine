import test from "node:test";
import assert from "node:assert/strict";
import { ENDINGS, fromAnswers, fromPaste, KINDS, readAnswers, START, SURROUNDINGS } from "./check.js";
import { ALL_FIELDS, EXAMPLE_NORMAL } from "./fields.js";

const COLUMNS = Object.keys(EXAMPLE_NORMAL);
const LINE = COLUMNS.map((name) => EXAMPLE_NORMAL[name]).join(",");

test("every combination of answers makes a complete, valid record", () => {
  for (const { service } of KINDS) {
    for (const { flag } of ENDINGS) {
      for (const { key } of SURROUNDINGS) {
        const { payload, errors } = fromAnswers({ ...START, service, flag, surroundings: key });
        assert.deepEqual(errors, {});
        assert.equal(Object.keys(payload).length, ALL_FIELDS.length);
      }
    }
  }
});

test("typed sizes are kept and untouched ones follow the kind of connection", () => {
  const { sizes } = readAnswers({ ...START, service: "smtp", src_bytes: "77" });
  assert.deepEqual(sizes, { src_bytes: "77", dst_bytes: "330", duration: "1" });
  assert.equal(fromAnswers({ ...START, src_bytes: "77" }).payload.src_bytes, 77);
  assert.deepEqual(Object.keys(fromAnswers({ ...START, src_bytes: "" }).errors), ["src_bytes"]);
});

test("questions that no longer apply don't reach the record", () => {
  const refused = fromAnswers({ ...START, service: "ssh", flag: "REJ", src_bytes: "x", num_failed_logins: "9" }).payload;
  assert.equal(refused.src_bytes, 0);
  assert.equal(refused.num_failed_logins, 0);
  assert.equal(refused.rerror_rate, 1);
  assert.equal(fromAnswers({ ...START, service: "eco_i", flag: "REJ" }).payload.flag, "SF");
});

test("a pasted record can be JSON or a dataset line, with or without its label", () => {
  for (const text of [JSON.stringify(EXAMPLE_NORMAL), LINE, `${LINE},normal`, ` ${LINE},normal,21\n`]) {
    assert.deepEqual(fromPaste(text, COLUMNS), { payload: EXAMPLE_NORMAL, error: null });
  }
});

test("a bad paste says what is wrong", () => {
  const error = (text) => fromPaste(text, COLUMNS).error;
  const json = (change) => error(JSON.stringify({ ...EXAMPLE_NORMAL, ...change }));
  assert.match(error("  "), /Paste a record/);
  assert.match(error("1,2,3"), /This has 3/);
  assert.match(error(`${LINE}\n${LINE}`), /one record/);
  assert.match(error(`[${JSON.stringify(EXAMPLE_NORMAL)}]`), /one record/);
  assert.match(error('{"duration": 0'), /complete JSON/);
  assert.match(error("{}"), /duration, protocol_type, service, flag and 37 more/);
  assert.match(json({ hot: null }), /need a value: hot\./);
  assert.match(json({ flag: "NOPE" }), /flag: Use one of SF/);
  assert.match(json({ land: 5, count: -1 }), /land: .* 1 more value needs fixing/);
});
