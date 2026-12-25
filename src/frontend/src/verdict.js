// The tree vote's rule: strictly above the line is an alarm. A connection is
// flagged if the trees raise it or the second check finds it unusual, which at a
// threshold of 50 matches the API's own /predict.
export const isAlarm = (risk, threshold) => Number((risk * 100).toFixed(7)) > threshold;

export function outcome(risk, target, threshold, unusual = false) {
  const alarm = unusual || isAlarm(risk, threshold);
  if (target === "normal") return alarm ? "false-alarm" : "passed";
  return alarm ? "caught" : "missed";
}

// Records in a group flagged at a threshold. `extra` holds the ones only the
// second check found.
export const flagged = (row, threshold) => row.above[threshold] + (row.extra?.[threshold] ?? 0);

// The same test results with the second check switched off.
export function treesOnly(evaluation) {
  const strip = ({ extra: _extra, ...row }) => row;
  return { ...evaluation, normal: strip(evaluation.normal), attacks: evaluation.attacks.map(strip) };
}

// Totals for the whole test set at one threshold.
export function scoreAt(evaluation, threshold) {
  const { normal, attacks } = evaluation;
  const sum = (rows, pick) => rows.reduce((total, row) => total + pick(row), 0);
  const group = (rows) => {
    const total = sum(rows, (row) => row.total);
    const caught = sum(rows, (row) => flagged(row, threshold));
    return { total, caught, missed: total - caught, recall: total ? caught / total : 0 };
  };

  const all = group(attacks);
  const falseAlarms = flagged(normal, threshold);
  const alarms = all.caught + falseAlarms;
  return {
    ...all,
    falseAlarms,
    normalTotal: normal.total,
    falseAlarmRate: falseAlarms / normal.total,
    accuracy: (all.caught + normal.total - falseAlarms) / (all.total + normal.total),
    precision: alarms ? all.caught / alarms : null,
    seen: group(attacks.filter((row) => row.seen)),
    unseen: group(attacks.filter((row) => !row.seen)),
  };
}

export function percent(fraction, digits = 0) {
  const value = fraction * 100;
  // Don't let rounding claim a perfect or empty result that isn't one.
  const limit = 10 ** -digits;
  if (value > 0 && value < limit / 2) return `<${limit}%`;
  if (value < 100 && value > 100 - limit / 2) return `>${(100 - limit).toFixed(digits)}%`;
  return `${value.toFixed(digits)}%`;
}
