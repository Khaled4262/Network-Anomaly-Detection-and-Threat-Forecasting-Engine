import { ALL_FIELDS } from "./fields.js";
import { toPayload } from "./record.js";

// Turns a visitor's short description, or a pasted record, into the 41 features
// the model needs. Nobody can know most of those for a single connection, so
// the rest get ordinary values and the page says so.

// `typical` pre-fills the form with sizes that are ordinary for that kind.
// `login` marks the kinds where asking about a login makes sense. For the
// others the dataset itself decides: `session` is its "logged in" value for an
// ordinary one. `quietServer` marks services that ordinary records show on
// servers with little other traffic.
export const KINDS = [
  { service: "http", protocol: "tcp", label: "Web page visit", session: 1, typical: { src_bytes: 250, dst_bytes: 1500, duration: 0 } },
  { service: "http_443", protocol: "tcp", label: "Secure web page visit (HTTPS)", session: 0, typical: { src_bytes: 1000, dst_bytes: 5000, duration: 1 } },
  { service: "smtp", protocol: "tcp", label: "Email delivery", session: 1, typical: { src_bytes: 1000, dst_bytes: 330, duration: 1 } },
  { service: "pop_3", protocol: "tcp", label: "Mailbox check", login: true, quietServer: true, typical: { src_bytes: 30, dst_bytes: 300, duration: 1 } },
  { service: "domain_u", protocol: "udp", label: "Website address lookup (DNS)", session: 0, typical: { src_bytes: 45, dst_bytes: 80, duration: 0 } },
  { service: "ftp", protocol: "tcp", label: "File transfer login (FTP)", login: true, quietServer: true, typical: { src_bytes: 220, dst_bytes: 760, duration: 20 } },
  { service: "ssh", protocol: "tcp", label: "Secure remote login (SSH)", login: true, quietServer: true, typical: { src_bytes: 2000, dst_bytes: 3000, duration: 60 } },
  { service: "telnet", protocol: "tcp", label: "Remote login (Telnet)", login: true, quietServer: true, typical: { src_bytes: 150, dst_bytes: 1500, duration: 60 } },
  { service: "eco_i", protocol: "icmp", label: "Ping", session: 0, typical: { src_bytes: 30, dst_bytes: 0, duration: 0 } },
  { service: "private", protocol: "tcp", label: "Something else", session: 0, typical: { src_bytes: 100, dst_bytes: 100, duration: 0 } },
];

// Only TCP has these endings. The dataset marks every other connection "SF".
export const ENDINGS = [
  { flag: "SF", label: "It finished normally" },
  { flag: "S0", label: "Nobody answered", empty: true },
  { flag: "REJ", label: "It was refused", empty: true },
  { flag: "RSTO", label: "The sender cut it off" },
  { flag: "RSTR", label: "The other side cut it off" },
  { flag: "S1", label: "It was never closed" },
];

const NO_ERRORS = {
  serror_rate: 0, srv_serror_rate: 0, rerror_rate: 0, srv_rerror_rate: 0,
  dst_host_serror_rate: 0, dst_host_srv_serror_rate: 0, dst_host_rerror_rate: 0, dst_host_srv_rerror_rate: 0,
};
const ONE_SERVICE = {
  same_srv_rate: 1, diff_srv_rate: 0, srv_diff_host_rate: 0,
  dst_host_count: 255, dst_host_srv_count: 255, dst_host_same_srv_rate: 1, dst_host_diff_srv_rate: 0,
  dst_host_same_src_port_rate: 0, dst_host_srv_diff_host_rate: 0,
};
const QUIET_SERVER = {
  dst_host_count: 30, dst_host_srv_count: 4, dst_host_same_srv_rate: 0.13, dst_host_diff_srv_rate: 0.1,
  dst_host_same_src_port_rate: 0.03,
};
const MANY_SERVICES = {
  ...ONE_SERVICE, same_srv_rate: 0.05, diff_srv_rate: 0.07,
  dst_host_srv_count: 10, dst_host_same_srv_rate: 0.04, dst_host_diff_srv_rate: 0.07,
};

// What else was happening, as values for the 19 features about nearby traffic.
export const SURROUNDINGS = [
  { key: "quiet", label: "Nothing unusual" },
  { key: "repeated", label: "Hundreds more just like it", values: { ...NO_ERRORS, ...ONE_SERVICE, count: 300, srv_count: 300 } },
  {
    key: "unanswered",
    label: "Hundreds of connections nobody answered",
    values: {
      ...NO_ERRORS, ...MANY_SERVICES, count: 200, srv_count: 10,
      serror_rate: 1, srv_serror_rate: 1, dst_host_serror_rate: 1, dst_host_srv_serror_rate: 1,
    },
  },
  {
    key: "refused",
    label: "Hundreds of refused tries at many services",
    values: {
      ...NO_ERRORS, ...MANY_SERVICES, count: 200, srv_count: 2, same_srv_rate: 0.01, diff_srv_rate: 0.9,
      dst_host_srv_count: 2, dst_host_same_srv_rate: 0.01, dst_host_diff_srv_rate: 0.9,
      rerror_rate: 1, srv_rerror_rate: 1, dst_host_rerror_rate: 1, dst_host_srv_rerror_rate: 1,
    },
  },
];

