"""Deterministic engineering review and bounded, non-mutating what-if analysis."""
import networkx as nx

GUIDANCE = {
    'must_restart': ('Review lifecycle coupling', 'Check whether the dependent must recreate its session or reopen resources after the prerequisite recovers. Test a session dependency only if this matches the actual service contract.'),
    'must_not_restart': ('Review restart isolation', 'Investigate which session dependencies propagate restart. Before considering stateless coupling, verify reconnection, stale-data handling and safe fallback.'),
    'max_restart_percentage': ('Review cascading restarts', 'Investigate session chains and recovery boundaries. Reducing restart scope may leave running services with invalid state; validate their recovery behavior.'),
    'max_impact_percentage': ('Review structural coupling', 'Review shared prerequisites and possible independent fallback or redundancy. Changing only dependency state does not remove structural reach in this model.'),
    'no_functional_risk': ('Review functional resilience', 'Validate data freshness, reconnection, safe fallback and service availability. A lifecycle setting alone cannot establish functional safety.'),
}
RESTART_TYPES = {'must_restart', 'must_not_restart', 'max_restart_percentage'}


def review_findings(report):
    findings = []
    for row in report['results']:
        if row['status'] == 'PASS':
            continue
        if row['status'] == 'UNKNOWN':
            title, action = ('Resolve analysis uncertainty', 'Resolve the unsupported configuration or missing model input before making a recovery decision.')
        else:
            title, action = GUIDANCE.get(row['type'], ('Review requirement', 'Inspect the model evidence and validate the requirement with the system owner.'))
        findings.append({'contract_id': row['contract_id'], 'scenario': row['scenario'],
                         'status': row['status'], 'title': title, 'action': action,
                         'target': row.get('target'), 'expected': row.get('expected'),
                         'actual': row.get('actual'), 'reason': row.get('reason')})
    return findings


def _statuses(report):
    return {(r['contract_id'], r['scenario']): r['status'] for r in report['results']}


def _key(key):
    return {'contract_id': key[0], 'scenario': key[1]}


def explore_changes(graph, baseline_report, evaluate, simulate, limit=20):
    """Evaluate single edge-state flips. Callbacks accept an independent graph.

    Each retained candidate fixes at least one failed check. All configured
    checks and all single-component risk scenarios are compared. No XML is
    modified and no candidate is certified or automatically applied.
    """
    if not 1 <= limit <= 20:
        raise ValueError('Candidate limit must be between 1 and 20.')
    if len(graph) > 100 or graph.number_of_edges() > 300:
        return {'candidates': [], 'evaluated': 0, 'eligible': 0, 'errors': [],
                'note': 'What-if analysis is limited to 100 components and 300 dependencies.'}
    before = _statuses(baseline_report)
    relevant = set()
    for row in baseline_report['results']:
        if row['status'] != 'FAIL' or row['type'] not in RESTART_TYPES:
            continue
        source = row['scenario']
        if source not in graph:
            continue
        reach = nx.descendants(graph, source) | {source}
        target = row.get('target')
        if target in graph and row['type'] != 'max_restart_percentage':
            reach &= nx.ancestors(graph, target) | {target}
        for a, b, data in graph.edges(data=True):
            if a in reach and b in reach and data.get('state') in {'session', 'stateless'}:
                relevant.add((a, b))
    edges = sorted(relevant)
    if not edges:
        return {'candidates': [], 'evaluated': 0, 'eligible': 0, 'errors': [],
                'note': 'No applicable single-edge lifecycle experiments for the failing checks.'}
    def risk_snapshot(g):
        risks, unknown = {}, []
        for node in sorted(g):
            try:
                risks[node] = set(simulate(g, node)['functional_risk_components'])
            except (ValueError, NotImplementedError, KeyError, TypeError, RecursionError):
                unknown.append(node)
        return risks, unknown
    old_risks, old_unknown = risk_snapshot(graph)
    candidates, errors = [], []
    for a, b in edges[:limit]:
        old_state = graph.edges[a, b]['state']
        new_state = 'stateless' if old_state == 'session' else 'session'
        candidate = graph.copy()
        candidate.edges[a, b]['state'] = new_state
        try:
            report = evaluate(candidate)
            after = _statuses(report)
            fixed = [k for k in before if before[k] == 'FAIL' and after.get(k) == 'PASS']
            if not fixed:
                continue
            regressions = [k for k in before if before[k] == 'PASS' and after.get(k) == 'FAIL']
            lost_coverage = [k for k in before if before[k] != 'UNKNOWN' and after.get(k) not in {'PASS', 'FAIL'}]
            new_risks, new_unknown = risk_snapshot(candidate)
            added = [{'scenario': n, 'component': t} for n in sorted(old_risks.keys() & new_risks.keys())
                     for t in sorted(new_risks[n] - old_risks[n])]
            candidates.append({'source': a, 'target': b, 'before': old_state, 'after': new_state,
                               'fixed_checks': [_key(k) for k in sorted(fixed)],
                               'regressions': [_key(k) for k in sorted(regressions)],
                               'lost_check_coverage': [_key(k) for k in sorted(lost_coverage)],
                               'new_functional_risks': added,
                               'unknown_risk_scenarios': sorted(set(old_unknown) | set(new_unknown)),
                               'summary': report['summary'],
                               'review_required': True})
        except (ValueError, NotImplementedError, KeyError, TypeError, RecursionError) as error:
            errors.append({'source': a, 'target': b, 'reason': str(error)})
    candidates.sort(key=lambda r: (len(r['regressions']) + len(r['lost_check_coverage']),
                                   len(r['unknown_risk_scenarios']), len(r['new_functional_risks']),
                                   -len(r['fixed_checks']), r['source'], r['target']))
    return {'candidates': candidates, 'evaluated': min(len(edges), limit), 'eligible': len(edges),
            'errors': errors, 'note': 'Single-edge experiments only. All candidates require engineering and runtime review; order is a review heuristic, not a safety score.'}
