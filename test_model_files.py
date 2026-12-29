import json
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

from src.backend import main, model_files
from src.backend.model_files import MANIFEST_PIN, UntrustedModelError, sha256


class ModelVerificationTests(unittest.TestCase):
    """Fake files and a fake loader. Nothing here is a real model."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.files = {name: os.path.join(folder.name, name) for name in ("model", "encoder", "detector")}
        self.manifest = os.path.join(folder.name, "manifest.json")
        detector = {"columns": ["a"], "mean": [0], "scale": [1], "center": [0], "components": [[1]],
                    "threshold": 1, "quantile": 0.9}
        self.write("model", b"fake model")
        self.write("encoder", b"fake encoder")
        self.write("detector", json.dumps(detector).encode())
        self.approve()

        self.loader = Mock(side_effect=[Mock(feature_names_in_=["a"]), Mock()])
        env = {k: v for k, v in os.environ.items() if k != MANIFEST_PIN}
        for target in (
            patch.dict(os.environ, env, clear=True),
            patch.object(main, "read_verified", lambda: model_files.read_verified(self.manifest, self.files)),
            patch.object(main.joblib, "load", self.loader),
            patch.object(main, "ForestExplainer"),
            patch.multiple(main, model=None, encoder=None, model_columns=None, explainer=None, detector=None),
        ):
            target.start()
            self.addCleanup(target.stop)

    def write(self, name, content):
        with open(self.files[name], "wb") as f:
            f.write(content)

    def approve(self, **changes):
        files = {name: {"sha256": sha256(model_files.read(path))} for name, path in self.files.items()}
        with open(self.manifest, "w", encoding="utf-8") as f:
            json.dump({"release": "test", "files": files, **changes}, f)

    def assert_nothing_loads(self):
        with self.assertRaises(UntrustedModelError):
            main.load_artifacts()
        self.loader.assert_not_called()
        self.assertIsNone(main.model)

    def test_matching_set_loads(self):
        main.load_artifacts()
        self.assertEqual([c.args[0].getvalue() for c in self.loader.call_args_list], [b"fake model", b"fake encoder"])
        self.assertEqual(main.model_columns, ["a"])

    def test_matching_set_still_needs_matching_columns(self):
        self.loader.side_effect = [Mock(feature_names_in_=["b"]), Mock()]
        with self.assertRaisesRegex(RuntimeError, "doesn't match the model"):
            main.load_artifacts()
        self.assertIsNone(main.model)

    def test_any_changed_file(self):
        for name in self.files:
            with self.subTest(name):
                original = model_files.read(self.files[name])
                self.write(name, original + b"!")
                self.assert_nothing_loads()
                self.write(name, original)

    def test_any_missing_file(self):
        for name in self.files:
            with self.subTest(name):
                original = model_files.read(self.files[name])
                os.remove(self.files[name])
                self.assert_nothing_loads()
                self.write(name, original)

    def test_missing_or_incomplete_manifest(self):
        self.approve(release="")
        self.assert_nothing_loads()
        self.approve(files={"model": {"sha256": sha256(b"fake model")}})
        self.assert_nothing_loads()
        with open(self.manifest, "w", encoding="utf-8") as f:
            f.write("[]")
        self.assert_nothing_loads()
        os.remove(self.manifest)
        self.assert_nothing_loads()

    def test_pin_rejects_a_replaced_manifest(self):
        pin = sha256(model_files.read(self.manifest))
        with patch.dict(os.environ, {MANIFEST_PIN: pin}):
            # Someone who can replace the files can rewrite the manifest to match them.
            self.write("model", b"other model")
            self.approve()
            self.assert_nothing_loads()
            self.write("model", b"fake model")
            self.approve()
            main.load_artifacts()
        self.assertIsNotNone(main.model)


class TrackedModelTests(unittest.TestCase):
    def test_tracked_files_are_the_approved_ones(self):
        self.assertEqual(set(model_files.read_verified()), {"model", "encoder", "detector"})
