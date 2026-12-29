import { useState } from "react";
import { ALL_FIELDS, EXAMPLE_ATTACK, EXAMPLE_NORMAL, FIELD_GROUPS } from "../fields";
import FieldInput, { SERVICE_LIST_ID, SERVICE_OPTIONS } from "./FieldInput";

export default function RecordEditor({ values, errors, problem, onChange, onLoad }) {
  const [query, setQuery] = useState("");
  const needle = query.trim().toLowerCase();
  const groups = FIELD_GROUPS.map((group) => ({
    ...group,
    fields: group.fields.filter((field) => `${field.label} ${field.name}`.toLowerCase().includes(needle)),
  })).filter((group) => group.fields.length);

  return (
    <div className="editor">
      <datalist id={SERVICE_LIST_ID}>
        {SERVICE_OPTIONS.map((service) => <option key={service} value={service} />)}
      </datalist>
      <div className="editor-start">
        <span>Start from a made-up example:</span>
        <button type="button" className="button" onClick={() => onLoad(EXAMPLE_NORMAL, "Ordinary web request")}>
          Ordinary web request
        </button>
        <button type="button" className="button" onClick={() => onLoad(EXAMPLE_ATTACK, "SYN flood")}>
          SYN flood
        </button>
      </div>
      <details className="all-fields" id="all-fields">
        <summary>Edit all {ALL_FIELDS.length} features</summary>
        <label className="search">
          <span>Find a feature</span>
          <input type="search" className="field-input" value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
        {groups.length === 0 && <p className="note">No feature matches "{query}".</p>}
        {groups.map((group) => (
          <fieldset key={group.title}>
            <legend>{group.title}</legend>
            <p className="note">{group.help}</p>
            <div className="field-grid">
              {group.fields.map((field) => (
                <div key={field.name} className="field">
                  <label htmlFor={`all-${field.name}`}>{field.label}</label>
                  <FieldInput
                    field={field}
                    id={`all-${field.name}`}
                    value={values[field.name]}
                    error={errors[field.name]}
                    onChange={onChange}
                  />
                </div>
              ))}
            </div>
          </fieldset>
        ))}
      </details>
      {/* The page's own message is far above, so repeat it where the typing happens. */}
      {problem && <p className="problem editor-problem">Couldn't check that connection: {problem}</p>}
    </div>
  );
}
