import json
import os
from contextlib import asynccontextmanager

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from src.backend.schemas import ExplanationResponse, NetworkLogRecord, PredictionResponse
from src.ml.anomaly import AnomalyDetector
from src.ml.explain import ForestExplainer
from src.ml.feature_engineering import apply_encoding, CATEGORICAL_COLUMNS

# Paths are relative to wherever the process is launched from -- same
# convention the src/ml scripts use for "data/...". Run uvicorn from the
# repo root: python -m uvicorn src.backend.main:app
MODEL_PATH = os.path.join("models", "rf_baseline.joblib")
ENCODER_PATH = os.path.join("models", "onehot_encoder.joblib")
# Written by `python -m src.ml.build_evidence`.
ARTIFACTS_DIR = os.path.join(os.path.dirname(__file__), "artifacts")

# Populated at startup by load_artifacts(); left as None until then so
# /health can report readiness instead of crashing on import.
model = None
encoder = None
model_columns = None
explainer = None
detector = None


def load_artifacts() -> None:
    """Loads the trained model and fitted encoder once, at process startup.

    Both come from train.py's output -- the model was fit on the encoder's
    exact column layout, so they're only ever valid loaded together.
    """
    global model, encoder, model_columns, explainer, detector
    try:
        # Publish the matching artifacts only after both and the feature names load.
        loaded_model = joblib.load(MODEL_PATH)
        loaded_encoder = joblib.load(ENCODER_PATH)
        loaded_columns = list(loaded_model.feature_names_in_)
        loaded_explainer = ForestExplainer(loaded_model, loaded_encoder, CATEGORICAL_COLUMNS)
        # Written by `python -m src.ml.anomaly`; only valid for the same columns.
        loaded_detector = AnomalyDetector.load(os.path.join(ARTIFACTS_DIR, "detector.json"))
        if loaded_detector.columns != loaded_columns:
            raise RuntimeError("detector.json doesn't match the model. Run `python -m src.ml.anomaly`.")
        model, encoder, model_columns = loaded_model, loaded_encoder, loaded_columns
        explainer, detector = loaded_explainer, loaded_detector
    except FileNotFoundError as e:
        raise RuntimeError(
            f"Could not load model/encoder artifacts ({e}). "
            "Run `python -m src.ml.train` first to generate "
            "models/rf_baseline.joblib and models/onehot_encoder.joblib."
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_artifacts()
    yield


app = FastAPI(
    title="NADTFE Inference API",
    description="Scores a single network connection record as normal or attack traffic.",
    version="0.1.0",
    lifespan=lifespan,
)

# Only the deployed dashboard may call this from a browser by default. The Vite
# dev server proxies its API calls, so it needs no entry here. Anything else
# (docker compose on localhost, a second domain) is listed, comma-separated,
# in NADTFE_EXTRA_ORIGINS.
ALLOWED_ORIGINS = ["http://16.52.234.137"] + [
    origin.strip()
    for origin in os.getenv("NADTFE_EXTRA_ORIGINS", "").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    """Basic liveness/readiness check -- useful for Docker/EC2 health checks later."""
    return {
        "status": "ok" if model is not None else "not_ready",
        "model_loaded": model is not None,
    }


def encode_record(record: NetworkLogRecord) -> pd.DataFrame:
    """Turns one raw record into the single-row frame the model was fit on."""
    if model is None or encoder is None:
        raise HTTPException(status_code=503, detail="Model not loaded yet.")

    raw_df = pd.DataFrame([record.model_dump()])

    try:
        encoded_df = apply_encoding(raw_df, encoder, CATEGORICAL_COLUMNS)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to encode record: {e}")

    # Defensive alignment to the model's exact training-time column layout --
    # same guarantee the train/test assertion in train.py checks, just
    # enforced here instead of only asserted.
    return encoded_df.reindex(columns=model_columns, fill_value=0)


@app.post("/predict", response_model=PredictionResponse)
def predict(record: NetworkLogRecord):
    """Scores one network connection record as normal or attack traffic.

    It is an attack if the forest says so, or if it looks unlike normal traffic.
    """
    encoded_df = encode_record(record)

    # One forest pass: RandomForest.predict() is just argmax over
    # predict_proba(), so derive the label from the probabilities.
    probabilities = model.predict_proba(encoded_df)[0]
    prediction = int(model.classes_[probabilities.argmax()])
    probability_attack = float(probabilities[list(model.classes_).index(1)])

    unusual = second_check(encoded_df)["unusual"] if detector is not None else False
    attack = prediction == 1 or unusual

    return PredictionResponse(
        classification="attack" if attack else "normal",
        label=int(attack),
        risk_score=probability_attack,
        unusual=unusual,
    )


def second_check(encoded_df: pd.DataFrame) -> dict:
    """Asks the detector how unlike normal traffic a record is, and why."""
    errors = detector.errors(encoded_df.to_numpy(dtype=float))[0]
    score = float(errors.mean())
    shares = {}
    for name, error in zip(model_columns, errors):
        # One-hot columns are named feature_category; report the raw feature.
        feature = next((c for c in CATEGORICAL_COLUMNS if name.startswith(f"{c}_")), name)
        shares[feature] = shares.get(feature, 0.0) + float(error)
    total = sum(shares.values()) or 1.0
    ranked = sorted(shares.items(), key=lambda item: -item[1])
    return {
        "score": score,
        "threshold": detector.threshold,
        "unusual": score > detector.threshold,
        "drivers": [{"feature": f, "share": e / total} for f, e in ranked],
    }


@app.post("/explain", response_model=ExplanationResponse)
def explain(record: NetworkLogRecord):
    """Scores one record: every tree's path, each feature's share, and the second check.

    risk_score is the same number /predict returns for the same record.
    """
    encoded_df = encode_record(record)
    result = explainer.explain(encoded_df.iloc[0].to_numpy(dtype=float))
    result["second_check"] = second_check(encoded_df)
    return result


def read_artifact(name: str) -> dict:
    try:
        with open(os.path.join(ARTIFACTS_DIR, name), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail=f"{name} is missing. Run `python -m src.ml.build_evidence` to create it.",
        )


@app.get("/evaluation")
def evaluation():
    """Held-out test results at every whole-percent alarm threshold."""
    return read_artifact("evaluation.json")


@app.get("/replay")
def replay():
    """A random sample of held-out test records, their labels, and named examples."""
    return read_artifact("replay.json")
