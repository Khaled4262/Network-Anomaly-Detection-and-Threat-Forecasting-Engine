# NADTFE — Network Anomaly Detection and Threat Forecasting Engine

A per-connection network anomaly classifier with a FastAPI inference API and React dashboard.

NADTFE uses a Random Forest trained on NSL-KDD features to classify a supplied record as normal or attack. It demonstrates per-record classification, not live packet capture or validated forecasting.

API version: `0.1.0` · License: MIT (see note below).

## Quick start

Use Python 3.11 and Node.js `^20.19.0 || >=22.12.0`. Run commands from the repository root. The tracked model artifacts support inference without retraining.

Create and activate a virtual environment, then start the API:

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn src.backend.main:app
```

The API listens at `http://127.0.0.1:8000`; interactive request schemas are at `/docs`. Keep this terminal running.

In a second terminal, install and start the frontend:

```bash
npm --prefix src/frontend ci
npm --prefix src/frontend run dev
```

Open the URL printed by Vite. For local browser requests, add the exact Vite origin to the CORS allowlist in `src/backend/main.py`; it currently contains only the deployed origin.

TODO: Verify a clean install and full local browser flow after configuring CORS. API startup and `/health` were smoke-tested with existing dependencies and artifacts.

## Architecture

```mermaid
flowchart LR
D[NSL-KDD files] --> T[Training]
T --> M[Model and encoder]
M --> A[FastAPI]
U[React dashboard] --> A
A --> U
```

Training produces artifacts loaded by the API; the dashboard sends records and displays results.

```mermaid
sequenceDiagram
Browser->>API: POST /predict
API->>Model: Encode and score
Model-->>API: Probabilities
API-->>Browser: Classification and risk score
```

A prediction request scores one NSL-KDD-style record. `risk_score` is the model's attack-class probability, not a validated forecast.

## Configuration

`VITE_API_BASE_URL` sets the browser's API address; it defaults to `http://127.0.0.1:8000`. See `src/frontend/.env.example`. Vite embeds it at build time.

## Usage

Submit a sample or a complete record in the dashboard, or use `POST /predict` in `/docs`. The response includes `classification`, `label`, and `risk_score`.

Check readiness in PowerShell:
```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

The response reports `status` and `model_loaded`. A successful health check does not validate model quality.

## Verification

From the repository root:

```powershell
python -m unittest test_api test_ml
node --test src/frontend/src/api.test.js
npm --prefix src/frontend run lint
npm --prefix src/frontend run build
```

These unit tests cover selected behavior, not an end-to-end or model-quality evaluation.

## Limitations and data

Predictions depend on the bundled model and its training schema. Validate results against your own data before relying on them.

The browser sends submitted records to the configured API. Review your deployment's access, logging and retention practices before using sensitive traffic data.

TODO: Document the dataset source, licensing and reproducible training procedure; training data is not tracked in this repository.

## Screenshots

TODO: Add a dashboard screenshot with a sample input and result. Capture without real traffic or sensitive data.

## License

The previous README declared MIT. TODO: Add the full license text and confirm the intended terms.
