"""Moves both `latest` tags to a pair of images built from one tested revision.

    python scripts/release.py --revision <commit> --backend <digest> --frontend <digest>

The release workflow runs this last, after the tests passed and both images were
pushed under `sha-<commit>`. The pair being replaced is kept under
`rollback-<commit>`, and the whole change is written to release.json. If any step
fails, `latest` goes back to the pair it had.
"""
import argparse
import hashlib
import json
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPOSITORIES = {"backend": "khaled4262/nadtfe-backend", "frontend": "khaled4262/nadtfe-frontend"}


class DockerHub:
    """The two registry operations a release needs."""

    def digest(self, reference: str) -> str:
        return self._imagetools("inspect", reference, "--format", "{{.Manifest.Digest}}").strip()

    def tag(self, repository: str, digest: str, tag: str) -> None:
        # Without --prefer-index=false a single-platform image would be wrapped in
        # a new index and get a different digest.
        self._imagetools("create", "--prefer-index=false", "--tag", f"{repository}:{tag}", f"{repository}@{digest}")

    @staticmethod
    def _imagetools(*args: str) -> str:
        command = ["docker", "buildx", "imagetools", *args]
        return subprocess.run(command, check=True, stdout=subprocess.PIPE, text=True).stdout


def promote(registry, revision: str, staged: dict) -> dict:
    """Points `latest` at the staged pair and returns the record of the change."""
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("The revision must be a full commit id")
    for name, repository in REPOSITORIES.items():
        if registry.digest(f"{repository}:sha-{revision}") != staged[name]:
            raise RuntimeError(f"The staged {name} image is not the one this run built")

    previous = {name: registry.digest(f"{repository}:latest") for name, repository in REPOSITORIES.items()}
    record = {"revision": revision, "images": dict(staged), "previous": previous, "rollback_tag": None}
    if previous == staged:
        return record  # A rerun of a release that already went out.

    record["rollback_tag"] = f"rollback-{revision}"
    for name, repository in REPOSITORIES.items():
        registry.tag(repository, previous[name], record["rollback_tag"])
    try:
        for name, repository in REPOSITORIES.items():
            registry.tag(repository, staged[name], "latest")
        for name, repository in REPOSITORIES.items():
            if registry.digest(f"{repository}:latest") != staged[name]:
                raise RuntimeError(f"latest does not point to the new {name} image")
    except Exception:
        restore(registry, previous)
        raise
    return record


def restore(registry, previous: dict) -> None:
    """Puts both `latest` tags back, trying the second even if the first fails."""
    for name, repository in REPOSITORIES.items():
        try:
            registry.tag(repository, previous[name], "latest")
        except Exception as error:
            print(f"::error::Could not restore {repository}:latest to {previous[name]}: {error}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Promotes a staged pair of images to latest.")
    parser.add_argument("--revision", required=True)
    parser.add_argument("--backend", required=True, help="digest of the staged backend image")
    parser.add_argument("--frontend", required=True, help="digest of the staged frontend image")
    args = parser.parse_args()

    record = promote(DockerHub(), args.revision, {"backend": args.backend, "frontend": args.frontend})
    manifest = (ROOT / "src" / "backend" / "model_manifest.json").read_bytes()
    record["model_manifest_sha256"] = hashlib.sha256(manifest).hexdigest()
    text = json.dumps(record, indent=2)
    pathlib.Path("release.json").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
