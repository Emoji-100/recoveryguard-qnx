import json
from pathlib import Path

import pytest
import recoveryguard_cli as cli

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples'


def arguments(tmp_path, slm=None, contracts=None):
    return ['--slm', str(slm or EXAMPLES / 'underwater_system.xml'),
            '--contracts', str(contracts or EXAMPLES / 'recovery_contracts.json'),
            '--report', str(tmp_path / 'report.json')]


@pytest.mark.parametrize('passed,failed,unknown,status,expected', [
    (2, 0, 0, 'PASS', 0),
    (1, 1, 0, 'FAIL', 1),
    (1, 0, 1, 'UNKNOWN', 2),
    (0, 1, 1, 'FAIL', 2),
    (0, 0, 0, 'PASS', 2),
])
def test_exit_code(passed, failed, unknown, status, expected):
    assert cli.exit_code(dict(passed=passed, failed=failed, unknown=unknown,
                             total_checks=passed+failed+unknown, overall_status=status)) == expected


def test_demo_contract_gate(tmp_path):
    assert cli.main(arguments(tmp_path)) == 1
    report = json.loads((tmp_path / 'report.json').read_text())
    assert report['summary']['passed'] == 6
    assert report['summary']['failed'] == 2
    assert report['gate_exit_code'] == 1


def test_passing_gate(tmp_path):
    contracts = tmp_path / 'passing.json'
    contracts.write_text(json.dumps({'contracts': [{
        'id': 'PASS-001', 'description': 'Telemetry must not restart.',
        'scenario': 'sensor_service', 'type': 'must_not_restart',
        'target': 'telemetry_service'}]}))
    assert cli.main(arguments(tmp_path, contracts=contracts)) == 0


def test_invalid_input_gate(tmp_path):
    bad = tmp_path / 'invalid.xml'
    bad.write_text('<broken>')
    assert cli.main(arguments(tmp_path, slm=bad)) == 2
    assert json.loads((tmp_path / 'report.json').read_text())['status'] == 'ERROR'


def test_unknown_gate(tmp_path):
    xml = tmp_path / 'unsupported.xml'
    xml.write_text('<SLM:system xmlns:SLM="SLM"><SLM:component name="a">'
                   '<SLM:command>/bin/a</SLM:command><SLM:repair>stop</SLM:repair>'
                   '</SLM:component></SLM:system>')
    contracts = tmp_path / 'unknown.json'
    contracts.write_text(json.dumps({'contracts': [{
        'id': 'UNKNOWN-001', 'description': 'Limit restarts.', 'scenario': 'a',
        'type': 'max_restart_percentage', 'threshold': 100}]}))
    assert cli.main(arguments(tmp_path, slm=xml, contracts=contracts)) == 2
    assert json.loads((tmp_path / 'report.json').read_text())['summary']['unknown'] == 1


def test_no_input_overwrite(tmp_path):
    xml = tmp_path / 'input.xml'
    xml.write_text('original')
    assert cli.main(['--slm', str(xml), '--contracts', 'unused.json', '--report', str(xml)]) == 2
    assert xml.read_text() == 'original'
