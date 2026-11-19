import assert from "node:assert/strict";
import { test } from "node:test";
import { localWorkspaceRequest, workspaceCredential } from "../server/workspaceAccess.mjs";
import { Api } from "../.test/api.js";

test("the workspace server selects its configured key without a browser login", () => {
  assert.equal(workspaceCredential({ API_KEYS: JSON.stringify({ local: { role: "admin" }, review: { role: "reviewer" } }) }), "local");
  assert.equal(workspaceCredential({ STUDIO_API_KEY: "explicit" }), "explicit");
  assert.throws(() => workspaceCredential({ API_KEYS: "{}" }), /Configure/);
  assert.throws(() => workspaceCredential({ API_KEYS: JSON.stringify({ a: { role: "admin" }, b: { role: "admin" } }) }), /Configure/);
});

test("only same-origin requests to loopback hosts can use automatic workspace access", () => {
  assert.equal(localWorkspaceRequest({ host: "127.0.0.1:5173", origin: "http://127.0.0.1:5173" }), true);
  assert.equal(localWorkspaceRequest({ host: "localhost:5173", "sec-fetch-site": "same-origin" }), true);
  for (const headers of [
    { host: "127.0.0.1:5173", origin: "https://evil.invalid" },
    { host: "127.0.0.1:5173", "sec-fetch-site": "cross-site" },
    { host: "evil.invalid:5173" },
    { host: "127.0.0.1:5173", origin: "null" },
  ]) assert.equal(localWorkspaceRequest(headers), false);
});

test("the browser API client sends no workspace secret", async () => {
  const previous = globalThis.fetch;
  globalThis.fetch = async (path, options) => {
    assert.equal(options.headers.Authorization, undefined);
    return new Response(path.includes("media") ? "audio bytes" : JSON.stringify({ status: "ok" }));
  };
  try {
    const api = new Api();
    assert.equal((await api.request("/v1/me")).status, "ok");
    await api.blob("/v1/media/test");
  } finally { globalThis.fetch = previous; }
});
