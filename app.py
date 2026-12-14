"""RecoveryGuard dashboard — host-side static analysis for QNX SLM."""
import io
import json
from pathlib import Path
import xml.etree.ElementTree as ET

import networkx as nx
import plotly.graph_objects as go
import streamlit as st

from engine.slm_parser import SLMParser
from engine.graph_engine import GraphEngine
from engine.failure_engine import FailureEngine
from engine.contract_engine import ContractEngine
from engine.diff_engine import DiffEngine
from engine.ranking_engine import RankingEngine
from engine.explanation_engine import explain_failure
from engine.recommendation_engine import review_findings, explore_changes

ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"
COLORS = {
    "COMPONENT": "#38BDF8",
    "FAILED_RESTART": "#F87171",
    "FAILED_NO_RECOVERY": "#F87171",
    "CASCADE_RESTART": "#FB923C",
    "POTENTIAL_FUNCTIONAL_RISK": "#FACC15",
    "NO_MODELED_IMPACT": "#64748B",
}
EDGE_COLORS = {"session": "#38BDF8", "stateless": "#A78BFA", "unspecified": "#94A3B8"}
MODEL_NOTE = (
    "Static, single-component failure model. Restart is the assumed global repair policy. "
    "Potential functional risk is inferred from declared dependencies, not measured at runtime. "
    "Results are not safety certification or proof of availability."
)


def load_graph(data):
    graph_engine = GraphEngine(SLMParser(io.BytesIO(data)).parse())
    return graph_engine, graph_engine.build()


def load_contracts(data):
    document = json.loads(data)
    if not isinstance(document, dict) or "contracts" not in document:
        raise ValueError('Expected a JSON object containing a "contracts" array.')
    return document["contracts"]


def graph_figure(graph, statuses=None):
    statuses = statuses or {}
    positions = {}
    for level, generation in enumerate(nx.topological_generations(graph)):
        ordered = sorted(generation)
        for i, name in enumerate(ordered):
            positions[name] = (level * 2.5, (len(ordered) - 1) / 2 - i)
    fig = go.Figure()
    for state, color in EDGE_COLORS.items():
        edges = [(a, b) for a, b, d in graph.edges(data=True) if d["state"] == state]
        if not edges:
            continue
        xs, ys = [], []
        for a, b in edges:
            x0, y0 = positions[a]
            x1, y1 = positions[b]
            xs.extend([x0, x1, None]); ys.extend([y0, y1, None])
            fig.add_annotation(x=x1, y=y1, ax=x0, ay=y0, xref="x", yref="y", axref="x", ayref="y",
                               text="", showarrow=True, arrowhead=3, arrowsize=1.2, arrowwidth=1.6,
                               arrowcolor=color, standoff=15, startstandoff=15)
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", name=state,
                                 line=dict(color=color, width=2, dash="solid" if state == "session" else "dot"),
                                 hoverinfo="skip"))
    for status, color in COLORS.items():
        nodes = [n for n in sorted(graph.nodes) if statuses.get(n, "COMPONENT") == status]
        if not nodes:
            continue
        fig.add_trace(go.Scatter(
            x=[positions[n][0] for n in nodes], y=[positions[n][1] for n in nodes],
            mode="markers+text", name=status.replace("_", " ").title(),
            text=["<br>".join(n.split("_")) if len(n) <= 28 else n[:25] + "…" for n in nodes], textposition="bottom center",
            textfont=dict(size=12, color="#E2E8F0"),
            customdata=[[n, str(graph.nodes[n].get("repair_policy", "unknown"))] for n in nodes],
            hovertemplate="%{customdata[0]}<br>Repair: %{customdata[1]}<extra></extra>",
            marker=dict(size=25, color=color, line=dict(color="#E2E8F0", width=1)),
        ))
    max_x = max(x for x, y in positions.values())
    min_y = min(y for x, y in positions.values())
    max_y = max(y for x, y in positions.values())
    fig.update_layout(template="plotly_dark", height=min(1000, max(390, int((max_y-min_y+1)*110))),
                      margin=dict(l=30, r=30, t=55, b=35),
                      paper_bgcolor="#111C2E", plot_bgcolor="#111C2E",
                      font=dict(color="#CBD5E1", size=12),
                      xaxis=dict(visible=False, range=[-1, max_x+1]),
                      yaxis=dict(visible=False, range=[min_y-0.85, max_y+0.7]),
                      legend=dict(orientation="h", y=1.08, x=0), hovermode="closest")
    return fig


