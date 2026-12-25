// Turns a raw connection record into words anyone can read.

const SERVICES = {
  http: "A web page visit",
  http_443: "A secure web page visit",
  ftp: "A file transfer login",
  ftp_data: "A file transfer",
  smtp: "An email delivery",
  pop_3: "A mailbox check",
  imap4: "A mailbox check",
  telnet: "A remote login",
  ssh: "A secure remote login",
  login: "A remote login",
  domain: "A website address lookup",
  domain_u: "A website address lookup",
  ecr_i: "A ping reply",
  eco_i: "A ping",
  finger: "A request for user details",
  private: "A connection to a private service",
  other: "A connection to an uncommon service",
};

const ENDINGS = {
  SF: "It ended normally.",
  S0: "Nobody ever answered.",
  S1: "It was never closed.",
  S2: "It was only half closed.",
  S3: "It was only half closed.",
  REJ: "It was refused.",
  RSTO: "The sender cut it off.",
  RSTR: "The other side cut it off.",
  RSTOS0: "The sender gave up before it began.",
  SH: "It was closed before it began.",
  OTH: "It was already under way when recording began.",
};

const count = (value, noun) => `${value.toLocaleString("en-US")} ${noun}${value === 1 ? "" : "s"}`;
const share = (rate) => `${Math.round(rate * 100)}%`;

export function size(bytes) {
  if (bytes < 1000) return count(bytes, "byte");
  const [value, unit] = bytes < 1e6 ? [bytes / 1000, "KB"] : bytes < 1e9 ? [bytes / 1e6, "MB"] : [bytes / 1e9, "GB"];
  return `${value < 10 ? value.toFixed(1) : Math.round(value)} ${unit}`;
}

export function time(seconds) {
  if (seconds < 1) return "less than a second";
  if (seconds < 120) return count(seconds, "second");
  if (seconds < 7200) return count(Math.round(seconds / 60), "minute");
  return count(Math.round(seconds / 3600), "hour");
}

const kind = (r) => SERVICES[r.service] ?? `A connection to the "${r.service}" service`;
const ending = (r) => ENDINGS[r.flag] ?? "It ended in an unusual way.";

function data(r) {
  if (!r.src_bytes && !r.dst_bytes) return "No data was exchanged.";
  if (!r.dst_bytes) return `${size(r.src_bytes)} went out and nothing came back.`;
  if (!r.src_bytes) return `Nothing went out and ${size(r.dst_bytes)} came back.`;
  return `${size(r.src_bytes)} went out and ${size(r.dst_bytes)} came back.`;
}

export const describe = (r) => ({ kind: `${kind(r)}.`, detail: `${data(r)} ${ending(r)}` });

const ACTIONS = [
  "hot", "num_compromised", "root_shell", "su_attempted", "num_root",
  "num_file_creations", "num_shells", "num_access_files", "num_outbound_cmds",
];

const BUSY = {
  count: "to this computer within two seconds",
  srv_count: "to this service within two seconds",
  dst_host_count: "to this computer recently",
  dst_host_srv_count: "to this service on this computer recently",
};

const PATTERN = {
  same_srv_rate: "of connections in the last two seconds wanted the same service",
  diff_srv_rate: "of connections in the last two seconds wanted other services",
  srv_diff_host_rate: "of connections in the last two seconds went to other computers",
  dst_host_same_srv_rate: "of recent connections to this computer wanted the same service",
  dst_host_diff_srv_rate: "of recent connections to this computer wanted other services",
  dst_host_same_src_port_rate: "of recent connections to this computer came from the same port",
  dst_host_srv_diff_host_rate: "of recent connections to this service came from other computers",
};

// The 41 model features, sorted into things a person would call one clue. Each
// feature belongs to exactly one group, so the groups still add up to the
// model's score. `say` gets the record and the group's most influential feature,
// so the sentence is about the fact that actually moved the trees.
export const CLUES = [
  { title: "Type of connection", features: ["protocol_type", "service"], say: (r) => `${kind(r)}.` },
  { title: "How it ended", features: ["flag"], say: ending },
  { title: "Data exchanged", features: ["src_bytes", "dst_bytes"], say: data },
  { title: "How long it lasted", features: ["duration"], say: (r) => `It lasted ${time(r.duration)}.` },
  {
    title: "Login",
    features: ["logged_in", "num_failed_logins", "is_host_login", "is_guest_login"],
    say: (r) => {
      if (r.num_failed_logins) return `${count(r.num_failed_logins, "failed login")}.`;
      if (!r.logged_in) return "Nobody logged in.";
      return r.is_guest_login ? "Someone logged in as a guest." : "Someone logged in.";
    },
  },
  {
    title: "Actions inside",
    features: ACTIONS,
    say: (r) =>
      ACTIONS.some((name) => r[name] > 0)
        ? "It touched sensitive parts of the system."
        : "It touched nothing sensitive.",
  },
  {
    title: "Damaged or odd packets",
    features: ["land", "wrong_fragment", "urgent"],
    say: (r) => (r.land || r.wrong_fragment || r.urgent ? "Some were malformed." : "None."),
  },
  {
    title: "Unanswered connections nearby",
    features: ["serror_rate", "srv_serror_rate", "dst_host_serror_rate", "dst_host_srv_serror_rate"],
    say: (r, main) => `${share(r[main])} of similar recent connections got no answer.`,
  },
  {
    title: "Refused connections nearby",
    features: ["rerror_rate", "srv_rerror_rate", "dst_host_rerror_rate", "dst_host_srv_rerror_rate"],
    say: (r, main) => `${share(r[main])} of similar recent connections were refused.`,
  },
  { title: "How busy it was", features: Object.keys(BUSY), say: (r, main) => `${count(r[main], "connection")} ${BUSY[main]}.` },
  { title: "Pattern of recent connections", features: Object.keys(PATTERN), say: (r, main) => `${share(r[main])} ${PATTERN[main]}.` },
];

// What the second check found odd: the groups holding most of its score.
export function findOddities(drivers, record, limit = 2) {
  const share = Object.fromEntries(drivers.map((d) => [d.feature, d.share]));
  return CLUES.map((clue) => {
    const main = clue.features.reduce((best, name) => (share[name] > share[best] ? name : best));
    const total = clue.features.reduce((sum, name) => sum + share[name], 0);
    return { title: clue.title, text: clue.say(record, main), share: total };
  })
    .sort((a, b) => b.share - a.share)
    .filter((clue) => clue.share >= 0.1)
    .slice(0, limit);
}

// The strongest clues each way, in points of risk out of 100. Anything under
// one point is left out: it didn't matter.
export function findClues(contributions, record, limit = 3) {
  const byFeature = Object.fromEntries(contributions.map((c) => [c.feature, c.contribution * 100]));
  const scored = CLUES.map((clue) => {
    const points = clue.features.reduce((sum, name) => sum + byFeature[name], 0);
    const pull = (name) => byFeature[name] * Math.sign(points);
    const main = clue.features.reduce((best, name) => (pull(name) > pull(best) ? name : best));
    return { title: clue.title, text: clue.say(record, main), points };
  }).sort((a, b) => Math.abs(b.points) - Math.abs(a.points));
  return {
    attack: scored.filter((clue) => clue.points >= 1).slice(0, limit),
    normal: scored.filter((clue) => clue.points <= -1).slice(0, limit),
  };
}
