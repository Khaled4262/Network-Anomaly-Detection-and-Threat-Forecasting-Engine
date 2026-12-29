import { resolveApiBase } from "./apiBase.js";
import { FIELDS_BY_NAME } from "./fields.js";

export const API_BASE_URL = resolveApiBase(import.meta.env?.VITE_API_BASE_URL);

const BUSY = "The service is busy. Try again in a moment.";
const NOT_READY = "The model is not ready. Try again shortly.";
const TOO_LARGE = "That request is too large.";
const UNKNOWN = "Something went wrong. Try again later.";

// Codes come from src/backend/errors.py. The page shows its own wording and never
// the server's text, so nothing internal can reach the screen through an error.
const BY_CODE = {
  busy: BUSY,
  model_not_ready: NOT_READY,
  request_too_large: TOO_LARGE,
  scoring_failed: "This connection couldn't be scored. Try again later.",
  results_unavailable: "The test results are not available right now. Try again later.",
};
// Answers from the web server in front of the API have a status but no code.
const BY_STATUS = { 413: TOO_LARGE, 429: BUSY, 502: NOT_READY, 503: BUSY, 504: BUSY };

function invalidRecordMessage(detail) {
  const names = Array.isArray(detail) ? detail.map((item) => item?.loc?.[1]) : [];
  const labels = [...new Set(names)].filter((name) => Object.hasOwn(FIELDS_BY_NAME, name)).map((name) => FIELDS_BY_NAME[name].label);
  return labels.length ? `Check these values: ${labels.join(", ")}.` : "Some values are not valid.";
}

export async function errorMessage(response) {
  const body = await response.json().catch(() => null);
  if (response.status === 422) return invalidRecordMessage(body?.detail);
  if (Object.hasOwn(BY_CODE, body?.code ?? "")) return BY_CODE[body.code];
  return BY_STATUS[response.status] ?? UNKNOWN;
}

async function request(path, options) {
  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, options);
  } catch (err) {
    if (options?.signal?.aborted) throw err;
    throw new Error("The service can't be reached. Check your connection and try again.", { cause: err });
  }
  if (!response.ok) {
    throw new Error(await errorMessage(response));
  }
  return response.json();
}

// Scores one record and returns every tree's path plus each feature's share.
export const explainRecord = (record, signal) =>
  request("/explain", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(record),
    signal,
  });

// Held-out test results at every whole-percent threshold.
export const fetchEvaluation = () => request("/evaluation");

// A random sample of held-out records with their true labels.
export const fetchReplay = () => request("/replay");
