import numpy as np
import pandas as pd
import pytest

from model_training.data_utils import (
    assign_three_way_splits,
    binary_mask_values,
    make_duplicate_group_ids,
    map_brisc_class,
    prepare_cardiovascular,
    prepare_diabetes,
    prepare_kidney,
)


def test_cardiovascular_cleaning_derives_units_and_drops_invalid_measurements():
    source = pd.DataFrame(
        [
            [1, 14610, 2, 180, 81.0, 120, 80, 1, 1, 0, 0, 1, 1],
            [2, 14610, 1, 170, 70.0, -10, 70, 1, 1, 0, 0, 1, 0],
            [3, 14610, 1, 170, 70.0, 110, 120, 1, 1, 0, 0, 1, 0],
        ],
        columns=[
            "id", "age", "gender", "height", "weight", "ap_hi", "ap_lo",
            "cholesterol", "gluc", "smoke", "alco", "active", "cardio",
        ],
    )

    cleaned, audit = prepare_cardiovascular(source)

    assert len(cleaned) == 1
    row = cleaned.iloc[0]
    assert row["sample_id"] == "1"
    assert row["age_years"] == pytest.approx(40.0)
    assert row["bmi"] == pytest.approx(25.0)
    assert row["pulse_pressure"] == 40
    assert "id" not in cleaned.columns
    assert "age" not in cleaned.columns
    assert audit["removed_rows"] == 2
    assert set(cleaned["cardio"]) == {1}


def test_diabetes_keeps_target_semantics_and_excludes_record_id():
    source = pd.DataFrame(
        {
            "ID": [101, 102],
            "HighBP": [0, 1],
            "BMI": [24, 33],
            "Age": [5, 9],
            "Diabetes_binary": [0, 1],
        }
    )

    cleaned, audit = prepare_diabetes(source)

    assert cleaned["sample_id"].tolist() == ["101", "102"]
    assert cleaned["target"].tolist() == [0, 1]
    assert "ID" not in cleaned.columns
    assert "Diabetes_binary" not in cleaned.columns
    assert audit["removed_rows"] == 0


def test_diabetes_rejects_unknown_source_age_group_without_rewriting_target():
    source = pd.DataFrame(
        {
            "ID": [101, 102],
            "HighBP": [0, 1],
            "BMI": [24, 33],
            "Age": [5, 14],
            "Diabetes_binary": [0, 1],
        }
    )

    cleaned, audit = prepare_diabetes(source)

    assert cleaned["sample_id"].tolist() == ["101"]
    assert cleaned["target"].tolist() == [0]
    assert audit["invalid_category_or_range_rows"] == 1


def test_kidney_normalizes_missing_categories_without_turning_zero_into_missing():
    source = pd.DataFrame(
        {
            "age": [48, 50],
            "bp": [80, "?"],
            "sg": ["1.020", "\t1.015"],
            "al": [0, "?"],
            "su": [0, 0],
            "rbc": ["normal", "abnormal"],
            "pc": ["normal", "normal"],
            "pcc": ["notpresent", "notpresent"],
            "ba": ["notpresent", "notpresent"],
            "bgr": [121, 110],
            "bu": [36, 40],
            "sc": [1.2, 0],
            "sod": [135, 140],
            "pot": [4.5, 4.5],
            "hemo": [15, 14],
            "pcv": [44, 40],
            "wc": [7800, 8000],
            "rc": [5.2, 5.0],
            "htn": ["yes", "no"],
            "dm": ["yes", "no"],
            "cad": ["no", "no"],
            "appet": ["good", "good"],
            "pe": ["no", "no"],
            "ane": ["no", "no"],
            "class": ["ckd", "notckd"],
        }
    )

    cleaned, audit = prepare_kidney(source)

    assert cleaned.loc[0, "target"] == "ckd"
    assert cleaned.loc[1, "target"] == "notckd"
    assert pd.isna(cleaned.loc[1, "bp"])
    assert cleaned.loc[0, "al"] == "0"
    assert cleaned.loc[1, "sc"] == 0
    assert audit["missing_by_feature"]["bp"] == 1


def test_kidney_accepts_current_uci_count_column_names():
    source = pd.DataFrame(
        {
            "age": [48], "bp": [80], "sg": [1.02], "al": [0], "su": [0],
            "rbc": ["normal"], "pc": ["normal"], "pcc": ["notpresent"],
            "ba": ["notpresent"], "bgr": [121], "bu": [36], "sc": [1.2],
            "sod": [135], "pot": [4.5], "hemo": [15.4], "pcv": [44],
            "wbcc": [7800], "rbcc": [5.2], "htn": ["yes"], "dm": ["yes"],
            "cad": ["no"], "appet": ["good"], "pe": ["no"], "ane": ["no"],
            "class": ["ckd"],
        }
    )

    cleaned, _ = prepare_kidney(source)

    assert cleaned.loc[0, "wc"] == 7800
    assert cleaned.loc[0, "rc"] == pytest.approx(5.2)
    assert cleaned.loc[0, "source_row_number"] == "1"


def test_duplicate_grouping_ignores_target_so_conflicting_labels_stay_together():
    frame = pd.DataFrame(
        {"feature": [1, 1, 2], "target": [0, 1, 0]}
    )
    groups = make_duplicate_group_ids(frame, ["feature"])

    assert groups.iloc[0] == groups.iloc[1]
    assert groups.iloc[1] != groups.iloc[2]


def test_three_way_split_is_reproducible_and_group_disjoint():
    frame = pd.DataFrame(
        {
            "feature": np.arange(200),
            "target": np.tile([0, 1], 100),
        }
    )
    frame.loc[1, "feature"] = frame.loc[0, "feature"]
    frame["group_id"] = make_duplicate_group_ids(frame, ["feature"])

    first = assign_three_way_splits(frame, "target", "group_id", seed=42)
    second = assign_three_way_splits(frame, "target", "group_id", seed=42)

    assert first.equals(second)
    groups_by_split = {
        name: set(frame.loc[first == name, "group_id"])
        for name in ("train", "validation", "test")
    }
    assert groups_by_split["train"].isdisjoint(groups_by_split["validation"])
    assert groups_by_split["train"].isdisjoint(groups_by_split["test"])
    assert groups_by_split["validation"].isdisjoint(groups_by_split["test"])
    assert set(first) == {"train", "validation", "test"}


def test_brisc_label_map_and_mask_are_explicitly_binary():
    assert map_brisc_class("Glioma") == ("glioma", 0)
    assert map_brisc_class("no_tumor") == ("no_tumor", 2)
    with pytest.raises(ValueError):
        map_brisc_class("unknown")

    result = binary_mask_values(np.array([[0, 255], [1, 0]], dtype=np.uint8))
    assert result.tolist() == [[0, 1], [0, 0]]
    assert set(np.unique(result)) == {0, 1}

    antialiased = binary_mask_values(np.array([[0, 32], [128, 255]], dtype=np.uint8))
    assert antialiased.tolist() == [[0, 0], [1, 1]]

    with pytest.raises(ValueError):
        binary_mask_values(np.array([[-1, 0], [1, 255]], dtype=np.int16))
