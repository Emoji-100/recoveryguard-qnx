# RecoveryGuard CI quality gate

From the repository root:

```sh
python -m recoveryguard_cli --slm examples/underwater_system.xml --contracts examples/recovery_contracts.json --report reports/ci_report.json
```

The sample deliberately violates two recovery checks. A successful demonstration
of the quality gate therefore exits with code 1. In a Windows CMD, run
`echo %ERRORLEVEL%` immediately afterward.

- 0: every evaluated contract check passes.
- 1: one or more checks fail, without unknown checks.
- 2: unknown checks, invalid inputs or report errors (fail closed).

The global repair model defaults to `restart`. Set `--default-repair none`
or `--default-repair stop` to match the target's SLM `-r` setting; stop is not
implemented by the current failure model and relevant scenarios return UNKNOWN.
This does not measure actual availability or certify safety.

The bundled GitHub Actions workflow tests the backend and verifies that the
intentionally failing example is rejected. To gate a real project, replace
its last step with a direct CLI invocation using that project's SLM and
contract paths, without intercepting a nonzero exit code. A failing check then
fails the workflow; use branch protection if merging must require the check.
The workflow does not install or test the Streamlit UI.
