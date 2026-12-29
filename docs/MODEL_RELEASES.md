# Model releases

The model and encoder are Joblib files, and loading a Joblib file can run code hidden in it. The API therefore loads nothing until the model, the encoder and `detector.json` all match `src/backend/model_manifest.json`. It then checks that the detector and model use the same columns.

## What makes a set trustworthy

- **The manifest** names the release, says where the files came from, and holds the SHA-256 of all three. It is source code: a change to it needs the same review as any other change.
- **The pin** is the SHA-256 of the manifest itself, kept on the server as `NADTFE_MODEL_MANIFEST_SHA256`. The production compose file refuses to start without it. It is what stops an image or a `models/` volume from approving its own contents, so never read it from the image. Without the variable, as in local development, the API trusts the manifest in the checkout.

The only approved source is a run of the three training steps below, from a reviewed commit, on the original NSL-KDD `KDDTrain+.txt`. Never approve files that were downloaded or sent to you.

## Current release

`nsl-kdd-baseline-1` is the set that was already in the repository at commit `f5aa69f`. Its hashes were taken from those files. The hash of the training file was not recorded when it was trained, so this entry shows that the files have not changed since, not how they were made. Retraining closes that gap.

## Approve a new model

```bash
python -m src.ml.train
python -m src.ml.anomaly
python -m src.ml.build_evidence
python -m src.backend.model_files --release <name> --source "<who trained it, from which commit>"
```

The last command writes the manifest, including the hash of `data/KDDTrain+.txt`, and prints the pin. Commit the manifest together with the three files. After review, put the new pin on the server **before** the release goes out and restart with it. Until the pin and the image agree, the API stays down on purpose.

To print the pin of a reviewed checkout:

```bash
python -c "import hashlib; print(hashlib.sha256(open('src/backend/model_manifest.json','rb').read()).hexdigest())"
```
