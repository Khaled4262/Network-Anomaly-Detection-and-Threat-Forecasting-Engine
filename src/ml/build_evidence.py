"""Scores the held-out NSL-KDD test set and writes what the dashboard shows.

    python -m src.ml.build_evidence

Writes to src/backend/artifacts/ (small, and tracked, because data/ is not):
  evaluation.json  how many test records score above every whole-percent
                   threshold, for normal traffic and for each attack type
  replay.json      a uniform random sample of test records, plus which of them
                   the dashboard uses as its four named examples

Rerun it whenever the model is retrained.
"""
import hashlib
import json
import os

import joblib
import numpy as np

from src.ml.anomaly import DETECTOR_PATH, AnomalyDetector
from src.ml.data_loader import load_dataset
from src.ml.feature_engineering import CATEGORICAL_COLUMNS, apply_encoding

MODEL_PATH = os.path.join("models", "rf_baseline.joblib")
ENCODER_PATH = os.path.join("models", "onehot_encoder.joblib")
OUTPUT_DIR = os.path.join("src", "backend", "artifacts")
REPLAY_SIZE = 600
SEED = 42


def file_sha256(path: str) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def count_above(scores: np.ndarray) -> list:
    """Item k is how many scores are strictly above k%, for k = 0..100."""
    scores = np.round(scores, 9)
    return [int((scores > k / 100).sum()) for k in range(101)]


def pick_examples(targets, services, scores, unusual) -> dict:
    """Finds one record in the sample for each story the dashboard tells.

    Chosen by rule from the scores, so a retrained model gets examples that are
    still true of it instead of labels that quietly went stale.
    """
    records = list(zip(targets, services, scores, unusual))

    def first(*rules):
        for rule in rules:
            for i, record in enumerate(records):
                if rule(*record):
                    return i
        raise ValueError("No record in the sample fits an example")

    return {
        "close": first(lambda t, s, score, odd: t != "normal" and 0.55 < score < 0.65),
        "clear": first(lambda t, s, score, odd: t != "normal" and score > 0.99),
        "ordinary": first(lambda t, s, score, odd: t == "normal" and s == "http" and score < 0.01 and not odd),
        "second": first(
            lambda t, s, score, odd: t == "guess_passwd" and score < 0.5 and odd,
            lambda t, s, score, odd: t != "normal" and score < 0.5 and odd,
        ),
        "wrong": first(
            lambda t, s, score, odd: t != "normal" and score < 0.5 and not odd,
            lambda t, s, score, odd: t == "normal" and odd,
        ),
    }


def main() -> None:
    model = joblib.load(MODEL_PATH)
    encoder = joblib.load(ENCODER_PATH)
    train = load_dataset(os.path.join("data", "KDDTrain+.txt"))
    test = load_dataset(os.path.join("data", "KDDTest+.txt"))

    records = test.drop(columns=["target", "difficulty_level"])
    encoded = apply_encoding(records, encoder).reindex(columns=model.feature_names_in_, fill_value=0)
    scores = model.predict_proba(encoded)[:, list(model.classes_).index(1)]

    detector = AnomalyDetector.load(DETECTOR_PATH)
    assert detector.columns == list(model.feature_names_in_)
    unusual = detector.score(encoded.to_numpy(float)) > detector.threshold

    def counts(mask):
        """Forest scores above each threshold, plus what only the detector adds."""
        above = count_above(scores[mask])
        both = count_above(scores[mask & unusual])
        odd = int((mask & unusual).sum())
        return {"total": int(mask.sum()), "above": above, "extra": [odd - n for n in both]}

    normal = (test["target"] == "normal").to_numpy()
    seen = set(train["target"])
    types = []
    for name, count in test.loc[~normal, "target"].value_counts().items():
        types.append({"name": name, "seen": name in seen, **counts((test["target"] == name).to_numpy())})

    evaluation = {
        "model": {
            "sha256": file_sha256(MODEL_PATH),
            "trees": len(model.estimators_),
            "nodes": sum(t.tree_.node_count for t in model.estimators_),
            "train_records": len(train),
        },
        "test_records": len(test),
        "detector": {"sha256": file_sha256(DETECTOR_PATH), "quantile": detector.quantile},
        "normal": counts(normal),
        "attacks": types,
    }

    # The 50% row has to agree with what the API says, or the dashboard and the
    # API would be describing two different classifiers.
    rows = [evaluation["normal"], *types]
    flagged = sum(row["above"][50] + row["extra"][50] for row in rows)
    assert flagged == int(((model.predict(encoded) == 1) | unusual).sum())

    sample = test.sample(REPLAY_SIZE, random_state=SEED)
    replay = {
        "columns": list(records.columns),
        "rows": sample[records.columns].astype(object).values.tolist(),
        "targets": sample["target"].tolist(),
        "examples": pick_examples(
            sample["target"], sample["service"], scores[sample.index], unusual[sample.index]
        ),
    }

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    for name, content in (("evaluation.json", evaluation), ("replay.json", replay)):
        path = os.path.join(OUTPUT_DIR, name)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(content, f, separators=(",", ":"))
        print(f"Wrote {path} ({os.path.getsize(path) / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
