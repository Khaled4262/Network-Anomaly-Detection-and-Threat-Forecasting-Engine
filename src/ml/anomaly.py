"""Second detector: flags connections that don't look like any normal traffic.

The forest only knows the attacks it was trained on. This detector never sees an
attack. It learns the shape of normal traffic with PCA, and a record that PCA
cannot rebuild well is unusual.

    python -m src.ml.anomaly

The only setting that matters is how unusual is too unusual. It is chosen from
the training data alone: whole attack types are held out, so the choice is made
against attacks that neither detector has seen. The rule is the best balance of
catches and false alarms that stays within MAX_FALSE_ALARMS. The test set is
never read here.
"""
import json
import os

import numpy as np
from sklearn.decomposition import PCA
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler

from src.ml.data_loader import load_dataset, prepare_targets
from src.ml.feature_engineering import apply_encoding, fit_encoder

DETECTOR_PATH = os.path.join("src", "backend", "artifacts", "detector.json")
QUANTILES = [0.90, 0.92, 0.94, 0.95, 0.96, 0.97, 0.98, 0.99, 0.995, 0.999]
# Most normal traffic the two checks together may flag by mistake.
MAX_FALSE_ALARMS = 0.05
SEED = 42
FOLDS = 4


def _squash(x):
    """Byte counts span nine orders of magnitude; a log keeps them comparable."""
    return np.sign(x) * np.log1p(np.abs(x))


class AnomalyDetector:
    """Plain arrays in, plain numpy out, so it loads from JSON and not a pickle."""

    def __init__(self, columns, mean, scale, center, components, threshold, quantile):
        self.columns = list(columns)
        self.mean = np.asarray(mean, dtype=float)
        self.scale = np.asarray(scale, dtype=float)
        self.center = np.asarray(center, dtype=float)
        self.components = np.asarray(components, dtype=float)
        self.threshold = float(threshold)
        self.quantile = float(quantile)

    def calibrate(self, quantile, scores):
        """Sets the line so that (1 - quantile) of these normal scores cross it."""
        self.quantile = float(quantile)
        self.threshold = float(np.quantile(scores, quantile))

    @classmethod
    def fit(cls, normal, columns):
        """Fits on most of the normal records.

        Returns the detector and its scores on the rest, to calibrate it with.
        """
        order = np.random.default_rng(SEED).permutation(len(normal))
        cut = int(len(normal) * 0.75)
        fit, calibration = _squash(normal[order[:cut]]), normal[order[cut:]]
        scaler = StandardScaler().fit(fit)
        pca = PCA(n_components=0.95, svd_solver="full").fit(scaler.transform(fit))
        detector = cls(columns, scaler.mean_, scaler.scale_, pca.mean_, pca.components_, 0.0, 0.0)
        return detector, detector.score(calibration)

    def errors(self, x):
        """Squared rebuild error of every column, one row per record."""
        centered = (_squash(np.asarray(x, dtype=float)) - self.mean) / self.scale - self.center
        rebuilt = (centered @ self.components.T) @ self.components
        return (centered - rebuilt) ** 2

    def score(self, x):
        return self.errors(x).mean(axis=1)

    def save(self, path, **notes):
        content = {name: getattr(self, name) for name in ("columns", "threshold", "quantile")}
        for name in ("mean", "scale", "center", "components"):
            content[name] = getattr(self, name).tolist()
        content.update(notes)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            json.dump(content, f, separators=(",", ":"))

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            return cls.loads(f.read())

    @classmethod
    def loads(cls, content):
        data = json.loads(content)
        keys = ("columns", "mean", "scale", "center", "components", "threshold", "quantile")
        return cls(*(data[key] for key in keys))


def choose_quantile(x, labels, types, columns):
    """Scores each setting on attack types and normal records held out of fitting.

    A setting's score is the average of two shares: normal records left alone,
    and attacks caught, where every attack type counts the same however common.
    """
    names = [name for name in types.value_counts().index if name != "normal"]
    types = types.to_numpy()
    fold = np.random.default_rng(SEED).integers(0, FOLDS, len(labels))
    for i, name in enumerate(names):
        fold[types == name] = i % FOLDS

    flags = {q: np.zeros(len(labels), bool) for q in QUANTILES}
    for f in range(FOLDS):
        train, held = fold != f, fold == f
        forest = RandomForestClassifier(n_estimators=100, random_state=SEED, n_jobs=-1)
        forest.fit(x[train], labels[train])
        by_forest = forest.predict_proba(x[held])[:, 1] > 0.5
        detector, calibration = AnomalyDetector.fit(x[train & (labels == 0)], columns)
        limits = np.quantile(calibration, QUANTILES)
        unusualness = detector.score(x[held])
        for q, limit in zip(QUANTILES, limits):
            flags[q][held] = by_forest | (unusualness > limit)

    table = []
    for q in QUANTILES:
        caught = float(np.mean([flags[q][types == name].mean() for name in names]))
        false_alarms = float(flags[q][labels == 0].mean())
        table.append({"quantile": q, "caught_per_type": caught, "false_alarms": false_alarms,
                      "score": (caught + 1 - false_alarms) / 2})
    allowed = [row for row in table if row["false_alarms"] <= MAX_FALSE_ALARMS]
    return max(allowed, key=lambda row: row["score"])["quantile"], table


def main() -> None:
    train = load_dataset(os.path.join("data", "KDDTrain+.txt"))
    frame = prepare_targets(train)
    encoder = fit_encoder(frame)
    encoded = apply_encoding(frame.drop(columns="label"), encoder)
    x, labels = encoded.to_numpy(float), frame["label"].to_numpy()

    quantile, table = choose_quantile(x, labels, train["target"], list(encoded.columns))
    for row in table:
        mark = "  <- chosen" if row["quantile"] == quantile else ""
        print(f"quantile {row['quantile']:<6} caught {row['caught_per_type']:.3f}  "
              f"false alarms {row['false_alarms']:.3f}  score {row['score']:.4f}{mark}")

    detector, calibration = AnomalyDetector.fit(x[labels == 0], list(encoded.columns))
    detector.calibrate(quantile, calibration)
    detector.save(DETECTOR_PATH, selection=table)
    print(f"Wrote {DETECTOR_PATH} ({os.path.getsize(DETECTOR_PATH) / 1024:.0f} KB, "
          f"{len(detector.components)} components)")


if __name__ == "__main__":
    main()