export const START = { service: "http", flag: "SF", logged_in: "1", num_failed_logins: "0", surroundings: "quiet" };

// With nothing else going on, the two-second window holds only this connection,
// so its own ending is the whole error rate.
function quiet(kind, flag) {
  const unanswered = ["S0", "S1"].includes(flag) ? 1 : 0;
  const refused = ["REJ", "RSTO", "RSTR"].includes(flag) ? 1 : 0;
  return {
    ...NO_ERRORS, ...ONE_SERVICE, ...(kind.quietServer && QUIET_SERVER), count: 1, srv_count: 1,
    serror_rate: unanswered, srv_serror_rate: unanswered, rerror_rate: refused, srv_rerror_rate: refused,
  };
}

// Which questions apply, and the answers in force: what the visitor typed, or
// else the ordinary value for this kind of connection.
export function readAnswers(answers) {
  const kind = KINDS.find((k) => k.service === answers.service);
  const endings = kind.protocol === "tcp" ? ENDINGS : ENDINGS.slice(0, 1);
  const ending = endings.find((e) => e.flag === answers.flag) ?? endings[0];
  const sizes = Object.keys(kind.typical);
  return {
    kind,
    endings,
    flag: ending.flag,
    askSizes: !ending.empty,
    askLogin: Boolean(kind.login) && !ending.empty,
    sizes: Object.fromEntries(sizes.map((name) => [name, answers[name] ?? String(kind.typical[name])])),
  };
}

// Returns { payload, errors } like toPayload.
export function fromAnswers(answers) {
  const { kind, flag, askSizes, askLogin, sizes } = readAnswers(answers);
  const nearby = SURROUNDINGS.find((s) => s.key === answers.surroundings).values ?? quiet(kind, flag);
  const values = {
    ...Object.fromEntries(ALL_FIELDS.map((field) => [field.name, 0])),
    ...nearby,
    protocol_type: kind.protocol,
    service: kind.service,
    flag,
    ...(askSizes && { ...sizes, logged_in: kind.session ?? 0 }),
    ...(askLogin && { logged_in: answers.logged_in, num_failed_logins: answers.num_failed_logins }),
  };
  return toPayload(Object.fromEntries(Object.entries(values).map(([name, value]) => [name, String(value)])));
}

const listed = (names) => (names.length > 4 ? `${names.slice(0, 4).join(", ")} and ${names.length - 4} more` : names.join(", "));

// Reads one pasted record: JSON with the feature names, or a line of the NSL-KDD
// files, which may end with the attack name and a difficulty score. `columns` is
// the order of the values in such a line. Returns { payload, error }.
export function fromPaste(text, columns) {
  const fail = (error) => ({ payload: null, error });
  const trimmed = text.trim();
  if (!trimmed) return fail("Paste a record first.");

  let record;
  if (/^[{[]/.test(trimmed)) {
    try {
      record = JSON.parse(trimmed);
    } catch {
      return fail("This isn't complete JSON. Check that you copied all of it, including the last bracket.");
    }
    if (Array.isArray(record)) return fail("Paste one record at a time, without the square brackets around it.");
  } else {
    if (/[\r\n]/.test(trimmed)) return fail("Paste one record at a time, on a single line.");
    const parts = trimmed.split(",");
    if (parts.length < columns.length || parts.length > columns.length + 2) {
      return fail(`A record has ${columns.length} values separated by commas. This has ${parts.length}.`);
    }
    record = Object.fromEntries(columns.map((name, i) => [name, parts[i]]));
  }

  const usable = (name) => Object.hasOwn(record, name) && ["string", "number"].includes(typeof record[name]);
  const missing = columns.filter((name) => !usable(name));
  if (missing.length) return fail(`These need a value: ${listed(missing)}.`);

  const { payload, errors } = toPayload(Object.fromEntries(columns.map((name) => [name, String(record[name]).trim()])));
  const [first] = Object.entries(errors);
  if (first) {
    const others = Object.keys(errors).length - 1;
    return fail(`${first[0]}: ${first[1]}.${others ? ` ${others} more ${others === 1 ? "value needs" : "values need"} fixing.` : ""}`);
  }
  return { payload, error: null };
}