def show_graph(graph, statuses=None, key="graph"):
    st.plotly_chart(graph_figure(graph, statuses), use_container_width=True, key=key)
    st.caption("Arrows point from prerequisites to dependent services. Blue: session. Purple: stateless.")


def safe_analysis(func):
    try:
        return func()
    except (ValueError, NotImplementedError, KeyError, TypeError) as error:
        return {"status": "UNKNOWN", "reason": str(error)}


def explained_failure(failure, component):
    result = failure.simulate_failure(component)
    result["explanations"] = explain_failure(failure.graph, result)
    return result


def download_json(data, filename, label="Download JSON report"):
    st.download_button(label, json.dumps(data, indent=2, ensure_ascii=False), filename, "application/json")


def show_rows(rows, empty="No records."):
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info(empty)


def main():
    st.set_page_config(page_title="RecoveryGuard | QNX", page_icon="🛡️", layout="wide")
    st.markdown("""<style>
    [data-testid="stAppViewContainer"] { background: #0B1220; }
    [data-testid="stSidebar"] { border-right: 1px solid #23334A; }
    [data-testid="stMetric"] { background: #111C2E; border: 1px solid #26364C; border-radius: 12px; padding: 12px 14px; }
    [data-testid="stMetricLabel"] { color: #A9BBD1; }
    [data-testid="stMetricLabel"] p { white-space: normal; overflow-wrap: anywhere; }
    [data-testid="stMetricValue"] { color: #E6F2FF; font-size: clamp(1.25rem, 2.2vw, 2rem); }
    [data-testid="stExpander"] { border: 1px solid #26364C; border-radius: 10px; }
    h1 { letter-spacing: -0.035em; }
    .rg-eyebrow { color: #38BDF8; letter-spacing: .14em; font-size: .75rem; font-weight: 700; margin-bottom: .25rem; }
    </style>""", unsafe_allow_html=True)
    st.sidebar.title("RECOVERYGUARD")
    st.sidebar.caption("QNX 8.0 / SLM analysis • MVP v0.6")
    source = st.sidebar.radio("Configuration source", ["AUV demo", "Upload files"])
    if source == "AUV demo":
        baseline_bytes = (EXAMPLES / "underwater_system.xml").read_bytes()
        candidate_bytes = (EXAMPLES / "underwater_system_v2.xml").read_bytes()
        contract_bytes = (EXAMPLES / "recovery_contracts.json").read_bytes()
        baseline_name, candidate_name = "AUV baseline", "AUV candidate"
    else:
        baseline = st.sidebar.file_uploader("Baseline SLM XML", type=["xml"], key="baseline", help="Supported: direct SLM components with command, depend and repair. No modules, external entities or launch flags.")
        candidate = st.sidebar.file_uploader("Candidate SLM XML (optional)", type=["xml"], key="candidate")
        contract_file = st.sidebar.file_uploader("Recovery contracts JSON (optional)", type=["json"], key="contracts")
        if baseline is None:
            st.title("RecoveryGuard")
            st.info("Upload a baseline SLM XML file to begin, or select the AUV demo.")
            return
        baseline_bytes = baseline.getvalue()
        candidate_bytes = candidate.getvalue() if candidate else None
        contract_bytes = contract_file.getvalue() if contract_file else None
        baseline_name, candidate_name = baseline.name, candidate.name if candidate else None

    try:
        graph_engine, graph = load_graph(baseline_bytes)
    except (ET.ParseError, ValueError, KeyError, TypeError) as error:
        st.error(f"Baseline configuration error: {error}")
        return
    candidate_graph, contracts = None, None
    if candidate_bytes is not None:
        try:
            _, candidate_graph = load_graph(candidate_bytes)
        except (ET.ParseError, ValueError, KeyError, TypeError) as error:
            st.sidebar.error(f"Candidate: {error}")
    if contract_bytes is not None:
        try:
            contracts = load_contracts(contract_bytes)
            ContractEngine(FailureEngine(graph)).validate_contracts(contracts)
        except (ValueError, KeyError, TypeError) as error:
            st.sidebar.error(f"Contracts: {error}")
            contracts = None

    failure = FailureEngine(graph)
    contract_engine = ContractEngine(failure)
    ranking_engine = RankingEngine(graph)
    page = st.sidebar.radio("Workspace", ["System Overview", "Dependency Explorer", "Failure Simulator",
                          "Recovery Contracts", "Architecture Comparison", "Criticality Ranking", "Engineering Review", "Report Export"])
    st.sidebar.divider()
    st.sidebar.caption("HOST-SIDE STATIC ANALYSIS\n\nNo QNX runtime connection required for this model.")
    st.markdown('<div class="rg-eyebrow">RECOVERYGUARD / QNX SLM WORKBENCH</div>', unsafe_allow_html=True)
    st.title(page)
    descriptions = {
        "System Overview": "Inspect the architecture and its recovery contract coverage.",
        "Dependency Explorer": "Trace direct and transitive service dependencies.",
        "Failure Simulator": "Model the lifecycle and functional impact of a single failure.",
        "Recovery Contracts": "Check declared engineering requirements against the model.",
        "Architecture Comparison": "Compare recovery behavior before and after an architecture change.",
        "Criticality Ranking": "Prioritize components by modeled structural failure reach.",
        "Engineering Review": "Review violations and evaluate hypothetical architecture changes.",
        "Report Export": "Export reproducible analysis evidence as JSON.",
    }
    st.caption(descriptions[page])
    st.caption(f"Active configuration: {baseline_name}")
    with st.expander("Model scope and assumptions — static analysis, not runtime validation"):
        st.write(MODEL_NOTE)
    if any(d["state"] == "unspecified" for _, _, d in graph.edges(data=True)):
        st.warning("Some dependency states are unspecified. Restart propagation may be UNKNOWN; specify session or stateless explicitly for this model.")

    if page == "System Overview":
        summary = graph_engine.get_summary()
        a, b, c, d = st.columns(4)
        a.metric("Components", summary["components"])
        b.metric("Dependencies", summary["dependencies"])
        c.metric("Root services", len(summary["root_components"]))
        d.metric("Graph validation", "DAG")
        show_graph(graph, key="overview")
        st.subheader("Dependency-consistent startup order")
        st.write(" → ".join(summary["startup_order"]))
        if contracts is not None:
            result = contract_engine.evaluate_all(contracts)["summary"]
            st.subheader("Recovery contract coverage")
            a, b, c, d = st.columns(4)
            a.metric("Checks", result["total_checks"]); b.metric("Passed", result["passed"])
            c.metric("Failed", result["failed"]); d.metric("Unknown", result["unknown"])

    elif page == "Dependency Explorer":
        show_graph(graph, key="explorer")
        component = st.selectbox("Inspect component", sorted(graph.nodes))
        a, b = st.columns(2)
        a.markdown("**Direct prerequisites**\n\n" + (", ".join(graph_engine.get_direct_dependencies(component)) or "None"))
        a.markdown("**All prerequisites**\n\n" + (", ".join(graph_engine.get_all_dependencies(component)) or "None"))
        b.markdown("**Direct dependents**\n\n" + (", ".join(graph_engine.get_direct_dependents(component)) or "None"))
        b.markdown("**All dependents**\n\n" + (", ".join(graph_engine.get_all_dependents(component)) or "None"))
        st.json(dict(graph.nodes[component]))
        show_rows([{"prerequisite": a, "dependent": b, "state": d["state"]} for a,b,d in graph.edges(data=True)])

    elif page == "Failure Simulator":
        nodes = sorted(graph.nodes)
        component = st.selectbox("Inject a modeled component failure", nodes,
                                 index=nodes.index("sensor_service") if "sensor_service" in nodes else 0)
        result = safe_analysis(lambda: explained_failure(failure, component))
        if result.get("status") == "UNKNOWN":
            st.warning(result["reason"])
            return
        a,b,c,d = st.columns(4)
        a.metric("System impact", f'{result["impact_percentage"]:g}%')
        b.metric("Restart impact", f'{result["restart_percentage"]:g}%')
        c.metric("At-risk services", result["functional_risk_count"])
        d.metric("No modeled impact", len(result["unaffected_components"]))
        show_graph(graph, result["component_status"], key="failure")
        show_rows([{"component": n, "status": s} for n,s in result["component_status"].items()])
        st.subheader("Why is this component affected?")
        explanations = {row["component"]: row for row in result["explanations"]}
        targets = sorted(explanations)
        default_target = "telemetry_service" if "telemetry_service" in targets else component
        target = st.selectbox("Inspect an impact explanation", targets,
                              index=targets.index(default_target), key="explanation_target")
        row = explanations[target]
        st.caption(row["status"].replace("_", " ").title())
        st.code(row["path_text"], language=None)
        st.write(row["reason"])
        if row["first_non_session_edge"]:
            edge = row["first_non_session_edge"]
            st.info(f"First non-session edge on this witness: {edge['source']} → {edge['target']} ({edge['state']})")
        with st.expander("All dependency witnesses"):
            show_rows([{"component": r["component"], "status": r["status"], "path": r["path_text"]} for r in result["explanations"]])
        a,b = st.columns(2)
        a.markdown("**Modeled shutdown order**\n\n" + (" → ".join(result["shutdown_order"]) or "None"))
        b.markdown("**Modeled recovery order**\n\n" + (" → ".join(result["recovery_order"]) or "None"))
        download_json(result, "failure_report.json")

    elif page == "Recovery Contracts":
        if contracts is None:
            st.warning("Load a valid recovery contracts JSON file to evaluate requirements.")
            return
        result = contract_engine.evaluate_all(contracts)
        s = result["summary"]
        a,b,c,d = st.columns(4)
        a.metric("Pass rate", f'{s["pass_rate"]:g}%'); b.metric("Passed", s["passed"])
        c.metric("Failed", s["failed"]); d.metric("Unknown", s["unknown"])
        if s["overall_status"] == "FAIL": st.error("Model contains contract violations.")
        elif s["overall_status"] == "UNKNOWN": st.warning("Some checks could not be evaluated.")
        else: st.success("All evaluated model contracts passed.")
        selection = st.multiselect("Filter status", ["PASS", "FAIL", "UNKNOWN"], default=["PASS", "FAIL", "UNKNOWN"])
        show_rows([{
            "Status": r["status"], "Contract": r["contract_id"], "Scenario": r["scenario"],
            "Expected": str(r.get("expected")), "Actual": str(r.get("actual")),
            "Description": r["description"], "Reason": r.get("reason", "")
        } for r in result["results"] if r["status"] in selection])
        download_json(result, "contract_report.json")

    elif page == "Architecture Comparison":
        if candidate_graph is None:
            st.warning("Load a valid candidate XML file to compare architectures.")
            return
        st.caption(f"Baseline: {baseline_name} | Candidate: {candidate_name}")
        engine = DiffEngine(graph, candidate_graph)
        result = engine.compare()
        columns = st.columns(5)
        for col, (name, count) in zip(columns, result["scenario_summary"].items()):
            col.metric(name.replace("_", " ").title(), count)
        layout = st.radio("Graph layout", ["Stacked", "Side by side"], horizontal=True)
        a, b = st.columns(2) if layout == "Side by side" else (st.container(), st.container())
        with a:
            st.subheader("Baseline")
            show_graph(graph, key="before")
        with b:
            st.subheader("Candidate")
            show_graph(candidate_graph, key="after")
        st.subheader("Structural changes")
        structure = result["structure"]
        changed = structure["changed_dependencies"]
        if changed:
            show_rows([{"Prerequisite": r["source"], "Dependent": r["target"], "Before": r["before"], "After": r["after"]} for r in changed])
        else:
            st.caption("No dependency state changes.")
        with st.expander("All structural changes (raw data)"):
            st.json(structure, expanded=False)
        rows = [{"scenario": r["scenario"], "classification": r["classification"],
                 "restart before (%)": r.get("metrics", {}).get("restart_percentage", {}).get("before"),
                 "restart after (%)": r.get("metrics", {}).get("restart_percentage", {}).get("after"),
                 "newly at risk": ", ".join(r.get("newly_at_risk", [])), "reason": r.get("reason", "")}
                for r in result["scenarios"]]
        show_rows(rows)
        scenarios = [r for r in result["scenarios"] if "metrics" in r]
        if scenarios:
            chosen = st.selectbox("Inspect scenario", [r["scenario"] for r in scenarios],
                                  index=next((i for i,r in enumerate(scenarios) if r["scenario"]=="sensor_service"),0))
            r = next(r for r in scenarios if r["scenario"] == chosen)
            m = r["metrics"]
            a, b, c = st.columns(3)
            a.metric("Restart impact", f'{m["restart_percentage"]["after"]:g}%', f'{m["restart_percentage"]["delta"]:+g} pp', delta_color="off")
            b.metric("At-risk services", m["functional_risk_count"]["after"], m["functional_risk_count"]["delta"], delta_color="off")
            c.metric("System impact", f'{m["impact_percentage"]["after"]:g}%', f'{m["impact_percentage"]["delta"]:+g} pp', delta_color="off")
            if r["classification"] == "TRADE_OFF":
                st.warning("Trade-off: one or more modeled metrics improve while others worsen. Review the affected services and contracts before changing the configuration.")
            a, b = st.columns(2) if layout == "Side by side" else (st.container(), st.container())
            with a:
                st.subheader("Baseline failure")
                show_graph(graph, engine.baseline_engine.simulate_failure(chosen)["component_status"], key="failure_before")
            with b:
                st.subheader("Candidate failure")
                show_graph(candidate_graph, engine.candidate_engine.simulate_failure(chosen)["component_status"], key="failure_after")
            show_rows([{"metric": name, **values} for name,values in r["metrics"].items()])
        if contracts is not None:
            st.subheader("Contract comparison")
            comparison = safe_analysis(lambda: engine.compare_contracts(contracts))
            result["contracts"] = comparison
            if comparison.get("status") == "UNKNOWN":
                st.warning(comparison["reason"])
            else:
                a,b = st.columns(2)
                a.metric("Baseline pass rate", f'{comparison["baseline_summary"]["pass_rate"]:g}%')
                b.metric("Candidate pass rate", f'{comparison["candidate_summary"]["pass_rate"]:g}%')
                show_rows(comparison["transitions"], "No contract status changes.")
        download_json(result, "architecture_diff.json")

    elif page == "Engineering Review":
        if contracts is None:
            st.warning("Load valid recovery contracts to review violations.")
            return
        baseline_report = contract_engine.evaluate_all(contracts)
        findings = review_findings(baseline_report)
        st.subheader("Evidence-based review findings")
        a, b, c = st.columns(3)
        a.metric("Checks", baseline_report["summary"]["total_checks"])
        b.metric("Violations", baseline_report["summary"]["failed"])
        c.metric("Unknown", baseline_report["summary"]["unknown"])
        if not findings:
            st.success("No failed or unknown checks in this model.")
        for finding in findings:
            with st.expander(f"{finding['status']} | {finding['contract_id']} | {finding['scenario']}", expanded=True):
                st.markdown(f"**{finding['title']}**")
                st.write(finding['action'])
                st.caption(f"Expected: {finding['expected']} | Actual: {finding['actual']}")
                if finding['reason']:
                    st.write(finding['reason'])
        st.subheader("Single-edge what-if experiments")
        st.caption("Tests hypothetical session/stateless changes on copies of the graph. No configuration is edited. Newly modeled risks and contract regressions are shown explicitly.")
        limit = st.slider("Maximum experiments", 1, 20, 20)
        result = explore_changes(
            graph, baseline_report,
            lambda g: ContractEngine(FailureEngine(g)).evaluate_all(contracts),
            lambda g, n: FailureEngine(g).simulate_failure(n), limit=limit)
        st.caption(f"Evaluated {result['evaluated']} of {result['eligible']} eligible edges.")
        st.info(result['note'])
        if result['errors']:
            st.warning("Some experiments could not be evaluated.")
            show_rows(result['errors'])
        if not result['candidates']:
            st.info("No tested single-edge change fixed a failed check. This is not proof that no solution exists.")
        for i, item in enumerate(result['candidates']):
            with st.expander(f"{item['source']} → {item['target']} | {item['before']} → {item['after']}", expanded=(i == 0)):
                a, b, c = st.columns(3)
                a.metric("Fixed checks", len(item['fixed_checks']))
                b.metric("Regressions", len(item['regressions']))
                c.metric("New risk pairs", len(item['new_functional_risks']))
                st.write("Fixed checks")
                show_rows(item['fixed_checks'])
                st.write("New contract failures")
                show_rows(item['regressions'], "None in evaluated checks.")
                st.write("New potential functional risks (scenario/component pairs)")
                show_rows(item['new_functional_risks'], "None detected in comparable scenarios.")
                if item['lost_check_coverage'] or item['unknown_risk_scenarios']:
                    st.warning("Incomplete analysis coverage; do not interpret as a safe change.")
                    st.json({'lost_check_coverage': item['lost_check_coverage'], 'unknown_risk_scenarios': item['unknown_risk_scenarios']})
                st.caption("Review required — not an automatic repair or a runtime safety claim.")
        download_json({'model_scope': MODEL_NOTE, 'findings': findings, 'experiments': result}, "engineering_review.json")

    elif page == "Criticality Ranking":
        result = ranking_engine.rank_components()
        st.caption(f'Analyzed {result["analyzed_components"]} of {result["total_components"]} components. Ranking reflects structural reach, not safety criticality.')
        rows = result["ranking"]
        show_rows([{"Rank": r["rank"], "Component": r["component"], "Impact (%)": r["impact_percentage"], "Restart (%)": r["restart_percentage"], "Affected": r["affected_count"], "At risk": r["functional_risk_count"]} for r in rows])
        if rows:
            fig = go.Figure(go.Bar(y=[r["component"] for r in rows], x=[r["impact_percentage"] for r in rows], orientation="h", marker_color="#38BDF8", text=[f'{r["impact_percentage"]:g}%' for r in rows], textposition="outside", cliponaxis=False))
            fig.update_layout(template="plotly_dark", xaxis_title="Modeled system impact (%)", xaxis_range=[0,110], yaxis_autorange="reversed", paper_bgcolor="#111C2E", plot_bgcolor="#111C2E", height=min(1100, max(350, 42*len(rows)+100)), margin=dict(l=20,r=45,t=30,b=40))
            st.plotly_chart(fig, use_container_width=True)
        if result["unknown_components"]:
            st.warning("Some components could not be analyzed.")
            show_rows(result["unknown_components"])
        download_json(result, "criticality_report.json")

    else:
        report = {"tool": "RecoveryGuard", "baseline": baseline_name, "candidate": candidate_name,
                  "model_scope": MODEL_NOTE, "system": graph_engine.get_summary(),
                  "components": {n: dict(graph.nodes[n]) for n in graph.nodes},
                  "dependencies": [{"source": a, "target": b, **d} for a,b,d in graph.edges(data=True)],
                  "failures": {n: safe_analysis(lambda n=n: explained_failure(failure, n)) for n in sorted(graph.nodes)},
                  "ranking": ranking_engine.rank_components()}
        if contracts is not None:
            report["contracts"] = contract_engine.evaluate_all(contracts)
        if candidate_graph is not None:
            engine = DiffEngine(graph, candidate_graph)
            report["comparison"] = engine.compare()
            if contracts is not None:
                report["comparison"]["contracts"] = safe_analysis(lambda: engine.compare_contracts(contracts))
        st.subheader("Consolidated engineering report")
        st.write("Includes all supported failure scenarios, architecture data, ranking, and available contract/comparison results.")
        download_json(report, "recoveryguard_report.json", "Download complete engineering report")
        st.json(report, expanded=False)


if __name__ == "__main__":
    main()
