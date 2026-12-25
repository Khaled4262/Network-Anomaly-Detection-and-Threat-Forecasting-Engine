import unittest
from unittest.mock import Mock, patch

import numpy as np
import pandas as pd
from fastapi import HTTPException
from src.backend import main
from src.backend.schemas import NetworkLogRecord
class PredictionTests(unittest.TestCase):
    def setUp(self):
        example = NetworkLogRecord.model_config["json_schema_extra"]["example"]
        self.record = NetworkLogRecord(**example)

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
            with patch.object(main.joblib, "load", side_effect=[new_model, FileNotFoundError("missing")]):
                with self.assertRaises(RuntimeError):
                    main.load_artifacts()
            self.assertIsNone(main.model)
            self.assertIsNone(main.encoder)
            self.assertIsNone(main.model_columns)
