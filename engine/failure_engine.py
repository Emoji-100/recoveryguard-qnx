import networkx as nx

from engine.slm_parser import SLMParser
from engine.graph_engine import GraphEngine


class FailureEngine:

    def __init__(self, graph, default_repair="restart"):

        self.graph = graph
        self.default_repair = default_repair

        if default_repair not in {"restart", "none", "stop"}:
            raise ValueError("Invalid default repair policy.")

    def get_repair_policy(self, component):

        policy = self.graph.nodes[component]["repair_policy"]

        if policy in {"default", "unspecified"}:
            return self.default_repair

        return policy

    def simulate_failure(self, failed_component):

        if failed_component not in self.graph:
            raise ValueError(
                f"Unknown component: {failed_component}"
            )

        repair_policy = self.get_repair_policy(
            failed_component
        )

        if repair_policy not in {"restart", "none"}:
            raise NotImplementedError(
                f"Unsupported repair policy: {repair_policy}"
            )

        restart_set = set()

        # All structurally dependent components
        all_dependents = nx.descendants(
            self.graph,
            failed_component
        )

        # Determine lifecycle impact
        if repair_policy == "restart":

            restart_set.add(failed_component)

            self._propagate_restart(
                failed_component,
                restart_set
            )

        # Determine potential functional impact
        functional_risk = all_dependents - restart_set

        affected = (
            restart_set
            | functional_risk
            | {failed_component}
        )

        unaffected = set(self.graph.nodes) - affected

        # Calculate dependency-consistent recovery order
        startup_order = list(
            nx.lexicographical_topological_sort(
                self.graph
            )
        )

        recovery_order = [
            component
            for component in startup_order
            if component in restart_set
        ]

        shutdown_order = [
            component
            for component in reversed(recovery_order)
            if component != failed_component
        ]

        total_components = self.graph.number_of_nodes()

        impact_percentage = round(
            len(affected) / total_components * 100,
            2
        )

        restart_percentage = round(
            len(restart_set) / total_components * 100,
            2
        )

        return {
            "failed_component": failed_component,
            "repair_policy": repair_policy,

            "restart_components": sorted(restart_set),

            "functional_risk_components": sorted(
                functional_risk
            ),

            "unaffected_components": sorted(unaffected),

            "affected_components": sorted(affected),

            "shutdown_order": shutdown_order,
            "recovery_order": recovery_order,

            "total_components": total_components,

            "affected_count": len(affected),
            "restart_count": len(restart_set),
            "functional_risk_count": len(functional_risk),

            "impact_percentage": impact_percentage,
            "restart_percentage": restart_percentage,

            "component_status": self._generate_status(
                failed_component,
                restart_set,
                functional_risk,
                unaffected
            )
        }

    def _propagate_restart(self, component, restart_set):

        for dependent in self.graph.successors(component):

            dependency_state = self.graph.edges[
                component,
                dependent
            ]["state"]

            if dependency_state == "unspecified":
                raise ValueError(
                    f"Unspecified dependency state: "
                    f"{component} -> {dependent}"
                )

            if dependency_state == "session":

                if dependent not in restart_set:

                    restart_set.add(dependent)

                    self._propagate_restart(
                        dependent,
                        restart_set
                    )

    def _generate_status(
        self,
        failed_component,
        restart_set,
        functional_risk,
        unaffected
    ):

        statuses = {}

        for component in sorted(self.graph.nodes):

            if component == failed_component:

                if component in restart_set:
                    statuses[component] = "FAILED_RESTART"

                else:
                    statuses[component] = "FAILED_NO_RECOVERY"

            elif component in restart_set:

                statuses[component] = "CASCADE_RESTART"

            elif component in functional_risk:

                statuses[component] = "POTENTIAL_FUNCTIONAL_RISK"

            elif component in unaffected:

                statuses[component] = "NO_MODELED_IMPACT"

        return statuses


if __name__ == "__main__":

    import json
    import sys

    parser = SLMParser(
        "examples/underwater_system.xml"
    )

    components = parser.parse()

    graph_engine = GraphEngine(components)

    graph = graph_engine.build()

    failure_engine = FailureEngine(graph)

    failed_component = (
        sys.argv[1]
        if len(sys.argv) > 1
        else "sensor_service"
    )

    result = failure_engine.simulate_failure(
        failed_component
    )

    print("\n===== RECOVERYGUARD FAILURE ENGINE =====\n")

    print(json.dumps(result, indent=4))