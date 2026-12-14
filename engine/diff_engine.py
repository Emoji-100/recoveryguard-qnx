import json

from engine.slm_parser import SLMParser
from engine.graph_engine import GraphEngine
from engine.failure_engine import FailureEngine
from engine.contract_engine import ContractEngine


class DiffEngine:

    def __init__(self, baseline_graph, candidate_graph):

        self.baseline = baseline_graph
        self.candidate = candidate_graph

        self.baseline_engine = FailureEngine(
            baseline_graph
        )

        self.candidate_engine = FailureEngine(
            candidate_graph
        )

    def compare_structure(self):

        old_nodes = set(self.baseline.nodes)
        new_nodes = set(self.candidate.nodes)

        old_edges = set(self.baseline.edges)
        new_edges = set(self.candidate.edges)

        changed_dependencies = []
        changed_components = []

        for source, target in sorted(old_edges & new_edges):

            old_state = self.baseline.edges[
                source, target
            ]["state"]

            new_state = self.candidate.edges[
                source, target
            ]["state"]

            if old_state != new_state:

                changed_dependencies.append({
                    "source": source,
                    "target": target,
                    "before": old_state,
                    "after": new_state
                })

        for component in sorted(old_nodes & new_nodes):

            for attribute in [
                "command",
                "repair_policy",
                "backoff"
            ]:

                old_value = self.baseline.nodes[
                    component
                ].get(attribute)

                new_value = self.candidate.nodes[
                    component
                ].get(attribute)

                if old_value != new_value:

                    changed_components.append({
                        "component": component,
                        "attribute": attribute,
                        "before": old_value,
                        "after": new_value
                    })

        return {
            "added_components": sorted(new_nodes - old_nodes),
            "removed_components": sorted(old_nodes - new_nodes),

            "added_dependencies": sorted(new_edges - old_edges),
            "removed_dependencies": sorted(old_edges - new_edges),

            "changed_dependencies": changed_dependencies,
            "changed_components": changed_components
        }

    def compare_scenario(self, component):

        try:

            before = self.baseline_engine.simulate_failure(
                component
            )

            after = self.candidate_engine.simulate_failure(
                component
            )

        except (ValueError, NotImplementedError) as error:

            return {
                "scenario": component,
                "classification": "UNKNOWN",
                "reason": str(error)
            }

        metrics = [
            "restart_count",
            "functional_risk_count",
            "affected_count",
            "restart_percentage",
            "impact_percentage"
        ]

        changes = {}

        for metric in metrics:

            changes[metric] = {
                "before": before[metric],
                "after": after[metric],
                "delta": round(
                    after[metric] - before[metric], 2
                )
            }

        improved = any(
            value["delta"] < 0
            for value in changes.values()
        )

        worsened = any(
            value["delta"] > 0
            for value in changes.values()
        )

        if improved and worsened:
            classification = "TRADE_OFF"

        elif improved:
            classification = "IMPROVEMENT"

        elif worsened:
            classification = "REGRESSION"

        else:
            classification = "UNCHANGED"

        newly_at_risk = (
            set(after["functional_risk_components"])
            - set(before["functional_risk_components"])
        )

        removed_restart = (
            set(before["restart_components"])
            - set(after["restart_components"])
        )

        added_restart = (
            set(after["restart_components"])
            - set(before["restart_components"])
        )

        resolved_risk = (
            set(before["functional_risk_components"])
            - set(after["functional_risk_components"])
        )

        return {
            "scenario": component,
            "classification": classification,
            "metrics": changes,

            "newly_at_risk": sorted(newly_at_risk),
            "resolved_risk": sorted(resolved_risk),

            "removed_restart": sorted(removed_restart),
            "added_restart": sorted(added_restart)
        }

    def compare_contracts(self, contracts):

        baseline_contract_engine = ContractEngine(
            self.baseline_engine
        )

        candidate_contract_engine = ContractEngine(
            self.candidate_engine
        )

        before = baseline_contract_engine.evaluate_all(
            contracts
        )

        after = candidate_contract_engine.evaluate_all(
            contracts
        )

        before_map = {
            (item["contract_id"], item["scenario"]): item
            for item in before["results"]
        }

        after_map = {
            (item["contract_id"], item["scenario"]): item
            for item in after["results"]
        }

        transitions = []

        for key in sorted(set(before_map) | set(after_map)):

            old_status = before_map.get(
                key, {}
            ).get("status", "NOT_EVALUATED")

            new_status = after_map.get(
                key, {}
            ).get("status", "NOT_EVALUATED")

            if old_status != new_status:

                transitions.append({
                    "contract_id": key[0],
                    "scenario": key[1],
                    "before": old_status,
                    "after": new_status
                })

        regressions = [
            item for item in transitions
            if item["before"] == "PASS"
            and item["after"] == "FAIL"
        ]

        improvements = [
            item for item in transitions
            if item["before"] == "FAIL"
            and item["after"] == "PASS"
        ]

        return {
            "baseline_summary": before["summary"],
            "candidate_summary": after["summary"],

            "transitions": transitions,
            "regressions": regressions,
            "improvements": improvements
        }

    def compare(self, contracts=None):

        common_components = sorted(
            set(self.baseline.nodes)
            & set(self.candidate.nodes)
        )

        scenarios = [
            self.compare_scenario(component)
            for component in common_components
        ]

        classifications = [
            "IMPROVEMENT",
            "REGRESSION",
            "TRADE_OFF",
            "UNCHANGED",
            "UNKNOWN"
        ]

        summary = {
            classification: sum(
                scenario["classification"] == classification
                for scenario in scenarios
            )
            for classification in classifications
        }

        result = {
            "structure": self.compare_structure(),
            "scenario_summary": summary,
            "scenarios": scenarios
        }

        if contracts is not None:

            result["contracts"] = self.compare_contracts(
                contracts
            )

        return result


if __name__ == "__main__":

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

    contracts = ContractEngine(
        FailureEngine(baseline)
    ).load_contracts(
        "examples/recovery_contracts.json"
    )

    engine = DiffEngine(baseline, candidate)

    result = engine.compare(contracts)

    print("\n===== RECOVERYGUARD DIFF ENGINE =====\n")

    print(json.dumps(result, indent=4))