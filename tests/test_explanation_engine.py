import networkx as nx
import pytest

from engine.explanation_engine import explain_failure


def graph_with(edges):
    graph = nx.DiGraph()
    for a, b, state in edges:
        graph.add_edge(a, b, state=state)
    graph.add_node('isolated')
    return graph


def report(policy='restart', **statuses):
    return {'failed_component': 'A', 'repair_policy': policy, 'component_status': statuses}


def by_name(graph, result):
    return {row['component']: row for row in explain_failure(graph, result)}


def test_session_chain():
    g = graph_with([('A','B','session'), ('B','C','session')])
    rows = by_name(g, report(A='FAILED_RESTART', C='CASCADE_RESTART'))
    assert rows['C']['path'] == ['A','B','C']
    assert [e['state'] for e in rows['C']['edges']] == ['session','session']


def test_stateless_barrier():
    g = graph_with([('A','B','session'), ('B','C','stateless'), ('C','D','session')])
    rows = by_name(g, report(D='POTENTIAL_FUNCTIONAL_RISK'))
    assert rows['D']['first_non_session_edge'] == {'source':'B','target':'C','state':'stateless'}
    assert rows['D']['path'] == ['A','B','C','D']


def test_alternate_session_path_wins():
    g = graph_with([('A','C','stateless'), ('A','B','session'), ('B','C','session')])
    rows = by_name(g, report(C='CASCADE_RESTART'))
    assert rows['C']['path'] == ['A','B','C']


def test_no_recovery_policy():
    g = graph_with([('A','B','session')])
    rows = by_name(g, report('none', A='FAILED_NO_RECOVERY', B='POTENTIAL_FUNCTIONAL_RISK'))
    assert rows['B']['first_non_session_edge'] is None
    assert 'disabled' in rows['B']['reason']


def test_isolated_component():
    g = graph_with([('A','B','session')])
    rows = by_name(g, report(isolated='NO_MODELED_IMPACT'))
    assert rows['isolated']['path'] == []


def test_inconsistent_restart_is_rejected():
    g = graph_with([('A','B','stateless')])
    with pytest.raises(ValueError):
        explain_failure(g, report(B='CASCADE_RESTART'))


def test_witness_is_deterministic():
    g = graph_with([('A','C','session'), ('A','B','session'), ('C','D','session'), ('B','D','session')])
    rows = by_name(g, report(D='CASCADE_RESTART'))
    assert rows['D']['path'] == ['A','B','D']
