"""Simulates releases against a fake registry, by walking the real workflow."""
import contextlib
import io
import re
import unittest

import yaml

from scripts.release import REPOSITORIES, promote

REVISION = "a" * 40
OLD = {"backend": "sha256:old-backend", "frontend": "sha256:old-frontend"}
NEW = {"backend": "sha256:new-backend", "frontend": "sha256:new-frontend"}


class FakeRegistry:
    def __init__(self):
        self.tags = {f"{REPOSITORIES[name]}:latest": digest for name, digest in OLD.items()}
        self.fail_on = set()

    def digest(self, reference):
        return self.tags[reference]

    def tag(self, repository, digest, tag):
        reference = f"{repository}:{tag}"
        if (reference, digest) in self.fail_on:
            raise RuntimeError("push failed")
        self.tags[reference] = digest

    def pair(self, tag):
        return {name: self.tags.get(f"{repository}:{tag}") for name, repository in REPOSITORIES.items()}


def run_workflow(registry, fail_at=None):
    """Runs the jobs in order. Like GitHub, a failed step ends its job and every job that needs it."""
    with open(".github/workflows/deploy.yml", encoding="utf-8") as f:
        workflow = yaml.safe_load(f)
    env = workflow["jobs"]["release"]["env"]
    failed, record, ran = set(), None, []
    for job_name, job in workflow["jobs"].items():
        needs = job.get("needs", [])
        if failed & set([needs] if isinstance(needs, str) else needs):
            failed.add(job_name)
            continue
        for step in job["steps"]:
            ran.append(step["name"])
            if step["name"] == fail_at:
                failed.add(job_name)
                break
            if step.get("with", {}).get("push"):
                tags = step["with"]["tags"].replace("${{ github.sha }}", REVISION)
                tags = re.sub(r"\$\{\{ env\.(\w+) \}\}", lambda m: env[m[1]], tags)
                registry.tags[tags] = NEW[step["id"]]
            if "scripts/release.py" in step.get("run", ""):
                record = promote(registry, REVISION, NEW)
    return record, ran


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.registry = FakeRegistry()

    def test_success_moves_both_and_records_the_previous_pair(self):
        record, _ = run_workflow(self.registry)
        self.assertEqual(self.registry.pair("latest"), NEW)
        self.assertEqual(self.registry.pair(record["rollback_tag"]), OLD)
        self.assertEqual((record["revision"], record["images"], record["previous"]), (REVISION, NEW, OLD))

    def test_any_earlier_failure_leaves_both_alone(self):
        _, steps = run_workflow(FakeRegistry())
        before_promotion = steps[: steps.index("Move both latest tags to the new pair")]
        for name in ("Test the API, models and release configuration", "Test the dashboard", "Build frontend image",
                     "Stage frontend image"):
            self.assertIn(name, before_promotion)
        for name in before_promotion:
            with self.subTest(name):
                registry = FakeRegistry()
                record, _ = run_workflow(registry, fail_at=name)
                self.assertIsNone(record)
                self.assertEqual(registry.pair("latest"), OLD)

    def test_nothing_is_pushed_until_both_images_are_built(self):
        run_workflow(self.registry, fail_at="Build frontend image")
        self.assertEqual(set(self.registry.tags), {f"{r}:latest" for r in REPOSITORIES.values()})

    def test_half_finished_promotion_is_undone(self):
        self.registry.fail_on = {(f"{REPOSITORIES['frontend']}:latest", NEW["frontend"])}
        with self.assertRaises(RuntimeError):
            run_workflow(self.registry)
        self.assertEqual(self.registry.pair("latest"), OLD)

    def test_failed_restore_is_reported(self):
        frontend = f"{REPOSITORIES['frontend']}:latest"
        self.registry.fail_on = {(frontend, NEW["frontend"]), (f"{REPOSITORIES['backend']}:latest", OLD["backend"])}
        output = io.StringIO()
        with contextlib.redirect_stdout(output), self.assertRaises(RuntimeError):
            run_workflow(self.registry)
        self.assertIn("::error::Could not restore khaled4262/nadtfe-backend:latest", output.getvalue())

    def test_rerun_keeps_the_real_previous_pair(self):
        run_workflow(self.registry)
        record, _ = run_workflow(self.registry)
        self.assertIsNone(record["rollback_tag"])
        self.assertEqual(self.registry.pair(f"rollback-{REVISION}"), OLD)

    def test_staged_image_must_be_the_one_that_was_built(self):
        for name, repository in REPOSITORIES.items():
            self.registry.tags[f"{repository}:sha-{REVISION}"] = NEW[name]
        with self.assertRaises(RuntimeError):
            promote(self.registry, REVISION, {**NEW, "backend": "sha256:other"})
        self.assertEqual(self.registry.pair("latest"), OLD)
