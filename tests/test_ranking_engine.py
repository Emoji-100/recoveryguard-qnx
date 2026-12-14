from engine.slm_parser import SLMParser
from engine.graph_engine import GraphEngine
from engine.ranking_engine import RankingEngine


def create_engine():

    graph = GraphEngine(
        SLMParser(
            "examples/underwater_system.xml"
        ).parse()
    ).build()

    return RankingEngine(graph)


def test_highest_impact_component():

    result = create_engine().rank_components()

    first = result["ranking"][0]

    assert first["component"] == "sensor_service"
    assert first["rank"] == 1
    assert first["impact_percentage"] == 100


def test_ranking_coverage_and_ties():

    result = create_engine().rank_components()

    assert result["analyzed_components"] == 5
    assert result["unknown_components"] == []

    ranks = {
        item["component"]: item["rank"]
        for item in result["ranking"]
    }

    assert ranks["motor_controller"] == 4
    assert ranks["telemetry_service"] == 4