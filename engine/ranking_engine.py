import json

from engine.slm_parser import SLMParser
from engine.graph_engine import GraphEngine
from engine.failure_engine import FailureEngine


class RankingEngine:

    def __init__(self, graph):
        self.graph = graph
        self.failure_engine = FailureEngine(graph)

    def rank_components(self):

        ranking = []
        unknown = []

        for component in sorted(self.graph.nodes):

            try:
                result = self.failure_engine.simulate_failure(component)

            except (ValueError, NotImplementedError) as error:
                unknown.append({
                    "component": component,
                    "reason": str(error)
                })
                continue

            ranking.append({
                "component": component,
                "affected_count": result["affected_count"],
                "restart_count": result["restart_count"],
                "functional_risk_count": result["functional_risk_count"],
                "impact_percentage": result["impact_percentage"],
                "restart_percentage": result["restart_percentage"],
                "direct_dependents": self.graph.out_degree(component)
            })

        ranking.sort(
            key=lambda item: (
                -item["affected_count"],
                -item["restart_count"],
                -item["direct_dependents"],
                item["component"]
            )
        )

        previous_score = None
        current_rank = 0

        for index, item in enumerate(ranking, start=1):

            score = (
                item["affected_count"],
                item["restart_count"],
                item["direct_dependents"]
            )

            if score != previous_score:
                current_rank = index

            item["rank"] = current_rank
            previous_score = score

        return {
            "ranking": ranking,
            "unknown_components": unknown,
            "analyzed_components": len(ranking),
            "total_components": self.graph.number_of_nodes()
        }


if __name__ == "__main__":

    graph = GraphEngine(
        SLMParser(
            "examples/underwater_system.xml"
        ).parse()
    ).build()

    engine = RankingEngine(graph)

    result = engine.rank_components()

    print("\n===== RECOVERYGUARD CRITICALITY RANKING =====\n")
    print(json.dumps(result, indent=4))