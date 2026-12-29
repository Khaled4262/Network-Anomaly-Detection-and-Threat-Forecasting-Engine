import { useRef, useState } from "react";
import { fromAnswers, fromPaste, KINDS, readAnswers, START, SURROUNDINGS } from "../check";
import { EXAMPLE_ATTACK } from "../fields";

const SIZES = [
  { name: "src_bytes", label: "Data sent, in bytes" },
  { name: "dst_bytes", label: "Data received, in bytes" },
  { name: "duration", label: "How long it lasted, in seconds" },
];

function Field({ name, label, error, children }) {
  const id = `check-${name}`;
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children({
        id,
        className: "field-input",
        "aria-invalid": error ? true : undefined,
        "aria-describedby": error ? `${id}-error` : undefined,
      })}
      {error && <span className="field-error" id={`${id}-error`}>{error}</span>}
    </div>
  );
}

// `result` is null until this form's own record is the one on screen.
export default function Checker({ columns, result, busy, problem, onCheck, onShowAll }) {
  const [pasting, setPasting] = useState(false);
  const [answers, setAnswers] = useState(START);
  const [errors, setErrors] = useState({});
  const [text, setText] = useState("");
  const [changed, setChanged] = useState(false);
  const form = useRef(null);
  const { endings, flag, askSizes, askLogin, sizes } = readAnswers(answers);

  function answer(name, value) {
    setAnswers({ ...answers, [name]: value });
    setErrors({ ...errors, [name]: undefined });
    setChanged(true);
  }

  function paste(value) {
    setText(value);
    setErrors({});
    setChanged(true);
  }

  function choose(nextPasting) {
    setPasting(nextPasting);
    setErrors({});
    setChanged(true);
  }

  function submit(event) {
    event.preventDefault();
    let payload;
    let found;
    if (pasting) {
      const read = fromPaste(text, columns);
      payload = read.payload;
      found = read.error ? { paste: read.error } : {};
    } else {
      ({ payload, errors: found } = fromAnswers(answers));
    }
    setErrors(found);
    if (!payload) {
      const names = Object.keys(found);
      [...form.current.elements].find((el) => names.includes(el.id.replace("check-", "")))?.focus();
      return;
    }
    setChanged(false);
    onCheck(payload);
  }

  const number = (name, label, value) => (
    <Field key={name} name={name} label={label} error={errors[name]}>
      {(props) => (
        <input {...props} type="number" inputMode="numeric" min="0" step="1" value={value} onChange={(event) => answer(name, event.target.value)} />
      )}
    </Field>
  );
  const select = (name, label, value, options) => (
    <Field name={name} label={label}>
      {(props) => (
        <select {...props} value={value} onChange={(event) => answer(name, event.target.value)}>
          {options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}
        </select>
      )}
    </Field>
  );

  return (
    <section className="check" id="check" aria-labelledby="check-title">
      <h2 id="check-title">Check your own connection</h2>
      <p className="lead">
        Describe any network connection and NADTFE will check it. It can't see your device or your network, only what you enter here.
      </p>

      <div className="check-main">
        {/* noValidate: our own messages say what to fix, next to the field. */}
        <form ref={form} onSubmit={submit} noValidate>
          <div className="choices" role="group" aria-label="How to enter the connection">
            <button type="button" className="button" aria-pressed={!pasting} onClick={() => choose(false)}>Describe it</button>
            <button type="button" className="button" aria-pressed={pasting} onClick={() => choose(true)}>Paste a full record</button>
          </div>

          {pasting ? (
            <div className="check-paste">
              <Field name="paste" label="One connection record" error={errors.paste}>
                {(props) => (
                  <textarea
                    {...props}
                    rows="7"
                    spellCheck="false"
                    autoComplete="off"
                    aria-describedby={errors.paste ? "check-paste-error check-paste-help" : "check-paste-help"}
                    value={text}
                    onChange={(event) => paste(event.target.value)}
                  />
                )}
              </Field>
              <p className="note" id="check-paste-help">
                Use a line from the NSL-KDD files, or JSON with all {columns.length} feature names. An attack name at the end is ignored.
              </p>
              <button type="button" className="button" onClick={() => paste(JSON.stringify(EXAMPLE_ATTACK, null, 1))}>Fill in an example</button>
            </div>
          ) : (
            <div className="check-fields">
              {select("service", "What kind of connection was it?", answers.service, KINDS.map((k) => [k.service, k.label]))}
              {select("flag", "How did it end?", flag, endings.map((e) => [e.flag, e.label]))}
              {askSizes && SIZES.map(({ name, label }) => number(name, label, sizes[name]))}
              {askLogin && select("logged_in", "Did someone log in?", answers.logged_in, [["1", "Yes"], ["0", "No"]])}
              {askLogin && number("num_failed_logins", "Failed login attempts", answers.num_failed_logins)}
              {select("surroundings", "What else was happening just then?", answers.surroundings, SURROUNDINGS.map((s) => [s.key, s.label]))}
            </div>
          )}

          <button type="submit" className="button button--strong check-submit">{busy ? "Checking…" : "Check this connection"}</button>
          {problem && <p className="problem">Couldn't check that connection: {problem}</p>}
        </form>

        <div className="check-result" role="status">
          {result ? (
            <>
              <p>{changed ? "Your last check, before you changed the form:" : "NADTFE says:"}</p>
              <p className={`verdict-word verdict-word--${result.alarm ? "attack" : "normal"}`}>{result.alarm ? "Attack" : "Normal"}</p>
              <p>{result.votes} of {result.total} trees say attack. The second check says it looks {result.unusual ? "unusual" : "normal"}.</p>
              <p><a href="#vote">See how the trees voted</a></p>
            </>
          ) : (
            <p className="check-waiting">The answer will appear here.</p>
          )}
        </div>
      </div>

      <p className="note check-note">
        {!pasting && `The model needs ${columns.length} details, and most describe other traffic around the connection. Those not asked here are filled in with ordinary values. `}
        Treat the answer as a demonstration, not a security verdict. The model learned from simulated 1998 traffic, and its second check
        finds many ordinary logins and file transfers unusual.{" "}
        <button type="button" className="link" onClick={onShowAll}>See or change all {columns.length} details</button>
      </p>
    </section>
  );
}
