import test from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { build } from "vite";

const root = fileURLToPath(new URL("..", import.meta.url));

async function bundle(apiBase) {
  process.env.VITE_API_BASE_URL = apiBase;
  try {
    const { output } = await build({ root, logLevel: "silent", build: { write: false } });
    return output.filter((file) => file.type === "chunk").map((file) => file.code).join("\n");
  } finally {
    delete process.env.VITE_API_BASE_URL;
  }
}

test("the release build calls its own origin and names no plain HTTP server", async () => {
  const code = await bundle("/api");
  const hosts = [...code.matchAll(/http:\/\/([^/"'`\s]+)/g)].map((match) => match[1]);
  // React names the SVG and MathML namespaces, which are identifiers, not servers.
  assert.deepEqual(hosts.filter((host) => host !== "www.w3.org"), []);
  assert.ok(code.includes("/api"));
  assert.ok(!code.includes("uvicorn"), "development instructions are left out");
});

test("a build with a remote plain HTTP address fails", async () => {
  await assert.rejects(bundle("http://16.52.234.137:8000"), /VITE_API_BASE_URL must use https/);
});
