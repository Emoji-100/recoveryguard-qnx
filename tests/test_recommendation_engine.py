import networkx as nx
import pytest
from engine.recommendation_engine import review_findings, explore_changes


def graph():
    g = nx.DiGraph()
    g.add_edge('A', 'B', state='session')
    return g


def report(status='FAIL', kind='max_restart_percentage'):
    return {'summary': {'overall_status': status}, 'results': [
        {'contract_id': 'REQ-1', 'scenario': 'A', 'type': kind, 'status': status,
         'actual': 100, 'expected': 50}]}


def evaluate(g):
    return report('PASS' if g.edges['A', 'B']['state'] == 'stateless' else 'FAIL')


def simulate(g, n):
    return {'functional_risk_components': ['B'] if n == 'A' and g.edges['A', 'B']['state'] == 'stateless' else []}


def test_pass_not_flagged():
    assert review_findings(report('PASS')) == []


def test_failure_guidance():
    assert review_findings(report())[0]['title'] == 'Review cascading restarts'


def test_unknown_guidance():
    assert review_findings(report('UNKNOWN'))[0]['title'] == 'Resolve analysis uncertainty'


def test_counterfactual_no_mutation():
    g = graph()
    result = explore_changes(g, report(), evaluate, simulate)
    assert result['evaluated'] == 1
    assert result['candidates'][0]['fixed_checks'] == [{'contract_id':'REQ-1','scenario':'A'}]
    assert g.edges['A', 'B']['state'] == 'session'


def test_new_risk_disclosed():
    result = explore_changes(graph(), report(), evaluate, simulate)['candidates'][0]
    assert result['new_functional_risks'] == [{'scenario':'A','component':'B'}]
    assert result['review_required'] is True


def test_regression_disclosed():
    before = report()
    before['results'].append({'contract_id':'REQ-2','scenario':'A','type':'must_restart','status':'PASS'})
    def evaluator(g):
        after = evaluate(g)
        after['results'].append({'contract_id':'REQ-2','scenario':'A','type':'must_restart','status':'FAIL'})
        return after
    result = explore_changes(graph(), before, evaluator, simulate)['candidates'][0]
    assert result['regressions'] == [{'contract_id':'REQ-2','scenario':'A'}]


def test_no_candidate_for_structural_only():
    result = explore_changes(graph(), report(kind='max_impact_percentage'), evaluate, simulate)
    assert result['evaluated'] == 0 and result['candidates'] == []


def test_unknown_risk_disclosed():
    def uncertain(g, n):
        if n == 'A':
            raise NotImplementedError('unsupported')
        return simulate(g, n)
    result = explore_changes(graph(), report(), evaluate, uncertain)['candidates'][0]
    assert result['unknown_risk_scenarios'] == ['A']
