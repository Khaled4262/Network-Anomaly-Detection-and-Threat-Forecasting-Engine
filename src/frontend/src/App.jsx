import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE_URL, explainRecord, fetchEvaluation, fetchReplay } from "./api";
import { ATTACK_STORIES } from "./attacks";
import Checker from "./components/Checker";
import Clues from "./components/Clues";
import Evidence from "./components/Evidence";
import ForestChart from "./components/ForestChart";
import Hundred from "./components/Hundred";
import RecordEditor from "./components/RecordEditor";
import SecondCheck from "./components/SecondCheck";
import Reasons from "./components/Reasons";
import TreePath from "./components/TreePath";
import { describe } from "./plain";
import { toFormValues, toPayload } from "./record";
import { isAlarm, outcome, percent, scoreAt, treesOnly } from "./verdict";

const EXAMPLES = [
  { key: "close", label: "A close call" },
  { key: "clear", label: "A clear attack" },
  { key: "ordinary", label: "An ordinary visit" },
  { key: "second", label: "Only the second check catches it" },
  { key: "wrong", label: "One it gets wrong" },
];
// The API's own rule: an attack is anything over half.
const MAJORITY = 50;
const BARS = [
  { threshold: MAJORITY, label: "51 trees" },
  { threshold: 10, label: "11 trees" },
  { threshold: 3, label: "4 trees" },
];
const REASON_ROWS = 7;

const topFeatures = (analysis) => analysis.contributions.slice(0, REASON_ROWS).map((c) => c.feature);

function Truth({ risk, unusual, target, isNewKind }) {
  if (target === null) return <p>You entered this one, so there is no right answer to compare with.</p>;
  const result = outcome(risk, target, MAJORITY, unusual);
  const right = result === "caught" || result === "passed";
  return (
    <p>
      <strong>{right ? "It got this right." : "It got this wrong."}</strong>{" "}
      {target === "normal"
        ? "This was a normal connection."
        : `It was ${ATTACK_STORIES[target] ?? "an attack"}.`}
      {isNewKind && " The system had never seen this kind of attack before."}
    </p>
  );
}

