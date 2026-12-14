# RecoveryGuard for QNX 8.0

**Understand the blast radius of a service failure before changing an embedded system's recovery architecture.**

RecoveryGuard is a host-side engineering analysis tool for QNX 8.0 System Launch and Monitor (SLM) configurations. It models restart propagation, checks explicit engineering recovery contracts, and exposes trade-offs between alternative configurations. It combines a Streamlit dashboard with a command-line quality gate, without requiring an AI service or a QNX installation for host-side analysis.

Developed by Emirhan Eken for the QNX Global Hackathon 2026 — Developer Tooling & Host Tools.

## Why RecoveryGuard?

Reducing the number of services restarted after a fault can look like an improvement, but a service that remains running might still depend on unavailable or stale upstream data. RecoveryGuard separates modeled process lifecycle effects from potential functional exposure, so developers can review both before deploying a configuration change.

## Experimental highlights

On December 14, 2026, two controlled sensor-process termination experiments were performed on QNX 8.0 x86_64 in VMware Workstation. Five native C test services were managed by SLM in each experiment.

| Metric | Baseline | Candidate |
|---|---:|---:|
| Predicted restarted processes | 4/5 | 2/5 |
| Observed restarted processes | 4/5 | 2/5 |
| Predicted / observed restart impact | 80% / 80% | 40% / 40% |
| Restart/no-restart prediction matches | 5/5 | 5/5 |
| Potential functional risk count (model only) | 1 | 3 |
| Contract checks passing (model only) | 6/8 | 7/8 |

Changing one dependency from `session` to `stateless` reduced the observed number of restarted processes by 50%, while the static model flagged additional potential functional exposure. All ten binary restart predictions matched the recorded PID observations across these two experiments. These are bounded experimental results, not a general accuracy guarantee or functional safety validation.

The host-side automated test suite also passed **64/64 tests** on Windows. See [runtime validation](validation/README.md) for the experimental procedure, PID records and limitations.

## Quick start

### Requirements

- Python 3 and pip (local test suite run with Python 3.15.2; the included CI workflow targets Python 3.13).
- Streamlit, NetworkX and Plotly for the dashboard; pytest for tests.
- QNX SDP 8.0 and a QNX target are needed only for reproducing the native runtime experiment.

Run the following from the repository root. On Windows CMD:

```cmd
python -m venv .venv
.venv\Scripts\activate
python -m pip install streamlit networkx plotly pytest
python -m streamlit run app.py
```

On Linux/macOS, the analogous host setup is:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install streamlit networkx plotly pytest
python -m streamlit run app.py
```

The dashboard is normally available at `http://localhost:8501`. Windows is the locally tested host; other platforms have not been manually verified here.

### Try the built-in AUV demo

1. Select **AUV demo** under Configuration source.
2. Open **Failure Simulator**, select `sensor_service`, and inspect the restart set and dependency-path explanations.
3. Open **Recovery Contracts** to see six passing checks and two intentional violations.
4. Open **Architecture Comparison** to inspect the candidate configuration. Two scenarios have modeled trade-offs.
5. Open **Engineering Review** to explore hypothetical dependency changes without altering the input configuration.
6. Export the JSON analysis using **Report Export**.

To analyze your own configuration, select **Upload files** and provide a supported SLM XML file. Optionally provide a candidate XML and a recovery-contract JSON file.

### Command-line analysis and CI

```sh
python -m recoveryguard_cli --slm examples/underwater_system.xml --contracts examples/recovery_contracts.json --report reports/ci_report.json
```

The example deliberately violates two recovery checks. Its expected exit code is `1`, not `0`.

| Exit code | Meaning |
|---|---|
| 0 | All evaluated checks pass |
| 1 | One or more checks fail and none are unknown |
| 2 | Uncertainty, invalid input, report error, or no evaluated checks |

Run the test suite with `python -m pytest tests -v`. See [CI usage](CI_USAGE.md) for the GitHub Actions example and how to configure a gate for a real project. The included workflow tests the expected rejection of the intentionally failing demo; it does not automatically enable repository branch protection.

## Architecture

```mermaid
flowchart TD
    A[QNX SLM XML] --> B[Strict subset parser]
    B --> C[Dependency DAG]
    C --> D[Failure propagation]
    D --> E[Path explanations]
    D --> F[Contract evaluation]
    G[Recovery contracts JSON] --> F
    D --> H[Criticality ranking]
    D --> I[Architecture diff and what-if analysis]
    F --> I
    E --> J[Streamlit dashboard and JSON export]
    F --> J
    H --> J
    I --> J
    F --> K[CLI quality gate]
```

| Module | Responsibility |
|---|---|
| `engine/slm_parser.py` | Parses the supported SLM XML subset and rejects unsupported constructs |
| `engine/graph_engine.py` | Builds and validates the dependency DAG |
| `engine/failure_engine.py` | Models single-component failure and restart propagation |
| `engine/explanation_engine.py` | Provides deterministic witness paths |
| `engine/contract_engine.py` | Evaluates recovery contracts as PASS, FAIL or UNKNOWN |
| `engine/diff_engine.py` | Compares configurations and modeled effects |
| `engine/ranking_engine.py` | Ranks components by modeled structural failure reach |
| `engine/recommendation_engine.py` | Generates review findings and bounded what-if experiments |
| `app.py` / `recoveryguard_cli.py` | Dashboard and command-line entry points |

The `examples/` directory contains host-side demo inputs. The `validation/` directory contains the native test source, target-specific XML files, and captured experiment evidence. QNX SDK binaries are not included.

## Supported scope and limitations

- Direct SLM components with `command`, `depend` and `repair` elements; XML namespace `SLM`. Modules, external includes and other unsupported elements are rejected rather than silently ignored. XML input is limited to 2 MiB.
- The model handles individual component failures, explicit `session` and `stateless` edges, and modeled `restart` and `none` repair policies. Unsupported `stop` scenarios or unresolved dependency states can produce UNKNOWN; the dashboard assumes a global restart policy, while the CLI allows an explicit default repair input.
- Recovery contracts support `must_restart`, `must_not_restart`, `max_restart_percentage`, `max_impact_percentage`, and `no_functional_risk` (a conservative modeled condition). A `*` scenario evaluates individual failures of all components.
- Dependency reach is not a measure of failure probability, safety criticality or application-level data validity. Potential functional risk is an inference, not a runtime observation. Topological recovery orders are modeled orders, not timing guarantees.
- No multi-fault scheduling, measured recovery latency, complete SLM semantics, or automatic configuration deployment. Architecture diff evaluates common-component scenarios; contracts must reference valid components. What-if analysis examines bounded single-edge changes, not all possible architectures.
- The two native experiments validate process restart observations for one injected fault in each of two configurations. They do not establish formal correctness, safety certification, or real AUV behavior.

## References

- [QNX 8.0 SLM utility](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/slm.html)
- [QNX 8.0 slmctl utility](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/slmctl.html)
- [QNX 8.0 qcc compiler driver](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/q/qcc.html)

## License

RecoveryGuard's original project files are available under the [MIT License](LICENSE). QNX products and third-party dependencies retain their respective licenses. RecoveryGuard is an independent project, not a QNX-certified safety tool.
