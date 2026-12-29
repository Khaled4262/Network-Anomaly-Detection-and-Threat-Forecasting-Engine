import { COMMON_SERVICES } from "../fields";

// The datalist is rendered once, by RecordEditor.
export const SERVICE_LIST_ID = "service-options";
export const SERVICE_OPTIONS = COMMON_SERVICES;

const YES_NO = { 0: "No", 1: "Yes" };

export default function FieldInput({ field, id, value, error, onChange }) {
  const props = {
    id,
    value,
    className: "field-input",
    "aria-label": field.label,
    "aria-invalid": error ? true : undefined,
    "aria-describedby": error ? `${id}-error` : undefined,
    onChange: (event) => onChange(field.name, event.target.value),
  };

  let control;
  if (field.type === "select") {
    control = (
      <select {...props}>
        {field.options.map((option) => (
          <option key={option} value={option}>
            {YES_NO[option] ?? option}
          </option>
        ))}
      </select>
    );
  } else if (field.type === "text-suggest") {
    control = <input {...props} type="text" list={SERVICE_LIST_ID} autoComplete="off" spellCheck="false" />;
  } else {
    control = <input {...props} type="number" step={field.step} min={field.min} max={field.max} />;
  }

  return (
    <span className="field-control">
      {control}
      {error && <span className="field-error" id={`${id}-error`}>{error}</span>}
    </span>
  );
}
