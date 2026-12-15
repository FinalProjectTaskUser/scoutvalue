"""Unit tests for pure helper functions (no artifacts needed)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml.entity_resolution import normalize_name
from ml.explain import secant_scale
from ml.features import FeatureBuilder, GroupMedianImputer, transformed_to_feature


def test_normalize_name():
    assert normalize_name("Kylian Mbappé Lottin") == "kylian mbappe lottin"
    assert normalize_name("Martin Ødegaard") == "martin odegaard"
    assert normalize_name(None) == ""


@pytest.mark.parametrize("zb,zp", [(13.0, 15.0), (15.0, 13.0), (14.0, 14.0)])
def test_secant_scale_is_exact_and_positive(zb, zp):
    k = secant_scale(zb, zp)
    assert k > 0
    if zb != zp:
        assert np.isclose(np.expm1(zb) + k * (zp - zb), np.expm1(zp))


def test_feature_builder_partial_input():
    fb = FeatureBuilder(variant="stats_only", league_strength_map={"GB1": 10.0})
    X = pd.DataFrame([{"age": 20, "position": "Attack", "minutes": 900, "goals": 5, "league_id": "GB1"}])
    out = fb.transform(X)
    assert out.loc[0, "goals_per90"] == pytest.approx(0.5)
    assert out.loc[0, "league_strength"] == 10.0
    assert out.loc[0, "foot"] == "unknown"
    assert list(out.columns) == list(fb.get_feature_names_out())


def test_goalkeeper_fc_outfield_zero():
    fb = FeatureBuilder(variant="stats_only")
    X = pd.DataFrame([{"age": 25, "position": "Goalkeeper", "minutes": 900, "fc_overall": 80}])
    out = fb.transform(X)
    assert out.loc[0, "fc_shooting"] == 0 and out.loc[0, "fc_matched"] == 1


def test_group_median_imputer():
    X = pd.DataFrame({"position": ["A", "A", "B", "B"], "x": [1.0, 3.0, 10.0, np.nan]})
    imp = GroupMedianImputer(columns=["x"]).fit(X)
    assert imp.transform(X).loc[3, "x"] == 10.0


def test_transformed_to_feature():
    assert transformed_to_feature("num__age") == "age"
    assert transformed_to_feature("cat__sub_position_Centre-Back") == "sub_position"
    assert transformed_to_feature("cat__position_Attack") == "position"
    assert transformed_to_feature("cat__foot_left") == "foot"


def test_text_files_are_read_and_written_as_utf8():
    """Windows regression: artifacts contain Georgian text (feature_list.json labels), and the
    default encoding on Windows is cp1252.  Every read_text/write_text/open in ml/ and backend/
    must therefore pass an explicit encoding (otherwise the API silently starts without model)."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    pattern = re.compile(r"\.(read_text|write_text)\(|(?<![\w.])open\(")
    offenders = []
    for path in [*root.glob("ml/*.py"), *root.glob("backend/app/**/*.py"), *root.glob("backend/scripts/*.py")]:
        for no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if pattern.search(line) and "encoding" not in line and '"utf-8"' not in line and "rb" not in line:
                offenders.append(f"{path.relative_to(root)}:{no}: {line.strip()}")
    assert offenders == []
