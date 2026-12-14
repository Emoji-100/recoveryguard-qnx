"""Explain the static failure model with deterministic graph witnesses."""
from collections import deque


def _paths(graph, source, session_only=False):
    """One shortest witness per reachable node; sorted neighbors break ties."""
    parents = {source: None}
    pending = deque([source])
    while pending:
        node = pending.popleft()
        for child in sorted(graph.successors(node)):
            if session_only and graph.edges[node, child]['state'] != 'session':
                continue
            if child not in parents:
                parents[child] = node
                pending.append(child)
    return parents


def _path(parents, target):
    if target not in parents:
        return []
    path = [target]
    while parents[path[-1]] is not None:
        path.append(parents[path[-1]])
    return path[::-1]


def explain_failure(graph, result):
    """Return JSON-safe witnesses for the statuses from FailureEngine.

    These are paths in the declared dependency graph, not measured runtime
    events, exhaustive path lists, or proof of functional failure.
    """
    source = result['failed_component']
    policy = result['repair_policy']
    all_paths = _paths(graph, source)
    session_paths = _paths(graph, source, session_only=True)
    rows = []
    for target, status in sorted(result['component_status'].items()):
        barrier = None
        if status == 'CASCADE_RESTART':
            path = _path(session_paths, target)
            if not path:
                raise ValueError(f'Missing session witness for {target}')
            reason = 'A session-only dependency chain connects the failed component to this service.'
        elif status == 'POTENTIAL_FUNCTIONAL_RISK':
            path = _path(all_paths, target)
            if not path:
                raise ValueError(f'Missing structural witness for {target}')
            if policy == 'none':
                reason = 'Automatic recovery is disabled for the failed component. A declared dependency path remains.'
            else:
                for a, b in zip(path, path[1:]):
                    if graph.edges[a, b]['state'] != 'session':
                        barrier = {'source': a, 'target': b, 'state': graph.edges[a, b]['state']}
                        break
                if not barrier or target in session_paths:
                    raise ValueError(f'Inconsistent restart model for {target}')
                reason = ('The displayed path contains a non-session edge and no session-only path reaches this service. '
                          'The dependency may still carry functional risk; no runtime data was measured.')
        elif status in {'FAILED_RESTART', 'FAILED_NO_RECOVERY'}:
            path = [source]
            reason = ('Selected failure source. The model assumes a restart attempt.' if policy == 'restart'
                      else 'Selected failure source. No automatic recovery is modeled.')
        elif status == 'NO_MODELED_IMPACT':
            path = []
            reason = 'No declared directed dependency path from the failed component. This is not proof of availability.'
        else:
            raise ValueError(f'Unsupported component status: {status}')
        edges = [{'source': a, 'target': b, 'state': graph.edges[a, b]['state']}
                 for a, b in zip(path, path[1:])]
        path_text = path[0] if path else 'No declared path'
        for edge in edges:
            path_text += f" --[{edge['state']}]--> {edge['target']}"
        rows.append({'component': target, 'status': status, 'path': path, 'edges': edges,
                     'path_text': path_text, 'first_non_session_edge': barrier, 'reason': reason})
    return rows
