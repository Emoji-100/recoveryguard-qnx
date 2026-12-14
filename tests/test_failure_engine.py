import pytest
import networkx as nx

from engine.slm_parser import SLMParser
from engine.graph_engine import GraphEngine
from engine.failure_engine import FailureEngine


@pytest.fixture
def failure_engine():

    components = SLMParser(
        "examples/underwater_system.xml"
    ).parse()

    graph = GraphEngine(components).build()

    return FailureEngine(graph)


def test_sensor_failure(failure_engine):

    result = failure_engine.simulate_failure(
        "sensor_service"
    )

    assert result["affected_count"] == 5
    assert result["restart_count"] == 4
    assert result["functional_risk_count"] == 1

    assert result["impact_percentage"] == 100.0
    assert result["restart_percentage"] == 80.0


def test_navigation_failure(failure_engine):

    result = failure_engine.simulate_failure(
        "navigation_service"
    )

    assert result["affected_count"] == 3
    assert result["restart_count"] == 3
    assert result["impact_percentage"] == 60.0


def test_stateless_dependency(failure_engine):

    result = failure_engine.simulate_failure(
        "sensor_service"
    )

    assert "telemetry_service" not in (
        result["restart_components"]
    )

    assert "telemetry_service" in (
        result["functional_risk_components"]
    )


def test_isolated_failure(failure_engine):

    result = failure_engine.simulate_failure(
        "telemetry_service"
    )

    assert result["affected_count"] == 1
    assert result["restart_count"] == 1


def test_invalid_component(failure_engine):

    with pytest.raises(ValueError):

        failure_engine.simulate_failure(
            "nonexistent_component"
        )


def test_recovery_order(failure_engine):

    result = failure_engine.simulate_failure(
        "sensor_service"
    )

    assert result["recovery_order"] == [
        "sensor_service",
        "navigation_service",
        "mission_controller",
        "motor_controller"
    ]


def test_stateless_barrier():

    graph = nx.DiGraph()

    for node in ["A", "B", "C"]:
        graph.add_node(node, repair_policy="restart")

    graph.add_edge("A", "B", state="stateless")
    graph.add_edge("B", "C", state="session")

    result = FailureEngine(graph).simulate_failure("A")

    assert result["restart_components"] == ["A"]

    assert result["functional_risk_components"] == [
        "B", "C"
    ]


def test_no_recovery_policy(failure_engine):

    failure_engine.graph.nodes[
        "sensor_service"
    ]["repair_policy"] = "none"

    result = failure_engine.simulate_failure(
        "sensor_service"
    )

    assert result["restart_count"] == 0
    assert result["affected_count"] == 5