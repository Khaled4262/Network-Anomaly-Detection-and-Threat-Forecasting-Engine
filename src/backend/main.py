import io
import json
import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

import joblib
import pandas as pd
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.backend import limits
from src.backend.errors import ApiError, api_error_handler, log_failure, validation_error_handler
from src.backend.model_files import ARTIFACTS_DIR, read_verified
from src.backend.schemas import ExplanationResponse, NetworkLogRecord, PredictionResponse
from src.ml.anomaly import AnomalyDetector
from src.ml.explain import ForestExplainer
from src.ml.feature_engineering import apply_encoding, CATEGORICAL_COLUMNS

# Populated at startup by load_artifacts(); left as None until then so
# /health can report readiness instead of crashing on import.
model = None
encoder = None
model_columns = None
explainer = None
detector = None


def load_artifacts() -> None:
    """Verifies, then loads, the trained model, encoder and detector at startup.

    The model was fit on the encoder's exact column layout and the detector on
    the same columns, so the three are only ever valid together.
    """
    global model, encoder, model_columns, explainer, detector
    # Loading a Joblib file can run code, so nothing is loaded until all three
    # files match the approved manifest.
    files = read_verified()
    loaded_model = joblib.load(io.BytesIO(files["model"]))
    loaded_encoder = joblib.load(io.BytesIO(files["encoder"]))
    loaded_detector = AnomalyDetector.loads(files["detector"])
    loaded_columns = list(loaded_model.feature_names_in_)
    if loaded_detector.columns != loaded_columns:
        raise RuntimeError("detector.json doesn't match the model. Run `python -m src.ml.anomaly`.")
    # One record at a time gains nothing from a thread per CPU, and it would let
    # each request use every core.
    loaded_model.n_jobs = 1
    loaded_explainer = ForestExplainer(loaded_model, loaded_encoder, CATEGORICAL_COLUMNS)
    # Publish the set only once every part of it is ready.
    model, encoder, model_columns = loaded_model, loaded_encoder, loaded_columns
    explainer, detector = loaded_explainer, loaded_detector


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

app.add_exception_handler(ApiError, api_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, error: Exception) -> JSONResponse:
    return await api_error_handler(request, ApiError("internal_error"))


def allowed_origins(value: str) -> list[str]:
    """Parses a comma-separated list of origins, refusing plain HTTP off this machine."""
    origins = [origin.strip() for origin in value.split(",") if origin.strip()]
    for origin in origins:
        parts = urlsplit(origin)
        local = parts.hostname in ("localhost", "127.0.0.1", "::1")
        bare = origin == f"{parts.scheme}://{parts.netloc}" and parts.hostname and "@" not in parts.netloc
        if not bare or not (parts.scheme == "https" or (parts.scheme == "http" and local)):
            raise ValueError(f"NADTFE_EXTRA_ORIGINS: {origin!r} must be an https:// origin (http:// only for localhost)")
    return origins


# The dashboard reaches the API through its own origin (nginx in the image, Vite
# in development), so no other site may call it from a browser unless it is
# listed, comma-separated, in NADTFE_EXTRA_ORIGINS.
app.add_middleware(limits.BodyLimit, max_bytes=limits.MAX_BODY_BYTES)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(os.getenv("NADTFE_EXTRA_ORIGINS", "")),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

gate = limits.ScoringGate(limits.MAX_ACTIVE, limits.MAX_WAITING, limits.MAX_WAIT_SECONDS)


async def run_scoring(score, record: NetworkLogRecord, request: Request):
    """Runs one scoring function within the capacity limits."""
    async def still_wanted():
        # The dashboard drops a request whenever a newer edit replaces it.
        return not await request.is_disconnected()

    return await gate.run(lambda: safely(score, record), still_wanted)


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
        raise ApiError("model_not_ready")

    raw_df = pd.DataFrame([record.model_dump()])

    try:
        encoded_df = apply_encoding(raw_df, encoder, CATEGORICAL_COLUMNS)
    except Exception as e:
        log_failure("Encoding failed", e)
        raise ApiError("scoring_failed") from None

    # Defensive alignment to the model's exact training-time column layout --
    # same guarantee the train/test assertion in train.py checks, just
    # enforced here instead of only asserted.
    return encoded_df.reindex(columns=model_columns, fill_value=0)


def predict(record: NetworkLogRecord) -> PredictionResponse:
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


def explain(record: NetworkLogRecord) -> dict:
    encoded_df = encode_record(record)
    result = explainer.explain(encoded_df.iloc[0].to_numpy(dtype=float))
    result["second_check"] = second_check(encoded_df)
    return result


def safely(score, record: NetworkLogRecord):
    """Calls a scoring function, keeping any failure's text out of responses and logs."""
    try:
        return score(record)
    except ApiError:
        raise
    except Exception as e:
        log_failure("Scoring failed", e)
        raise ApiError("scoring_failed") from None


@app.post("/predict", response_model=PredictionResponse)
async def predict_route(record: NetworkLogRecord, request: Request):
    """Scores one network connection record as normal or attack traffic.

    It is an attack if the forest says so, or if it looks unlike normal traffic.
    """
    return await run_scoring(predict, record, request)


@app.post("/explain", response_model=ExplanationResponse)
async def explain_route(record: NetworkLogRecord, request: Request):
    """Scores one record: every tree's path, each feature's share, and the second check.

    risk_score is the same number /predict returns for the same record.
    """
    return await run_scoring(explain, record, request)


def read_artifact(name: str) -> dict:
    try:
        with open(os.path.join(ARTIFACTS_DIR, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        log_failure(f"Reading {name} failed (python -m src.ml.build_evidence creates it)", e)
        raise ApiError("results_unavailable") from None


@app.get("/evaluation")
def evaluation():
    """Held-out test results at every whole-percent alarm threshold."""
    return read_artifact("evaluation.json")


@app.get("/replay")
def replay():
    """A random sample of held-out test records, their labels, and named examples."""
    return read_artifact("replay.json")
