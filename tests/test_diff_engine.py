import pytest

from engine.slm_parser import SLMParser
from engine.graph_engine import GraphEngine
from engine.failure_engine import FailureEngine
from engine.contract_engine import ContractEngine
from engine.diff_engine import DiffEngine


@pytest.fixture
def engine():

    baseline = GraphEngine(
        SLMParser(
            "examples/underwater_system.xml"
        ).parse()
    ).build()

    candidate = GraphEngine(
        SLMParser(
            "examples/underwater_system_v2.xml"
        ).parse()
    ).build()

    return DiffEngine(baseline, candidate)


def test_dependency_change(engine):

    result = engine.compare_structure()

    assert len(result["changed_dependencies"]) == 1

    change = result["changed_dependencies"][0]

    assert change["source"] == "navigation_service"
    assert change["target"] == "mission_controller"
    assert change["before"] == "session"
    assert change["after"] == "stateless"


def test_sensor_tradeoff(engine):

    result = engine.compare_scenario("sensor_service")

    assert result["classification"] == "TRADE_OFF"
    assert result["metrics"]["restart_percentage"]["before"] == 80
    assert result["metrics"]["restart_percentage"]["after"] == 40

    assert result["newly_at_risk"] == [
        "mission_controller",
        "motor_controller"
    ]


def test_unchanged_scenario(engine):

    result = engine.compare_scenario("telemetry_service")

    assert result["classification"] == "UNCHANGED"


def test_contract_improvement(engine):

    contracts = ContractEngine(
        FailureEngine(engine.baseline)
    ).load_contracts(
        "examples/recovery_contracts.json"
    )

    result = engine.compare_contracts(contracts)

    assert result["baseline_summary"]["passed"] == 6
    assert result["candidate_summary"]["passed"] == 7

    assert len(result["improvements"]) == 1
    assert len(result["regressions"]) == 0