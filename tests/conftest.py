import pytest

from rsi_framework.layer1_research.spec import StrategySpec


@pytest.fixture
def spec():
    return StrategySpec(
        name="Bid test", market="SYN-A", parameters={"execution": "baseline"},
        data_split={"research": [0, 360], "replay": [360, 600]},
        fee_per_contract=0.02, slippage_per_contract=0.01,
    )
