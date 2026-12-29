"""Offline checks of the workflow, production routing and image configuration."""
import re
import unittest

import yaml


def text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def load(path):
    return yaml.safe_load(text(path))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.workflow = load(".github/workflows/deploy.yml")
        self.jobs = self.workflow["jobs"]
        self.steps = [step for job in self.jobs.values() for step in job["steps"]]

    def test_actions_are_pinned_to_commits(self):
        used = [step["uses"] for step in self.steps if "uses" in step]
        self.assertTrue(used)
        for action in used:
            self.assertRegex(action, r"^[\w-]+/[\w-]+@[0-9a-f]{40}$")

    def test_repository_token_can_only_read(self):
        self.assertEqual(self.workflow["permissions"], {"contents": "read"})
        for job in self.jobs.values():
            self.assertNotIn("permissions", job)

    def test_checkout_keeps_no_credentials(self):
        checkouts = [step for step in self.steps if step.get("uses", "").startswith("actions/checkout@")]
        self.assertEqual(len(checkouts), len(self.jobs))
        for step in checkouts:
            self.assertIs(step["with"]["persist-credentials"], False)

    def test_registry_credentials_stay_in_the_release_job(self):
        self.assertNotIn("secrets.", str(self.jobs["test"]))
        holders = [step["name"] for step in self.steps if "secrets." in str(step)]
        self.assertEqual(holders, ["Log in to Docker Hub"])
        for job in self.jobs.values():
            self.assertNotIn("secrets.", str({k: v for k, v in job.items() if k != "steps"}))
        self.assertNotIn("secrets.", str(self.workflow.get("env")))

    def test_only_main_releases_and_only_after_the_tests(self):
        release = self.jobs["release"]
        self.assertEqual(release["needs"], "test")
        self.assertIn("github.event_name == 'push'", release["if"])
        self.assertNotIn("pull_request_target", self.workflow[True])  # YAML reads the key "on" as true.
        for step in self.steps:
            self.assertNotIn("continue-on-error", step)
            self.assertNotIn("if", step)
            if "push" in step.get("with", {}):
                self.assertNotIn("latest", step["with"]["tags"])


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.services = load("deploy/docker-compose.yml")["services"]
        self.networks = load("deploy/docker-compose.yml")["networks"]

    def test_tls_ends_at_the_only_public_service(self):
        public = [name for name, service in self.services.items() if "ports" in service]
        self.assertEqual(public, ["caddy"])
        self.assertIn("443:443", self.services["caddy"]["ports"])
        sites = re.findall(r"^(\S+) \{$", text("deploy/Caddyfile"), re.MULTILINE)
        self.assertEqual(sites, ["https://{$NADTFE_DOMAIN}"])

    def test_backend_is_private(self):
        self.assertEqual(self.services["backend"]["networks"], ["api"])
        self.assertTrue(self.networks["api"]["internal"])
        self.assertNotIn("api", self.services["caddy"]["networks"])

    def test_deployment_requires_the_manifest_pin(self):
        pin = self.services["backend"]["environment"]["NADTFE_MODEL_MANIFEST_SHA256"]
        self.assertTrue(pin.startswith("${NADTFE_MODEL_MANIFEST_SHA256:?"))

    def test_local_compose_stays_on_this_machine(self):
        for service in load("docker-compose.yml")["services"].values():
            for port in service["ports"]:
                self.assertTrue(port.startswith("127.0.0.1:"), port)

    def test_no_remote_plain_http_address_is_configured(self):
        local = {"localhost", "127.0.0.1", "backend"}
        for path in (".github/workflows/deploy.yml", "docker-compose.yml", "deploy/docker-compose.yml",
                     "deploy/Caddyfile", "Dockerfile.backend", "src/frontend/Dockerfile", "src/frontend/nginx.conf",
                     "src/frontend/.env.example", "src/frontend/vite.config.js", "src/backend/main.py"):
            for host in re.findall(r"http://([\w.-]+)", text(path)):
                self.assertIn(host, local, path)


class LimitTests(unittest.TestCase):
    def test_the_edge_limits_scoring(self):
        nginx = text("src/frontend/nginx.conf")
        scoring = re.search(r"location ~ \^/api/\(predict\|explain\)\$ \{(.*?)\n    \}", nginx, re.DOTALL)[1]
        self.assertIn("limit_req zone=scoring burst=20 nodelay;", scoring)
        self.assertIn("limit_conn clients 8;", scoring)
        for line in ("rate=5r/s", "client_max_body_size 16k;", "proxy_read_timeout 10s;", "limit_req_status 429;"):
            self.assertIn(line, nginx)

    def test_the_backend_has_cpu_and_memory_limits(self):
        backend = load("deploy/docker-compose.yml")["services"]["backend"]
        for key in ("cpus", "mem_limit", "pids_limit"):
            self.assertIn(key, backend)


class PageTests(unittest.TestCase):
    def setUp(self):
        self.nginx = text("src/frontend/nginx.conf")

    def test_protection_headers_cover_every_location(self):
        server, locations = self.nginx.split("    location ", 1)
        for line in ("default-src 'none'", "script-src 'self';", "frame-ancestors 'none'",
                     'X-Content-Type-Options "nosniff" always;', 'X-Frame-Options "DENY" always;'):
            self.assertIn(line, server)
        self.assertNotIn("unsafe-", server)
        self.assertNotIn("add_header", locations)  # It would drop the ones above.

    def test_answers_through_the_tls_proxy_are_compressed(self):
        for line in ("gzip on;", "gzip_proxied any;", "application/javascript"):
            self.assertIn(line, self.nginx)


class ImageTests(unittest.TestCase):
    def test_backend_runs_without_root_or_build_tools(self):
        runtime = text("Dockerfile.backend").split(" AS runtime", 1)[1]
        self.assertRegex(runtime, r"\nUSER 10001:10001\n")
        self.assertNotIn("apt-get", runtime)
        self.assertNotIn("USER", runtime.split("USER 10001:10001", 1)[1])
