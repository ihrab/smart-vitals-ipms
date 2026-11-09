"""R1: risk group from conditions and history."""
import pytest

from src.risk import risk_group


def test_risk_groups():
    assert risk_group([]) == "Low"
    assert risk_group(["hypertension"]) == "Low"
    assert risk_group(["diabetes"]) == "Medium"
    assert risk_group(["hypertension", "arrhythmia"]) == "Medium"
    assert risk_group(["copd"]) == "High"
    assert risk_group(["hypertension", "diabetes", "arrhythmia"]) == "High"
    assert risk_group(["hypertension"], recent_admission=True) == "High"


def test_unknown_condition_is_refused():
    with pytest.raises(ValueError):
        risk_group(["flu"])
