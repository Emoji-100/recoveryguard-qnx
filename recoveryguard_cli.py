"""RecoveryGuard command-line quality gate for QNX SLM static analysis."""
import argparse
import json
from pathlib import Path
import sys

MODEL_NOTE = (
    "Static single-component failure analysis; not a runtime measurement "
    "or safety certification. Global repair policy is an explicit model input."
)


def analyze(slm, contracts, default_repair):
    from engine.slm_parser import SLMParser
    from engine.graph_engine import GraphEngine
    from engine.failure_engine import FailureEngine
    from engine.contract_engine import ContractEngine

    graph = GraphEngine(SLMParser(slm).parse()).build()
    engine = ContractEngine(FailureEngine(graph, default_repair=default_repair))
    return engine.evaluate_all(engine.load_contracts(contracts))


def exit_code(summary):
    # Fail closed: uncertainty must never appear as a successful gate.
    if summary['unknown'] or not summary['total_checks']:
        return 2
    if summary['failed']:
        return 1
    return 0 if summary['overall_status'] == 'PASS' else 2


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--slm', required=True, type=Path, help='SLM XML file')
    parser.add_argument('--contracts', required=True, type=Path, help='Recovery contract JSON')
    parser.add_argument('--report', type=Path, help='Optional JSON output file')
    parser.add_argument('--default-repair', choices=['restart', 'none', 'stop'],
                        default='restart', help='Model the SLM -r option (default: restart)')
    args = parser.parse_args(argv)
    report = {'model_note': MODEL_NOTE, 'default_repair': args.default_repair,
              'configuration': str(args.slm), 'contracts': str(args.contracts)}
    try:
        if args.report and args.report.resolve() in {args.slm.resolve(), args.contracts.resolve()}:
            print('ERROR: report must not overwrite an input file.', file=sys.stderr)
            return 2
        result = analyze(args.slm, args.contracts, args.default_repair)
        report.update(result)
        summary = result['summary']
        code = exit_code(summary)
        report['gate_exit_code'] = code
        print(f"RecoveryGuard | {summary['overall_status']} | "
              f"{summary['passed']} PASS / {summary['failed']} FAIL / "
              f"{summary['unknown']} UNKNOWN")
        for check in result['results']:
            if check['status'] != 'PASS':
                detail = check.get('reason') or f"expected={check.get('expected')}, actual={check.get('actual')}"
                print(f"{check['status']} {check['contract_id']} [{check['scenario']}]: {detail}")
    except (OSError, ValueError, KeyError, TypeError, NotImplementedError, RecursionError) as error:
        code = 2
        report.update(status='ERROR', reason=str(error), gate_exit_code=code)
        print(f'ERROR: {error}', file=sys.stderr)
    if args.report:
        try:
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
            print(f'Report: {args.report}')
        except (OSError, ValueError, TypeError) as error:
            print(f'ERROR writing report: {error}', file=sys.stderr)
            return 2
    print(f'Gate exit code: {code}')
    return code


if __name__ == '__main__':
    raise SystemExit(main())
