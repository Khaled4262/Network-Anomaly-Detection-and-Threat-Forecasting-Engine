import asyncio
import json
import re
import threading
import unittest
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
from fastapi import HTTPException
from src.backend import limits, main
from src.backend.schemas import NetworkLogRecord

EXAMPLE = NetworkLogRecord.model_config["json_schema_extra"]["example"]


async def call(path, body=None, headers=()):
    """Sends one request straight to the app. Returns (status, headers, body text)."""
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    incoming = [{"type": "http.request", "body": raw, "more_body": False}]
    sent = []

    async def receive():
        if incoming:
            return incoming.pop()
        await asyncio.Event().wait()  # The client stays connected.

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "scheme": "http",
        "method": "GET" if body is None else "POST", "path": path, "raw_path": path.encode(),
        "query_string": b"", "root_path": "", "client": ("test", 1), "server": ("test", 80),
        "headers": [(b"content-type", b"application/json"), *headers],
    }
    try:
        await main.app(scope, receive, send)
    except Exception:
        if not sent:  # Starlette re-raises after answering, for the server's log.
            raise
    content = b"".join(m.get("body", b"") for m in sent[1:]).decode()
    return sent[0]["status"], dict(sent[0]["headers"]), content


def post(path, body):
    return asyncio.run(call(path, body))


class PredictionTests(unittest.TestCase):
    def setUp(self):
        self.record = NetworkLogRecord(**EXAMPLE)

    def test_missing_model_returns_503(self):
        with patch.object(main, "model", None), patch.object(main, "encoder", None):
            with self.assertRaises(HTTPException) as caught:
                main.predict(self.record)
        self.assertEqual(caught.exception.status_code, 503)

    def test_aligns_columns_and_uses_class_order(self):
        model = Mock()
        model.classes_ = np.array([1, 0])
        model.predict_proba.return_value = np.array([[0.8, 0.2]])
        encoded = pd.DataFrame({"extra": [9], "kept": [2]})
        with patch.multiple(main, model=model, encoder=object(), model_columns=["kept", "missing"], detector=None):
            with patch.object(main, "apply_encoding", return_value=encoded):
                result = main.predict(self.record)
        sent = model.predict_proba.call_args.args[0]
        self.assertEqual(list(sent.columns), ["kept", "missing"])
        self.assertEqual(sent.iloc[0].tolist(), [2, 0])
        self.assertEqual(result.classification, "attack")
        self.assertEqual(result.label, 1)
        self.assertAlmostEqual(result.risk_score, 0.8)
    def test_failed_load_does_not_publish_partial_artifacts(self):
        new_model = Mock()
        with patch.multiple(main, model=None, encoder=None, model_columns=None):
            with patch.object(main.joblib, "load", side_effect=[new_model, ValueError("damaged")]):
                with self.assertRaises(ValueError):
                    main.load_artifacts()
            self.assertIsNone(main.model)
            self.assertIsNone(main.encoder)
            self.assertIsNone(main.model_columns)


class ExampleTests(unittest.TestCase):
    """The made-up examples people start from must score the way they are labelled."""

    @classmethod
    def setUpClass(cls):
        for name in ("model", "encoder", "model_columns", "explainer", "detector"):
            cls.addClassCleanup(setattr, main, name, getattr(main, name))
        main.load_artifacts()

    def dashboard_example(self, name):
        with open("src/frontend/src/fields.js", encoding="utf-8") as f:
            source = f.read()
        body = re.search(rf"export const {name} = (\{{.*?\}});", source, re.DOTALL)[1]
        quoted = re.sub(r"(\w+):", r'"\1":', body)
        return NetworkLogRecord(**json.loads(re.sub(r",\s*\}", "}", quoted)))

    def test_ordinary_request_is_normal(self):
        for record in (NetworkLogRecord(**EXAMPLE), self.dashboard_example("EXAMPLE_NORMAL")):
            result = main.predict(record)
            self.assertEqual(result.classification, "normal")
            self.assertFalse(result.unusual)

    def test_syn_flood_is_an_attack(self):
        self.assertEqual(main.predict(self.dashboard_example("EXAMPLE_ATTACK")).classification, "attack")


