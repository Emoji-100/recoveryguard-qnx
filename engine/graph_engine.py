import networkx as nx

from engine.slm_parser import SLMParser


class GraphEngine:

    def __init__(self, components):
        self.components = components
        self.graph = nx.DiGraph()

    def build(self):

        self.graph.clear()

        # Create component nodes
        for name, component in self.components.items():

            self.graph.add_node(
                name,
                command=component["command"],
                repair_policy=component["repair_policy"],
                backoff=component["backoff"]
            )

        # Create dependency edges
        for name, component in self.components.items():

            for dependency in component["dependencies"]:

                target = dependency["target"]
                state = dependency["state"]

                if target not in self.components:
                    raise ValueError(
                        f"Missing dependency: "
                        f"{name} depends on {target}"
                    )

                if state not in {
                    "session", "stateless", "unspecified"
                }:
                    raise ValueError(
                        f"Invalid dependency state: {state}"
                    )

                if self.graph.has_edge(target, name):
                    raise ValueError(
                        f"Duplicate dependency: "
                        f"{target} -> {name}"
                    )

                self.graph.add_edge(
                    target,
                    name,
                    state=state
                )

        self.validate()

        return self.graph

    def validate(self):

        if self.graph.number_of_nodes() == 0:
            raise ValueError("No components found.")

        if not nx.is_directed_acyclic_graph(self.graph):

            cycle = nx.find_cycle(self.graph)

            raise ValueError(
                f"Circular dependency detected: {cycle}"
            )

        return True

    def get_direct_dependencies(self, component):

        return sorted(
            self.graph.predecessors(component)
        )

    def get_direct_dependents(self, component):

        return sorted(
            self.graph.successors(component)
        )

    def get_all_dependencies(self, component):

        return sorted(
            nx.ancestors(self.graph, component)
        )

    def get_all_dependents(self, component):

        return sorted(
            nx.descendants(self.graph, component)
        )

    def get_startup_order(self):

        return list(
            nx.lexicographical_topological_sort(self.graph)
        )

    def get_root_components(self):

        return sorted([
            node
            for node in self.graph.nodes
            if self.graph.in_degree(node) == 0
        ])

    def get_leaf_components(self):

        return sorted([
            node
            for node in self.graph.nodes
            if self.graph.out_degree(node) == 0
        ])

    def get_summary(self):

        return {
            "components": self.graph.number_of_nodes(),
            "dependencies": self.graph.number_of_edges(),
            "is_dag": nx.is_directed_acyclic_graph(self.graph),
            "root_components": self.get_root_components(),
            "leaf_components": self.get_leaf_components(),
            "startup_order": self.get_startup_order()
        }


if __name__ == "__main__":

    import json

    parser = SLMParser(
        "examples/underwater_system.xml"
    )

    components = parser.parse()

    engine = GraphEngine(components)

    graph = engine.build()

    print("\n===== RECOVERYGUARD GRAPH ENGINE =====\n")

    print(
        json.dumps(
            engine.get_summary(),
            indent=4
        )
    )

    print("\n===== SENSOR SERVICE ANALYSIS =====\n")

    print(
        "Direct dependents:",
        engine.get_direct_dependents("sensor_service")
    )

    print(
        "All dependents:",
        engine.get_all_dependents("sensor_service")
    )

    print("\n===== DEPENDENCY EDGES =====\n")

    for source, target, data in graph.edges(data=True):

        print(
            f"{source} -> {target}"
            f" [{data['state']}]"
        )