export default function App() {
  const [evaluation, setEvaluation] = useState(null);
  const [sample, setSample] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [attempt, setAttempt] = useState(0);
  const [threshold, setThreshold] = useState(MAJORITY);

  // The connection on screen: { analysis, record, target, choice, drawKey }.
  const [view, setView] = useState(null);
  const [values, setValues] = useState(null);
  const [errors, setErrors] = useState({});
  const [scoreError, setScoreError] = useState(null);
  const [features, setFeatures] = useState([]);
  const [tree, setTree] = useState(0);
  const [busy, setBusy] = useState(false);
  // Where the latest request came from, so its error shows beside it.
  const [asked, setAsked] = useState(null);
  const pending = useRef(null);

  // Scores a record, replacing any earlier request still in flight.
  const score = useCallback((record, onDone, delay = 0) => {
    pending.current?.abort();
    const abort = new AbortController();
    pending.current = abort;
    setBusy(true);
    setTimeout(async () => {
      if (abort.signal.aborted) return;
      try {
        const analysis = await explainRecord(record, abort.signal);
        if (abort.signal.aborted) return;
        setScoreError(null);
        onDone(analysis);
      } catch (err) {
        if (!abort.signal.aborted) setScoreError(err.message);
      } finally {
        if (!abort.signal.aborted) setBusy(false);
      }
    }, delay);
  }, []);

  const open = useCallback(
    (record, target, choice) => {
      setAsked(choice);
      score(record, (analysis) => {
        setView({ analysis, record, target, choice, drawKey: `${choice}-${Date.now()}` });
        setValues(toFormValues(record));
        setFeatures(topFeatures(analysis));
        setErrors({});
      });
    },
    [score],
  );

  const openSample = useCallback(
    (data, index, choice) => {
      const record = Object.fromEntries(data.columns.map((name, i) => [name, data.rows[index][i]]));
      open(record, data.targets[index], choice);
    },
    [open],
  );

  useEffect(() => {
    let stale = false;
    Promise.all([fetchEvaluation(), fetchReplay()])
      .then(([evaluationData, sampleData]) => {
        if (stale) return;
        setEvaluation(evaluationData);
        setSample(sampleData);
        setLoadError(null);
        openSample(sampleData, sampleData.examples.close, "close");
      })
      .catch((err) => !stale && setLoadError(err.message));
    return () => {
      stale = true;
    };
  }, [attempt, openSample]);

  function retry() {
    setLoadError(null);
    setScoreError(null);
    setAttempt(attempt + 1);
  }

  function handleEdit(name, value) {
    const nextValues = { ...values, [name]: value };
    const { payload, errors: nextErrors } = toPayload(nextValues);
    setValues(nextValues);
    setErrors(nextErrors);
    setAsked("own");
    if (!payload) {
      pending.current?.abort();
      setBusy(false);
      setScoreError(null);
      return;
    }
    score(
      payload,
      (analysis) => setView((previous) => ({ ...previous, analysis, record: payload, target: null, choice: "own" })),
      180,
    );
  }

  // The full editor sits inside two closed panels further down the page.
  function showAllFields() {
    const panel = document.getElementById("all-fields");
    for (let el = panel; el; el = el.parentElement) if (el.tagName === "DETAILS") el.open = true;
    panel.scrollIntoView();
    panel.querySelector("summary").focus({ preventScroll: true });
  }

  // Until a first connection is on screen, a failed score leaves nothing to show.
  const failure = loadError ?? (view ? null : scoreError);
  if (failure) {
    return (
      <main className="offline">
        <p className="wordmark">NADTFE</p>
        <h1>The model isn't answering.</h1>
        <p role="alert">The page couldn't load from <code>{API_BASE_URL}</code>: {failure}</p>
        {import.meta.env.DEV && (
          <p>Start the API from the repository root with <code>python -m uvicorn src.backend.main:app</code>, then try again.</p>
        )}
        <button type="button" className="button button--strong" onClick={retry}>Try again</button>
      </main>
    );
  }

  if (!view || !evaluation) return <main className="offline" aria-busy="true"><p className="wordmark">NADTFE</p></main>;

  const { analysis, record, target, choice, drawKey } = view;
  const total = analysis.trees.length;
  const votes = analysis.trees.filter((t) => t.path.at(-1) > 0.5).length;
  const { unusual } = analysis.second_check;
  const alarm = unusual || isAlarm(analysis.risk_score, MAJORITY);
  const isNewKind = evaluation.attacks.some((row) => row.name === target && !row.seen);
  const summary = describe(record);
  const totals = scoreAt(evaluation, threshold);
  const before = scoreAt(treesOnly(evaluation), threshold);
  const inHundred = (share) => Math.round(share * 100);

  return (
    <>
      <header className="masthead">
        <p className="wordmark">NADTFE</p>
        <p className="masthead-name">Network Anomaly Detection and Threat Forecasting Engine</p>
      </header>

      <main>
        <section className="stage">
          <h1>Is this connection an attack?</h1>
          <p className="lead">
            Computers connect to each other all day, and a few of those connections are attacks.
            NADTFE checks each one twice. 100 decision trees vote on whether it looks like an attack they know, and a
            second check asks whether it looks like normal traffic at all. Either one can raise the alarm.
          </p>

          <div className="examples" role="group" aria-label="Pick a connection">
            {EXAMPLES.map((example) => (
              <button
                key={example.key}
                type="button"
                className="button"
                aria-pressed={choice === example.key}
                onClick={() => openSample(sample, sample.examples[example.key], example.key)}
              >
                {example.label}
              </button>
            ))}
            <button
              type="button"
              className="button"
              aria-pressed={choice === "random"}
              onClick={() => openSample(sample, Math.floor(Math.random() * sample.rows.length), "random")}
            >
              Random
            </button>
            <a className="button button--strong" href="#check">Check your own</a>
          </div>
          {scoreError && <p className="problem" role="alert">Couldn't check that connection: {scoreError}</p>}

          <div className="stage-main" id="vote">
            <div>
              <p className="connection"><strong>{summary.kind}</strong> {summary.detail}</p>
              <ForestChart analysis={analysis} votes={votes} drawKey={drawKey} />
              <p className="caption">
                Each line is one tree asking yes-or-no questions. An answer that looks like an attack moves it up. One that looks normal moves it down.
              </p>
              <SecondCheck check={analysis.second_check} record={record} />
            </div>
            {/* The checker and the editor announce their own results. */}
            <div className="verdict" role={choice === "mine" || choice === "own" ? undefined : "status"}>
              <p>
                {votes} of {total} trees say attack.
                <br />
                Second check: {unusual ? "this looks unusual." : "this looks normal."}
              </p>
              <p className={`verdict-word verdict-word--${alarm ? "attack" : "normal"}`}>{alarm ? "Attack" : "Normal"}</p>
              <Truth risk={analysis.risk_score} unusual={unusual} target={target} isNewKind={isNewKind} />
            </div>
          </div>
        </section>

        <Checker
          columns={sample.columns}
          result={choice === "mine" ? { alarm, votes, total, unusual } : null}
          busy={busy && asked === "mine"}
          problem={asked === "mine" ? scoreError : null}
          onCheck={(payload) => open(payload, null, "mine")}
          onShowAll={showAllFields}
        />

        <section className="why">
          <h2>What did the trees notice?</h2>
          <p className="lead">The clues that moved the trees most. A longer bar means a stronger clue.</p>
          <Clues analysis={analysis} record={record} />

          <details className="more">
            <summary>Go deeper: exact numbers, single trees, and editing this connection</summary>
            <div className="why-main">
              <div>
                <Reasons analysis={analysis} features={features} values={values} errors={errors} onChange={handleEdit} />
                <p className="why-result" role="status">
                  {Object.keys(errors).length > 0
                    ? "Fix the marked value to check this connection."
                    : scoreError
                    ? "Not checked yet. The result shown is from before your last change."
                    : `${alarm ? "Attack" : "Normal"}. Tree risk ${percent(analysis.risk_score)}, second check ${unusual ? "unusual" : "normal"}. Change any value and both run again.`}
                </p>
              </div>
              <TreePath analysis={analysis} tree={tree} onSelect={setTree} />
            </div>
            <RecordEditor values={values} errors={errors} problem={scoreError} onChange={handleEdit} onLoad={(example) => open(example, null, "own")} />
          </details>
        </section>

        <section className="trust">
          <h2>Can you trust it?</h2>
          <p className="lead">
            Overall it gets {inHundred(totals.accuracy)} of 100 test connections right. The trees alone would get{" "}
            {inHundred(before.accuracy)}, and catch {inHundred(before.unseen.recall)} of 100 new kinds of attack instead of{" "}
            {inHundred(totals.unseen.recall)}. The price is more false alarms.
          </p>

          <div className="bar-choice" role="group" aria-labelledby="bar-label">
            <p id="bar-label">Raise the alarm when at least</p>
            <div className="choices">
              {BARS.map((bar) => (
                <button
                  key={bar.threshold}
                  type="button"
                  className="button"
                  aria-pressed={threshold === bar.threshold}
                  onClick={() => setThreshold(bar.threshold)}
                >
                  {bar.label}
                </button>
              ))}
            </div>
            <p>say attack. The second check always runs.</p>
          </div>

          <div className="hundreds">
            <Hundred title="Attacks it has seen before" share={totals.seen.recall} result="caught" tone="attack" />
            <Hundred title="New kinds of attack" share={totals.unseen.recall} result="caught" tone="attack" />
            <Hundred title="Normal connections" share={totals.falseAlarmRate} result="flagged by mistake" tone="alarm" />
          </div>
          <p className="note">
            Measured on {evaluation.test_records.toLocaleString("en-US")} connections it was not trained on. They come from NSL-KDD, a public research dataset of simulated traffic, so a real modern network would give different results.
          </p>

          <details className="more">
            <summary>Go deeper: every attack type and the full test results</summary>
            <Evidence evaluation={evaluation} threshold={threshold} onThreshold={setThreshold} />
          </details>
        </section>
      </main>

      <footer className="colophon">
        <p>
          Random forest: {evaluation.model.trees} trees, {evaluation.model.nodes.toLocaleString("en-US")} nodes, trained on{" "}
          {evaluation.model.train_records.toLocaleString("en-US")} NSL-KDD records.
        </p>
        <p>Data: Tavallaee, Bagheri, Lu and Ghorbani, "A Detailed Analysis of the KDD CUP 99 Data Set", IEEE CISDA 2009.</p>
      </footer>
    </>
  );
}
