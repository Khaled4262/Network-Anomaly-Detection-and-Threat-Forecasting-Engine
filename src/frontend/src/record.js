import { ALL_FIELDS } from "./fields.js";

// Form inputs hold strings, the API wants typed values. These convert between
// the two without silently turning a typo into a zero.
export function toFormValues(record) {
  return Object.fromEntries(ALL_FIELDS.map((field) => [field.name, String(record[field.name])]));
}

export function fieldError(field, raw) {
  const text = raw.trim();
  if (text === "") return "Enter a value";
  if (field.maxLength !== undefined && text.length > field.maxLength) return `Use ${field.maxLength} characters or fewer`;
  if (field.type === "select" && !field.options.includes(text)) return `Use one of ${field.options.join(", ")}`;
  if (!field.type.startsWith("number")) return null;

  const value = Number(text);
  if (!Number.isFinite(value)) return "Enter a number";
  if (field.type === "number-int" && !Number.isSafeInteger(value)) return "Enter a whole number";
  if (value < field.min) return `Must be ${field.min} or more`;
  if (field.max !== undefined && value > field.max) return `Must be ${field.max} or less`;
  return null;
}

// Returns { payload, errors }. payload is null while any field is invalid.
export function toPayload(values) {
  const errors = {};
  const payload = {};
  for (const field of ALL_FIELDS) {
    const error = fieldError(field, values[field.name]);
    if (error) errors[field.name] = error;
    const isText = field.name === "service" || field.name === "protocol_type" || field.name === "flag";
    payload[field.name] = isText ? values[field.name].trim() : Number(values[field.name]);
  }
  return { payload: Object.keys(errors).length ? null : payload, errors };
}
