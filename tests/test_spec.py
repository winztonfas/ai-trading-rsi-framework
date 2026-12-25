import hashlib
import json
from dataclasses import FrozenInstanceError, replace

import pytest


def test_root_is_frozen_and_nested_data_is_detached(spec):
    original = {"layers": [{"size": 1}]}
    locked = spec.revise(parameters=original)
    original["layers"][0]["size"] = 50
    assert locked.parameters["layers"][0]["size"] == 1
    with pytest.raises(FrozenInstanceError):
        locked.name = "other"
    with pytest.raises(TypeError):
        locked.parameters["layers"][0]["size"] = 2
    with pytest.raises(TypeError):
        locked.data_split["replay"][0] = 0
    assert locked.verify_hash()


def test_canonical_json_and_lineage(spec):
    data = dict(
        name="Bid test", market="SYN-A", parameters={"execution": "baseline"},
        data_split={"replay": [360, 600], "research": [0, 360]},
        fee_per_contract=0.02, slippage_per_contract=0.01, version=1, parent_hash=None,
    )
    encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    assert spec.content_hash == hashlib.sha256(encoded).hexdigest()
    child = spec.revise(fee_per_contract=0.03)
    grandchild = child.revise(slippage_per_contract=0.05)
    assert (spec.version, child.version, grandchild.version) == (1, 2, 3)
    assert child.parent_hash == spec.content_hash
    assert grandchild.parent_hash == child.content_hash
    assert len({s.content_hash for s in (spec, child, grandchild)}) == 3
    assert child.content_hash != spec.revise(fee_per_contract=0.04).content_hash
    assert spec.verify_hash() and child.verify_hash() and grandchild.verify_hash()


def test_tamper_detection_and_lineage_protection(spec):
    with pytest.raises(ValueError):
        replace(spec, market="SYN-B")
    with pytest.raises(ValueError):
        spec.revise(version=5)
    object.__setattr__(spec, "fee_per_contract", 0.0)
    assert not spec.verify_hash()
    with pytest.raises(ValueError):
        spec.revise(name="Retry")


@pytest.mark.parametrize("change", [
    {"parameters": {"x": {1, 2}}}, {"parameters": {2: 3}},
    {"data_split": {}}, {"fee_per_contract": -1}, {"slippage_per_contract": float("nan")},
])
def test_invalid_spec_inputs(spec, change):
    with pytest.raises((ValueError, TypeError)):
        spec.revise(**change)
