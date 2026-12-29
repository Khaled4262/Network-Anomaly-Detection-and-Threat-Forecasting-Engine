"""Runs a backend image the way production does and scores one record in it.

    python scripts/smoke_image.py nadtfe-backend

The container gets no network, a read-only filesystem, and models/ from this
checkout mounted read-only.
"""
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

INSIDE = """
import os, shutil
from src.backend import main
from src.backend.schemas import NetworkLogRecord

assert os.getuid() != 0, "running as root"
for folder in ("models", "src"):
    for parent, _, names in os.walk(folder):
        for path in [parent, *(os.path.join(parent, name) for name in names)]:
            assert not os.access(path, os.W_OK), f"{path} is writable"
assert shutil.which("gcc") is None, "build tools are in the runtime image"

main.load_artifacts()
record = NetworkLogRecord(**NetworkLogRecord.model_config["json_schema_extra"]["example"])
answer = main.predict(record)
assert 0 <= answer.risk_score <= 1
assert abs(main.explain(record)["risk_score"] - answer.risk_score) < 1e-9
print(f"uid {os.getuid()}: scored one record as {answer.classification}, risk {answer.risk_score}")
"""


def main() -> None:
    image = sys.argv[1]
    user = subprocess.run(
        ["docker", "image", "inspect", "--format", "{{.Config.User}}", image],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    if user.split(":")[0] in ("", "0", "root"):
        sys.exit(f"{image} is configured to run as root")
    subprocess.run(
        [
            "docker", "run", "--rm", "--interactive", "--network", "none", "--read-only",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--mount", f"type=bind,source={ROOT / 'models'},target=/app/models,readonly",
            image, "python", "-",
        ],
        check=True, input=INSIDE, text=True,
    )


if __name__ == "__main__":
    main()