class RecordRuleTests(unittest.TestCase):
    """Both routes share one schema, so each case is sent to both."""

    routes = ("/predict", "/explain")

    def setUp(self):
        self.scored = Mock(side_effect=main.ApiError("scoring_failed"))
        for name in ("predict", "explain"):
            patcher = patch.object(main, name, self.scored)
            patcher.start()
            self.addCleanup(patcher.stop)

    def answers(self, change):
        body = json.dumps({**EXAMPLE, **change}).encode()  # Writes NaN and Infinity as such.
        return [post(route, body) for route in self.routes]

    def test_accepts_the_documented_limits(self):
        cases = [
            {"duration": 0}, {"src_bytes": 2**53 - 1}, {"land": 0}, {"land": 1}, {"su_attempted": 2},
            {"serror_rate": 0}, {"serror_rate": 1}, {"protocol_type": "icmp"}, {"flag": "OTH"},
            {"service": "x"}, {"service": "never_seen_before"}, {"service": "x" * 64},
        ]
        for change in cases:
            with self.subTest(change):
                self.scored.reset_mock()
                self.assertEqual([status for status, _, _ in self.answers(change)], [500, 500])
                self.assertEqual(self.scored.call_count, 2)

    def test_rejects_everything_else_before_scoring(self):
        cases = [
            {"duration": -1}, {"src_bytes": 2**53}, {"count": 1.5}, {"land": 2}, {"logged_in": -1},
            {"su_attempted": 3}, {"serror_rate": 1.01}, {"serror_rate": -0.01},
            {"serror_rate": float("nan")}, {"serror_rate": float("inf")}, {"dst_host_rerror_rate": float("-inf")},
            {"count": float("nan")}, {"protocol_type": "sctp"}, {"flag": "XX"}, {"service": ""}, {"service": "   "},
            {"service": "x" * 65}, {"service": None},
        ]
        for change in cases:
            with self.subTest(change):
                first, second = self.answers(change)
                self.assertEqual(first[0], 422)
                self.assertEqual(first[2], second[2])
                body = json.loads(first[2])
                self.assertEqual(body["code"], "invalid_record")
                self.assertEqual([e["loc"] for e in body["detail"]], [["body", next(iter(change))]])
        self.scored.assert_not_called()

    def test_errors_never_repeat_the_submitted_value(self):
        for change in ({"service": "private-value" * 9}, {"duration": "private-value"}, {"flag": "private-value"}):
            for _, _, body in self.answers(change):
                self.assertNotIn("private-value", body)
        for _, _, body in (post(route, b'{"service": private-value') for route in self.routes):
            self.assertNotIn("private-value", body)


class SafeErrorTests(unittest.TestCase):
    secret = "C:/secret/model.joblib: bad value 'private-value', run python -m src.ml.train"

    def assert_safe(self, answer, status, code):
        self.assertEqual(answer[0], status)
        body = json.loads(answer[2])
        self.assertEqual(body, {"code": code, "detail": main.ApiError(code).detail})
        for part in ("secret", "private-value", "python -m", "joblib", "Error"):
            self.assertNotIn(part, answer[2])

    def test_encoder_failure(self):
        with patch.multiple(main, model=Mock(), encoder=Mock()):
            with patch.object(main, "apply_encoding", side_effect=ValueError(self.secret)):
                for route in ("/predict", "/explain"):
                    with self.assertLogs("uvicorn.error") as logs:
                        self.assert_safe(post(route, EXAMPLE), 500, "scoring_failed")
                    self.assertIn("ValueError at ", logs.output[0])
                    self.assertNotIn("private-value", "".join(logs.output))

    def test_scoring_failure(self):
        with patch.object(main, "predict", side_effect=ValueError(self.secret)):
            with self.assertLogs("uvicorn.error") as logs:
                self.assert_safe(post("/predict", EXAMPLE), 500, "scoring_failed")
            self.assertNotIn("private-value", "".join(logs.output))

    def test_missing_results(self):
        with patch.object(main, "ARTIFACTS_DIR", "no-such-folder"):
            for route in ("/evaluation", "/replay"):
                with self.assertLogs("uvicorn.error"):
                    self.assert_safe(asyncio.run(call(route)), 503, "results_unavailable")

    def test_model_not_loaded(self):
        with patch.multiple(main, model=None, encoder=None):
            self.assert_safe(post("/predict", EXAMPLE), 503, "model_not_ready")

    def test_anything_unexpected(self):
        with patch.object(main, "read_artifact", side_effect=RuntimeError(self.secret)):
            self.assert_safe(asyncio.run(call("/replay")), 500, "internal_error")


