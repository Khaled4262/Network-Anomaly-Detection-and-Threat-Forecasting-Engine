// In development the default goes through the Vite proxy (see vite.config.js).
export const API_BASE_URL =
  import.meta.env?.VITE_API_BASE_URL || (import.meta.env?.DEV ? "/api" : "http://127.0.0.1:8000");

export async function parseErrorDetail(response) {
  try {
    const body = await response.json();
    const detail = body?.detail;
    const messages = Array.isArray(detail)
      ? detail
        .filter((item) => typeof item?.msg === "string" && item.msg)
        .map((item) => {
          const location = Array.isArray(item.loc)
            ? item.loc.slice(item.loc[0] === "body" ? 1 : 0).join(".")
            : "";
          return [location, item.msg].filter(Boolean).join(": ");
        })
        .join("; ")
      : "";
    return (typeof detail === "string" && detail) || messages || `Request failed with status ${response.status}`;
  } catch {
    return `Request failed with status ${response.status}`;
  }
}

async function request(path, options) {
  const response = await fetch(`${API_BASE_URL}${path}`, options);
  if (!response.ok) {
    throw new Error(await parseErrorDetail(response));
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
