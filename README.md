# NADTFE: Network Anomaly Detection and Threat Forecasting Engine

Classifies network connection records as normal or attack, and shows how the model decided.

[![Build](https://github.com/Khaled4262/Network-Anomaly-Detection-and-Threat-Forecasting-Engine/actions/workflows/deploy.yml/badge.svg)](https://github.com/Khaled4262/Network-Anomaly-Detection-and-Threat-Forecasting-Engine/actions/workflows/deploy.yml)
[![License](https://img.shields.io/github/license/Khaled4262/Network-Anomaly-Detection-and-Threat-Forecasting-Engine)](#license)
![API version 0.1.0](https://img.shields.io/badge/API-0.1.0-blue)

![Dashboard showing 100 decision paths that end with 60 trees voting attack and 40 voting normal](docs/dashboard.png)
*Figure: a close call. Each line is one tree's path to its vote.*

## What is this?

A random forest plus an anomaly detector, trained on the NSL-KDD dataset and served by a FastAPI API with a React dashboard. It is for people learning about or evaluating intrusion detection who want to see why a model decided something and what it misses. The forest knows the attacks it was trained on; the detector only knows what normal traffic looks like, and either can raise the alarm. It scores one record at a time; it does not capture live traffic or forecast.

## Quick start

Requires Python 3.11+ and Node.js `^20.19.0 || >=22.12.0`. The trained model is included. Run everything from the repository root.

**1. Start the API** at `http://127.0.0.1:8000`:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m uvicorn src.backend.main:app
```

**2. Start the dashboard** in a second terminal, then open the URL it prints:

```bash
npm --prefix src/frontend ci
npm --prefix src/frontend run dev
```

**Or use Docker**, with the dashboard at `http://localhost`:

```bash
docker compose up --build
```

## How it works

```mermaid
flowchart LR
  D[NSL-KDD files] --> T[train.py]
  T --> M[Model and encoder]
  D --> E[build_evidence.py]
  M --> E
  D --> P[anomaly.py]
  P --> S[Detector]
  S --> E
  S --> A
  E --> R[Results and samples]
  M --> A[FastAPI API]
  R --> A
  A <--> U[React dashboard]
```

*Figure: training and evaluation run offline; the API serves their output to the dashboard.*

```mermaid
sequenceDiagram
  participant D as Dashboard
  participant A as API
  participant F as Random forest
  D->>A: GET /evaluation, GET /replay
  A-->>D: Test results and sample records
  D->>A: POST /explain (one record)
  A->>F: Encode, then follow all 100 trees
  F-->>A: Path and vote of each tree
  A->>A: Ask the detector if it looks normal
  A-->>D: Risk score, paths, second check
```

*Figure: what happens when the dashboard loads and a connection is picked.*

| Endpoint | Returns |
|---|---|
| `GET /health` | Whether the model is loaded |
| `POST /predict` | `classification`, `label`, `risk_score` and `unusual` for one record |
| `POST /explain` | The same `risk_score`, each feature's contribution, every tree's path, and the second check |
| `GET /evaluation` | Test-set results at every whole-percent threshold |
| `GET /replay` | 600 sampled test records with true labels |

`risk_score` is the forest's attack probability. `unusual` is true when the detector finds the record unlike normal traffic. A record is classified as an attack if the risk is above 0.5 or it is unusual. Feature contributions add up to it exactly; they explain the model, not the cause of the traffic.

### Results

Measured on all 22,544 records of KDDTest+, with the alarm at its default of 50% risk:

| | Accuracy | Attacks caught | Known attack types | New attack types | Normal traffic flagged |
|---|---|---|---|---|---|
| Forest alone | 76.5% | 60.8% | 76.8% | 22.0% | 2.7% |
| Forest and detector | 91.4% | 91.8% | 97.5% | 77.9% | 9.1% |

- The detector uses PCA fitted on normal training records only. Its alarm line is chosen from training data, by holding out whole attack types, with a target of at most 5% false alarms. On the test set it flags more normal traffic than that.
- The 5% limit was added after an earlier, unlimited setting had been scored on the test set (91.4% accuracy, 11.7% flagged).
- NSL-KDD is simulated traffic from 1998. These results do not show how the system would perform on a modern network.

## Configuration

| Variable | Used by | Default | Purpose |
|---|---|---|---|
| `VITE_API_BASE_URL` | Dashboard, at build time | `/api` on the dashboard's own address | Only for an API with its own address. Must be `https://`, except on this machine |
| `NADTFE_EXTRA_ORIGINS` | API, at startup | Empty | Comma-separated origins of other sites that may call the API from a browser. Same rule |
| `NADTFE_MODEL_MANIFEST_SHA256` | API, at startup | Empty; required in production | Hash of the approved [model manifest](docs/MODEL_RELEASES.md) |
| `NADTFE_MAX_ACTIVE`, `NADTFE_MAX_WAITING`, `NADTFE_MAX_WAIT_SECONDS`, `NADTFE_MAX_BODY_BYTES` | API, at startup | 2, 16, 2, 16384 | [Capacity limits](DEPLOYMENT.md#capacity-limits) |

To run it on a server, see [DEPLOYMENT.md](DEPLOYMENT.md).

### Limits

The production setup limits how much work the public API accepts:

| Limit | Value |
|---|---|
| Scoring requests per visitor | 5 per second, bursts of 20 |
| Simultaneous API requests per visitor | 8 |
| Records scored at once | 2, with 16 more waiting up to 2 seconds |
| Request size | 16 KB |
| Time to answer | 10 seconds |
| API container | 1 CPU, 768 MB of memory |

Requests over a limit get a 429, 503, 413 or 504 response. [DEPLOYMENT.md](DEPLOYMENT.md#capacity-limits) says where each one is set.

## Usage

Score a sample record with the API running:

```python
import requests

api = "http://127.0.0.1:8000"
sample = requests.get(f"{api}/replay").json()
record = dict(zip(sample["columns"], sample["rows"][sample["examples"]["close"]]))

print(requests.post(f"{api}/predict", json=record).json())
# {'classification': 'attack', 'label': 1, 'risk_score': 0.6, 'unusual': True}
```

A record needs all 41 NSL-KDD features. Counts are whole numbers from 0, rates are between 0 and 1, and `service` may be any name of up to 64 characters. Both scoring endpoints reject anything else with a 422 that names the field. Every error has a stable `code`; when it is `busy`, try again after a moment. The full schema and a request form are at `http://127.0.0.1:8000/docs`.

Stream random test records to the API (needs the dataset, see below):

```bash
python -m src.backend.simulate_stream --n 5 --delay 0
```

## Screenshots

![Clues that pointed to an attack beside clues that pointed to normal](docs/screenshots/clues.png)
*Figure: the strongest clues for each side.*

![Three grids of 100 squares showing attacks caught and normal connections flagged](docs/screenshots/track-record.png)
*Figure: how often the model is right.*

## Development

```bash
python -m unittest
node --test src/frontend/src/*.test.js
npm --prefix src/frontend run lint
npm --prefix src/frontend run build
```

To retrain, place `KDDTrain+.txt` and `KDDTest+.txt` in `data/`, then run all three steps and [approve the new files](docs/MODEL_RELEASES.md). The API refuses to load files that were not approved, and `test_explain` fails if the results were built from a different model or detector.

```bash
python -m src.ml.train
python -m src.ml.anomaly
python -m src.ml.build_evidence
```

Every push to `main` runs these checks, then publishes both Docker images to Docker Hub as one matched pair. See [DEPLOYMENT.md](DEPLOYMENT.md#releases).

## Contributing

Open an issue or a pull request against `main`. Run the four checks above first.

## License

TODO: add a `LICENSE` file. An earlier README said MIT, but the repository contains no license text.

Dataset: M. Tavallaee, E. Bagheri, W. Lu and A. Ghorbani, "A Detailed Analysis of the KDD CUP 99 Data Set", IEEE CISDA 2009. `src/backend/artifacts/replay.json` contains 600 of its test records. TODO: confirm the redistribution terms and link the download page.
