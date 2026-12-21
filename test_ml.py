import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock

import pandas as pd
from src.ml.train import evaluate_model


class EvaluationTests(unittest.TestCase):
    def test_single_class_keeps_binary_report(self):
        model = Mock()
        model.predict.return_value = [0, 0]
        output = io.StringIO()
        with redirect_stdout(output):
            evaluate_model(model, pd.DataFrame({"feature": [1, 2]}), pd.Series([0, 0]))
        self.assertIn("actual normal", output.getvalue())
        self.assertIn("actual attack", output.getvalue())
