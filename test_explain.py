import unittest

import numpy as np

from src.backend import main
from src.backend.model_files import MODEL_FILES
from src.backend.schemas import NetworkLogRecord
from src.ml.build_evidence import count_above, file_sha256


class ExplanationTests(unittest.TestCase):
    """Runs against the tracked model, encoder and artifacts."""

    @classmethod
    def setUpClass(cls):
        main.load_artifacts()
        replay = main.replay()
        cls.records = [
            NetworkLogRecord(**dict(zip(replay["columns"], row))) for row in replay["rows"][:25]
        ]

    @classmethod
    def tearDownClass(cls):
        main.model = main.encoder = main.model_columns = main.explainer = main.detector = None

    def test_risk_matches_predict(self):
        for record in self.records:
            self.assertAlmostEqual(
                main.explain(record)["risk_score"], main.predict(record).risk_score, places=9
            )

    def test_contributions_add_up_to_risk(self):
        for record in self.records:
            result = main.explain(record)
            total = result["base_rate"] + sum(c["contribution"] for c in result["contributions"])
            self.assertAlmostEqual(total, result["risk_score"], places=9)

    def test_reports_raw_features_and_every_tree(self):
        result = main.explain(self.records[0])
        self.assertEqual(
            {c["feature"] for c in result["contributions"]}, set(NetworkLogRecord.model_fields)
        )
        self.assertEqual(len(result["trees"]), len(main.model.estimators_))
        for tree in result["trees"]:
            self.assertEqual(len(tree["splits"]), len(tree["path"]) - 1)

    def test_either_check_raises_the_alarm(self):
        for record in self.records:
            forest = main.explain(record)
            answer = main.predict(record)
            self.assertEqual(answer.unusual, forest["second_check"]["unusual"])
            expected = forest["risk_score"] > 0.5 or answer.unusual
            self.assertEqual(answer.classification == "attack", expected)

    def test_second_check_accounts_for_every_feature(self):
        drivers = main.explain(self.records[0])["second_check"]["drivers"]
        self.assertEqual({d["feature"] for d in drivers}, set(NetworkLogRecord.model_fields))
        self.assertAlmostEqual(sum(d["share"] for d in drivers), 1.0, places=9)

    def test_evaluation_was_built_from_the_tracked_model(self):
        self.assertEqual(main.evaluation()["detector"]["sha256"], file_sha256(MODEL_FILES["detector"]))
        self.assertEqual(main.evaluation()["model"]["sha256"], file_sha256(MODEL_FILES["model"]))


class CountAboveTests(unittest.TestCase):
    def test_threshold_is_exclusive_like_the_classifier(self):
        above = count_above(np.array([0.0, 0.5, 0.51, 1.0]))
        self.assertEqual((above[0], above[50], above[51], above[100]), (3, 2, 1, 0))
