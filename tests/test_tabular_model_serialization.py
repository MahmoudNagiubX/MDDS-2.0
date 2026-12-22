"""Small synthetic CatBoost tests; these do not use the prepared patient datasets."""

import numpy as np
import pandas as pd
import pytest

catboost = pytest.importorskip("catboost")

from catboost import CatBoostClassifier, Pool


def test_catboost_categorical_schema_survives_model_save_and_reload(tmp_path):
    features = pd.DataFrame(
        {
            "age_years": [22, 29, 35, 43, 51, 58, 66, 74],
            "sex": ["F", "M"] * 4,
            "systolic": [108, 116, 122, 130, 138, 146, 154, 162],
        }
    )
    labels = np.asarray([0, 0, 0, 0, 1, 1, 1, 1])
    feature_order = list(features.columns)
    model = CatBoostClassifier(
        iterations=5,
        depth=2,
        random_seed=42,
        thread_count=1,
        verbose=False,
        allow_writing_files=False,
    )
    model.fit(Pool(features, labels, cat_features=["sex"], feature_names=feature_order))

    model_path = tmp_path / "synthetic_model.cbm"
    model.save_model(str(model_path))
    loaded = CatBoostClassifier()
    loaded.load_model(str(model_path))

    prediction_input = pd.DataFrame(
        {"age_years": [40], "sex": ["F"], "systolic": [128]}, columns=feature_order
    )
    probabilities = loaded.predict_proba(
        Pool(prediction_input, cat_features=["sex"], feature_names=feature_order)
    )

    assert list(loaded.feature_names_) == feature_order
    assert np.asarray(probabilities).shape == (1, 2)
    assert np.isfinite(probabilities).all()
    assert float(np.asarray(probabilities).sum()) == pytest.approx(1.0)