class CapacityTests(unittest.IsolatedAsyncioTestCase):
    """Uses a fake scorer that blocks until the test lets it finish."""

    async def asyncSetUp(self):
        self.started = threading.Semaphore(0)
        self.finish = threading.Event()
        self.addCleanup(self.finish.set)
        self.calls = 0

        def slow_score(record):
            self.calls += 1
            self.started.release()
            self.finish.wait(10)
            return main.PredictionResponse(classification="normal", label=0, risk_score=0.0, unusual=False)

        for target in (
            patch.object(main, "predict", slow_score),
            patch.object(main, "gate", limits.ScoringGate(active=1, waiting=1, wait_seconds=5)),
        ):
            target.start()
            self.addCleanup(target.stop)

    async def begin(self):
        """Starts a request and waits until its scorer is running."""
        task = asyncio.create_task(call("/predict", EXAMPLE))
        self.assertTrue(await asyncio.to_thread(self.started.acquire, timeout=5))
        return task

    async def test_excess_work_is_refused_before_inference(self):
        running = await self.begin()
        queued = asyncio.create_task(call("/predict", EXAMPLE))
        while main.gate.waiting == 0:
            await asyncio.sleep(0)
        status, headers, body = await call("/predict", EXAMPLE)
        self.assertEqual((status, json.loads(body)["code"], headers[b"retry-after"]), (503, "busy", b"1"))
        self.assertEqual(self.calls, 1)
        self.finish.set()
        self.assertEqual([(await running)[0], (await queued)[0]], [200, 200])
        self.assertEqual(self.calls, 2)

    async def test_waiting_is_bounded_in_time(self):
        main.gate.wait_seconds = 0.05
        running = await self.begin()
        self.assertEqual((await call("/predict", EXAMPLE))[0], 503)
        self.assertEqual((self.calls, main.gate.waiting), (1, 0))
        self.finish.set()
        self.assertEqual((await running)[0], 200)

    async def test_cancelled_while_waiting_frees_the_place(self):
        running = await self.begin()
        queued = asyncio.create_task(call("/predict", EXAMPLE))
        while main.gate.waiting == 0:
            await asyncio.sleep(0)
        queued.cancel()
        await asyncio.gather(queued, return_exceptions=True)
        self.assertEqual((main.gate.waiting, self.calls), (0, 1))
        self.finish.set()
        await running
        self.assertEqual((await call("/predict", EXAMPLE))[0], 200)

    async def test_cancelled_while_scoring_frees_the_slot_when_the_work_ends(self):
        running = await self.begin()
        running.cancel()
        await asyncio.sleep(0.05)
        self.assertTrue(main.gate._slots.locked())  # The thread is still busy.
        self.finish.set()
        await asyncio.gather(running, return_exceptions=True)
        self.assertEqual((await call("/predict", EXAMPLE))[0], 200)

    async def test_a_visitor_who_left_is_not_scored(self):
        request = Mock()
        request.is_disconnected = Mock(side_effect=lambda: asyncio.sleep(0, result=True))
        with self.assertRaises(HTTPException):
            await main.run_scoring(main.predict, NetworkLogRecord(**EXAMPLE), request)
        self.assertEqual(self.calls, 0)

    async def test_large_bodies_are_refused(self):
        status, _, body = await call("/predict", b" " * (limits.MAX_BODY_BYTES + 1))
        self.assertEqual((status, json.loads(body)["code"], self.calls), (413, "request_too_large", 0))


class OriginTests(unittest.TestCase):
    def test_accepts_https_and_this_machine(self):
        self.assertEqual(main.allowed_origins(""), [])
        good = ["https://dashboard.example", "http://localhost", "http://127.0.0.1:5173"]
        self.assertEqual(main.allowed_origins(" , ".join(good)), good)

    def test_rejects_everything_else(self):
        for origin in (
            "http://16.52.234.137", "http://localhost.example", "http://localhost@dashboard.example",
            "https://dashboard.example/", "https://", "dashboard.example", "*", "null",
        ):
            with self.subTest(origin), self.assertRaises(ValueError):
                main.allowed_origins(origin)
