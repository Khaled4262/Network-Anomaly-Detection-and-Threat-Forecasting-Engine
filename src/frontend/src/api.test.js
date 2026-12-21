import test from "node:test";
import assert from "node:assert/strict";
import { parseErrorDetail } from "./api.js";

test("returns a server detail string", async () => {
    const response = { status: 503, json: async () => ({ detail: "Model not loaded" }) };
    assert.equal(await parseErrorDetail(response), "Model not loaded");
});
test("non-JSON fallback", async () => assert.equal(await parseErrorDetail({ status: 502, json: async () => { throw new Error("bad JSON"); } }), "Request failed with status 502"));
test("validation detail", async () => assert.equal(await parseErrorDetail({ status: 422, json: async () => ({ detail: [{ loc: ["body", "duration"], msg: "Invalid integer", input: "private" }] }) }), "duration: Invalid integer"));
test("unknown detail fallback", async () => assert.equal(await parseErrorDetail({ status: 400, json: async () => ({ detail: { unexpected: true } }) }), "Request failed with status 400"));
