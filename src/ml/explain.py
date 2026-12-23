"""Exact, per-record explanations for the random forest.

Every node of a fitted tree stores the share of training records that were
attacks when they reached it. Following one record from root to leaf gives a
running P(attack), and the change at each split can be credited to the feature
that split tested. Averaged over the forest this decomposes the prediction with
nothing left over:

    risk_score = base_rate + sum(contributions)

This describes how the model reached its number. It is not a causal claim about
the network traffic.
"""
import numpy as np

LEAF = -1


class ForestExplainer:
    def __init__(self, model, encoder, categorical_columns):
        names = list(model.feature_names_in_)
        self.columns = _describe_columns(names, encoder, categorical_columns)
        attack = list(model.classes_).index(1)

        # sklearn rebuilds these arrays on every attribute access, so read them once.
        self._trees = []
        for estimator in model.estimators_:
            tree = estimator.tree_
            counts = tree.value[:, 0, :]
            self._trees.append((
                tree.children_left,
                tree.children_right,
                tree.feature,
                tree.threshold,
                counts[:, attack] / counts.sum(axis=1),
            ))

    def explain(self, row) -> dict:
        """Explains one encoded record, given in the model's column order."""
        # sklearn compares float32 inputs against float64 thresholds; matching
        # that is what keeps these paths identical to predict_proba's.
        x = np.asarray(row, dtype=np.float32)
        contributions = {}
        for column in self.columns:
            contributions.setdefault(column["feature"], 0.0)

        trees = []
        base = risk = 0.0
        for left, right, feature, threshold, p_attack in self._trees:
            node = 0
            path = [float(p_attack[0])]
            splits = []
            while left[node] != LEAF:
                column = int(feature[node])
                goes_left = bool(x[column] <= threshold[node])
                splits.append([column, round(float(threshold[node]), 4), goes_left])
                node = left[node] if goes_left else right[node]
                path.append(float(p_attack[node]))
                contributions[self.columns[column]["feature"]] += path[-1] - path[-2]
            base += path[0]
            risk += path[-1]
            trees.append({"path": [round(p, 4) for p in path], "splits": splits})

        n = len(self._trees)
        ranked = sorted(contributions.items(), key=lambda item: -abs(item[1]))
        return {
            "base_rate": base / n,
            "risk_score": risk / n,
            "contributions": [{"feature": f, "contribution": c / n} for f, c in ranked],
            "columns": self.columns,
            "trees": trees,
        }


def _describe_columns(names, encoder, categorical_columns):
    """Maps each model column to its raw feature, and its category if one-hot."""
    one_hot = {
        f"{feature}_{category}": {"feature": feature, "category": str(category)}
        for feature, categories in zip(categorical_columns, encoder.categories_)
        for category in categories
    }
    return [one_hot.get(name, {"feature": name, "category": None}) for name in names]
