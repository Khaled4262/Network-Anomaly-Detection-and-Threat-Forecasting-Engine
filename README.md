# NADTFE — Network Anomaly Detection and Threat Forecasting Engine

Is this network connection an attack? 100 decision trees vote, and the page explains the answer in plain language.

![A close call: 100 decision paths start together, then 60 end at attack and 40 at normal](docs/dashboard.png)

NADTFE is a random forest trained on NSL-KDD, served by a FastAPI API and explained by a React dashboard. It classifies individual connection records. It does not capture live packets or forecast.

## What it shows

- **The vote.** Pick a connection and watch it pass through the real model. Each line is one tree's actual decision path, and the answer is checked against the true label.
- **The clues.** The 41 features are grouped into 11 plain-language clues, with the strongest shown for each side.
- **The track record.** How many attacks out of 100 it catches, how many it misses, and what changes if it is made more cautious.

Two "Go deeper" sections hold the detail: exact feature contributions that add up to the model's own probability, the questions any single tree asked, a full record editor, and results for every attack type at any threshold.

| Alarm above | Attacks caught | Caught, seen in training | Caught, never seen | Normal traffic flagged |
|---|---|---|---|---|
| 50% (default) | 60.8% | 76.8% | 22.0% | 2.7% |
| 10% | 84.0% | 86.1% | 78.9% | 9.6% |

At the default threshold the model misses most attack types it was not trained on, and all 1,231 password-guessing records. Lowering it recovers many of those for more false alarms. These figures come from the test set itself, so a threshold chosen from them is optimistic.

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

Open the URL printed by Vite. The dev server proxies `/api` to the API, so no CORS setup is needed.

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

| Endpoint | Returns |
|---|---|
| `POST /predict` | Classification, label and `risk_score` for one record |
| `POST /explain` | The same `risk_score`, each feature's contribution, and every tree's path |
| `GET /evaluation` | Test-set results at every whole-percent threshold |
| `GET /replay` | 600 randomly sampled test records with true labels, and the four named examples |
| `GET /health` | Readiness |

`risk_score` is the model's attack-class probability. Contributions come from the change in attack share at each split along a record's path (`src/ml/explain.py`). They describe how the model reached its number, not what caused the traffic.

## Configuration

`VITE_API_BASE_URL` sets the browser's API address. Unset, development uses the Vite proxy and builds use `http://127.0.0.1:8000`. See `src/frontend/.env.example`. Vite embeds it at build time.

`NADTFE_EXTRA_ORIGINS` is a comma-separated list of extra browser origins the API accepts. By default only the deployed dashboard is allowed.

## Usage

Open the dashboard and pick one of the examples, or a random test record. To score your own, open "Go deeper" and edit any value. The API can also be tried at `/docs`.

After retraining with `python -m src.ml.train`, rebuild the dashboard's evidence with `python -m src.ml.build_evidence`. Both need the NSL-KDD files in `data/`.

Check readiness in PowerShell:
```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

The response reports `status` and `model_loaded`. A successful health check does not validate model quality.

## Verification

From the repository root:

```powershell
python -m unittest test_api test_ml test_explain
node --test src/frontend/src/api.test.js src/frontend/src/record.test.js src/frontend/src/plain.test.js
npm --prefix src/frontend run lint
npm --prefix src/frontend run build
```

`test_explain.py` checks that explanations match the model's own predictions, and fails if the evidence files were built from a different model.

## Limitations and data

Predictions depend on the bundled model and its training schema. Validate results against your own data before relying on them.

The browser sends submitted records to the configured API. Review your deployment's access, logging and retention practices before using sensitive traffic data.

NSL-KDD is simulated traffic derived from a 1998 capture. Results on it are a benchmark, not evidence of performance on a modern network.

The full dataset is not tracked. `src/backend/artifacts/replay.json` contains 600 of its test records. Source: M. Tavallaee, E. Bagheri, W. Lu and A. Ghorbani, "A Detailed Analysis of the KDD CUP 99 Data Set", IEEE CISDA 2009.

TODO: Confirm the NSL-KDD redistribution terms and link the download page.

## License

The previous README declared MIT. TODO: Add the full license text and confirm the intended terms.
