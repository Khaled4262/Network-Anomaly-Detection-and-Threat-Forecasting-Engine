import test from "node:test";
import assert from "node:assert/strict";
import { API_BASE_URL, errorMessage, explainRecord } from "./api.js";
import { resolveApiBase } from "./apiBase.js";

const reply = (status, body) => ({ status, json: async () => body });
const htmlReply = (status) => ({ status, json: async () => { throw new Error("bad JSON"); } });

test("a known code gets the page's own wording", async () => {
  assert.equal(await errorMessage(reply(503, { code: "model_not_ready", detail: "x" })), "The model is not ready. Try again shortly.");
  assert.equal(await errorMessage(reply(503, { code: "busy" })), "The service is busy. Try again in a moment.");
});

test("server text is never shown", async () => {
  const secret = "/app/models/x.joblib is missing. Run `python -m src.ml.train`. ValueError: 'private'";
  for (const body of [{ detail: secret }, { code: secret, detail: secret }, { code: "scoring_failed", detail: secret }, { code: "toString" }, { detail: { a: secret } }, null]) {
    for (const status of [400, 404, 500, 503]) {
      assert.match(await errorMessage(reply(status, body)), /^[A-Za-z' .]+ Try again[a-z ]*\.$/);
    }
  }
});

test("validation errors name the field, not the submitted value or the rule text", async () => {
  const detail = [
    { loc: ["body", "duration"], msg: "bad 'private'", input: "private" },
    { loc: ["body", "duration"], msg: "again" },
    { loc: ["body", "<b>private</b>"], msg: "x" },
  ];
  assert.equal(await errorMessage(reply(422, { code: "invalid_record", detail })), "Check these values: Duration (seconds).");
  assert.equal(await errorMessage(reply(422, { detail: "private" })), "Some values are not valid.");
});

test("answers without JSON fall back on the status", async () => {
  assert.equal(await errorMessage(htmlReply(429)), "The service is busy. Try again in a moment.");
  assert.equal(await errorMessage(htmlReply(502)), "The model is not ready. Try again shortly.");
  assert.equal(await errorMessage(htmlReply(418)), "Something went wrong. Try again later.");
});

test("a network failure is reported without the browser's error text", async (t) => {
  t.mock.method(globalThis, "fetch", async () => { throw new TypeError("connect ECONNREFUSED 10.0.0.5:8000"); });
  await assert.rejects(explainRecord({}), { message: "The service can't be reached. Check your connection and try again." });
});

test("scoring goes to the page's own origin by default", () => {
  assert.equal(API_BASE_URL, "/api");
  assert.equal(new URL(`${API_BASE_URL}/explain`, "https://dashboard.example").href, "https://dashboard.example/api/explain");
});

test("only HTTPS, same-origin and local addresses are accepted", () => {
  assert.equal(resolveApiBase(""), "/api");
  assert.equal(resolveApiBase("https://api.example/v1/"), "https://api.example/v1");
  for (const local of ["http://localhost:8000", "http://127.0.0.1:8000", "http://[::1]:8000"]) {
    assert.equal(resolveApiBase(local), local);
  }
  for (const unsafe of [
    "http://16.52.234.137:8000", "HTTP://api.example", "http://localhost.example", "http://localhost@api.example",
    "//api.example", "/\\api.example", "ws://api.example", "api.example",
  ]) {
    assert.throws(() => resolveApiBase(unsafe), /VITE_API_BASE_URL/, unsafe);
  }
});
