import pytest

from engine.slm_parser import SLMParser
from engine.graph_engine import GraphEngine
from engine.failure_engine import FailureEngine
from engine.contract_engine import ContractEngine


@pytest.fixture
def engine():

    components = SLMParser(
        "examples/underwater_system.xml"
    ).parse()

    graph = GraphEngine(components).build()

    return ContractEngine(
        FailureEngine(graph)
    )


def test_contract_summary(engine):

    contracts = engine.load_contracts(
        "examples/recovery_contracts.json"
    )

    report = engine.evaluate_all(contracts)

    assert report["summary"]["total_checks"] == 8
    assert report["summary"]["passed"] == 6
    assert report["summary"]["failed"] == 2
    assert report["summary"]["unknown"] == 0
    assert report["summary"]["pass_rate"] == 75.0
    assert report["summary"]["overall_status"] == "FAIL"


def test_must_restart(engine):

    contract = {
        "id": "TEST-001",
        "description": "Motor must restart.",
        "scenario": "mission_controller",
        "type": "must_restart",
        "target": "motor_controller"
    }

    result = engine.evaluate_all([contract])

    assert result["results"][0]["status"] == "PASS"


def test_restart_threshold_violation(engine):

    contract = {
        "id": "TEST-002",
        "description": "Maximum restart impact is 60%.",
        "scenario": "sensor_service",
        "type": "max_restart_percentage",
        "threshold": 60
    }

    result = engine.evaluate_all([contract])

    assert result["results"][0]["actual"] == 80
    assert result["results"][0]["status"] == "FAIL"


def test_wildcard_scenario(engine):

    contract = {
        "id": "TEST-003",
        "description": "Analyze every component.",
        "scenario": "*",
        "type": "max_impact_percentage",
        "threshold": 100
    }

    result = engine.evaluate_all([contract])

    assert result["summary"]["total_checks"] == 5
    assert result["summary"]["passed"] == 5


def test_invalid_target(engine):

    contract = {
        "id": "TEST-004",
        "description": "Invalid component.",
        "scenario": "sensor_service",
        "type": "must_restart",
        "target": "nonexistent_component"
    }

    with pytest.raises(ValueError):

        engine.evaluate_all([contract])


def test_unknown_result(engine):

    engine.graph.nodes[
        "sensor_service"
    ]["repair_policy"] = "stop"

    contract = {
        "id": "TEST-005",
        "description": "Check unsupported recovery behavior.",
        "scenario": "sensor_service",
        "type": "max_restart_percentage",
        "threshold": 60
    }

    result = engine.evaluate_all([contract])

    assert result["summary"]["unknown"] == 1
    assert result["summary"]["overall_status"] == "UNKNOWN"