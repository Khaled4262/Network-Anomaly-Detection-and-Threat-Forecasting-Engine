"""Checks the model files against the approved manifest before anything loads them.

Joblib files are pickles: loading one runs whatever code is inside it. So the
hashes are compared first, and the bytes that were hashed are the bytes that get
loaded.

The manifest is reviewed source, kept apart from models/. A deployment also pins
the manifest itself with NADTFE_MODEL_MANIFEST_SHA256, set on the host, so that
an image or a models/ volume cannot approve its own contents.

To approve a newly trained set, see docs/MODEL_RELEASES.md:

    python -m src.backend.model_files --release <name> --source "<where it came from>"
"""
import argparse
import hashlib
import hmac
import json
import os

ARTIFACTS_DIR = os.path.join(os.path.dirname(__file__), "artifacts")
MANIFEST_PATH = os.path.join(os.path.dirname(__file__), "model_manifest.json")
MANIFEST_PIN = "NADTFE_MODEL_MANIFEST_SHA256"
# Relative to the repo root, like every other path the API and src/ml use.
MODEL_FILES = {
    "model": os.path.join("models", "rf_baseline.joblib"),
    "encoder": os.path.join("models", "onehot_encoder.joblib"),
    "detector": os.path.join(ARTIFACTS_DIR, "detector.json"),
}


class UntrustedModelError(RuntimeError):
    """The model files are not the approved set, so nothing was loaded."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def approved_hashes(manifest_path: str = MANIFEST_PATH) -> dict:
    """Returns the approved hash of each file, or raises UntrustedModelError."""
    try:
        raw = read(manifest_path)
        manifest = json.loads(raw)
        hashes = {name: manifest["files"][name]["sha256"] for name in MODEL_FILES}
        complete = bool(manifest["release"]) and all(isinstance(h, str) for h in hashes.values())
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise UntrustedModelError(f"The model manifest is missing or incomplete ({type(e).__name__}).") from e
    if not complete:
        raise UntrustedModelError("The model manifest is incomplete.")
    pin = os.getenv(MANIFEST_PIN, "").strip().lower()
    if pin and not hmac.compare_digest(pin.encode(), sha256(raw).encode()):
        raise UntrustedModelError(f"The model manifest is not the one pinned by {MANIFEST_PIN}.")
    return hashes


def read_verified(manifest_path: str = MANIFEST_PATH, files: dict | None = None) -> dict:
    """Returns the bytes of all three files once every one matches the manifest."""
    approved = approved_hashes(manifest_path)
    contents = {}
    for name, path in (files or MODEL_FILES).items():
        try:
            contents[name] = read(path)
        except OSError as e:
            raise UntrustedModelError(f"The {name} file could not be read ({type(e).__name__}).") from e
        if not hmac.compare_digest(approved[name].encode(), sha256(contents[name]).encode()):
            raise UntrustedModelError(f"The {name} file does not match the approved manifest.")
    return contents


def main() -> None:
    parser = argparse.ArgumentParser(description="Approves the current model files by writing their hashes.")
    parser.add_argument("--release", required=True, help="a name for this set, for example 2027-01-model")
    parser.add_argument("--source", required=True, help="who trained it, from which commit and dataset")
    args = parser.parse_args()

    training_file = os.path.join("data", "KDDTrain+.txt")
    manifest = {
        "release": args.release,
        "source": args.source,
        "training_file_sha256": sha256(read(training_file)) if os.path.exists(training_file) else None,
        "files": {
            name: {"path": os.path.relpath(path).replace(os.sep, "/"), "sha256": sha256(read(path))}
            for name, path in MODEL_FILES.items()
        },
    }
    raw = (json.dumps(manifest, indent=2) + "\n").encode()
    with open(MANIFEST_PATH, "wb") as f:
        f.write(raw)
    print(f"Wrote {os.path.relpath(MANIFEST_PATH)}. After review, deploy it with:")
    print(f"{MANIFEST_PIN}={sha256(raw)}")


if __name__ == "__main__":
    main()
