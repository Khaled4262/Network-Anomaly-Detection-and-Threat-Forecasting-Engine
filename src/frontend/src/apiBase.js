const LOCAL_HOSTS = ["localhost", "127.0.0.1", "[::1]"];

// Where the browser sends API calls. The default is this page's own origin, so
// records travel over whatever protects the page itself. A full address must be
// HTTPS, except on this machine. vite.config.js runs the same check, so a build
// with an unsafe address fails instead of shipping.
export function resolveApiBase(value) {
  const base = (value ?? "").trim().replace(/\/+$/, "") || "/api";
  if (/^\/[^/\\]/.test(base)) return base;

  let url;
  try {
    url = new URL(base);
  } catch {
    throw new Error("VITE_API_BASE_URL must be a path like /api or a full https:// address");
  }
  const local = url.protocol === "http:" && LOCAL_HOSTS.includes(url.hostname);
  if (url.protocol !== "https:" && !local) {
    throw new Error("VITE_API_BASE_URL must use https:// unless it points to this machine");
  }
  return base;
}
