import json
import math

from engine.slm_parser import SLMParser
from engine.graph_engine import GraphEngine
from engine.failure_engine import FailureEngine


class ContractEngine:

    TARGET_TYPES = {
        "must_restart",
        "must_not_restart",
        "no_functional_risk"
    }

    THRESHOLD_TYPES = {
        "max_restart_percentage",
        "max_impact_percentage"
    }

    def __init__(self, failure_engine):

        self.failure_engine = failure_engine
        self.graph = failure_engine.graph

    def load_contracts(self, file_path):

        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        contracts = data["contracts"]

        self.validate_contracts(contracts)

        return contracts

    def validate_contracts(self, contracts):

        if not isinstance(contracts, list):
            raise ValueError("Contracts must be a list.")

        if not contracts:
            raise ValueError("No contracts provided.")

        used_ids = set()

        for contract in contracts:

            if not isinstance(contract, dict):
                raise ValueError("Invalid contract format.")

            required_fields = {
                "id",
                "description",
                "scenario",
                "type"
            }

            if not required_fields.issubset(contract):
                raise ValueError("Missing contract fields.")

            contract_id = contract["id"]
            contract_type = contract["type"]
            scenario = contract["scenario"]

            if contract_id in used_ids:
                raise ValueError(
                    f"Duplicate contract ID: {contract_id}"
                )

            used_ids.add(contract_id)

            if scenario != "*" and scenario not in self.graph:
                raise ValueError(
                    f"Unknown scenario: {scenario}"
                )

            if contract_type in self.TARGET_TYPES:

                if contract.get("target") not in self.graph:
                    raise ValueError(
                        f"Invalid target in {contract_id}"
                    )

            elif contract_type in self.THRESHOLD_TYPES:

                threshold = contract.get("threshold")

                if (
                    isinstance(threshold, bool)
                    or not isinstance(threshold, (int, float))
                    or not math.isfinite(threshold)
                    or not 0 <= threshold <= 100
                ):
                    raise ValueError(
                        f"Invalid threshold in {contract_id}"
                    )

            else:
                raise ValueError(
                    f"Unsupported contract type: "
                    f"{contract_type}"
                )

        return True

    def evaluate_contract(self, contract, scenario, simulation):

        contract_type = contract["type"]
        target = contract.get("target")
        threshold = contract.get("threshold")

        restart_components = simulation["restart_components"]
        functional_risks = simulation["functional_risk_components"]

        if contract_type == "must_restart":

            actual = target in restart_components
            expected = True

        elif contract_type == "must_not_restart":

            actual = target in restart_components
            expected = False

        elif contract_type == "no_functional_risk":

            actual = (
                target in functional_risks
                or target == scenario
                or target in restart_components
            )

            expected = False

        elif contract_type == "max_restart_percentage":

            actual = (
                simulation["restart_count"]
                / simulation["total_components"]
                * 100
            )

            expected = threshold

        elif contract_type == "max_impact_percentage":

            actual = (
                simulation["affected_count"]
                / simulation["total_components"]
                * 100
            )

            expected = threshold

        if contract_type in self.THRESHOLD_TYPES:

            passed = actual <= expected

        else:

            passed = actual == expected

        return {
            "contract_id": contract["id"],
            "description": contract["description"],
            "scenario": scenario,
            "type": contract_type,
            "target": target,
            "expected": expected,
            "actual": actual,
            "status": "PASS" if passed else "FAIL"
        }

    def evaluate_all(self, contracts):

        self.validate_contracts(contracts)

        results = []
        simulation_cache = {}

        for contract in contracts:

            if contract["scenario"] == "*":

                scenarios = sorted(self.graph.nodes)

            else:

                scenarios = [contract["scenario"]]

            for scenario in scenarios:

                try:

                    if scenario not in simulation_cache:

                        simulation_cache[scenario] = (
                            self.failure_engine
                            .simulate_failure(scenario)
                        )

                    result = self.evaluate_contract(
                        contract,
                        scenario,
                        simulation_cache[scenario]
                    )

                except (ValueError, NotImplementedError) as error:

                    result = {
                        "contract_id": contract["id"],
                        "description": contract["description"],
                        "scenario": scenario,
                        "type": contract["type"],
                        "target": contract.get("target"),
                        "expected": contract.get("threshold"),
                        "actual": None,
                        "status": "UNKNOWN",
                        "reason": str(error)
                    }

                results.append(result)

        return {
            "summary": self.generate_summary(results),
            "results": results
        }

    def generate_summary(self, results):

        passed = sum(
            result["status"] == "PASS"
            for result in results
        )

        failed = sum(
            result["status"] == "FAIL"
            for result in results
        )

        unknown = sum(
            result["status"] == "UNKNOWN"
            for result in results
        )

        total = len(results)

        if failed:
            overall_status = "FAIL"

        elif unknown:
            overall_status = "UNKNOWN"

        else:
            overall_status = "PASS"

        return {
            "total_checks": total,
            "passed": passed,
            "failed": failed,
            "unknown": unknown,
            "pass_rate": round(
                passed / total * 100, 2
            ) if total else 0,
            "overall_status": overall_status
        }


if __name__ == "__main__":

    components = SLMParser(
        "examples/underwater_system.xml"
    ).parse()

    graph = GraphEngine(components).build()

    failure_engine = FailureEngine(graph)

    contract_engine = ContractEngine(failure_engine)

    contracts = contract_engine.load_contracts(
        "examples/recovery_contracts.json"
    )

    report = contract_engine.evaluate_all(contracts)

    print("\n===== RECOVERYGUARD CONTRACT ENGINE =====\n")

    print(json.dumps(report, indent=4))