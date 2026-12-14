# Codelab: Predict and verify cascading service restarts on QNX 8.0

**Build a recovery contract, change an SLM dependency, and test your prediction against real process IDs.**

Author: Emirhan Eken — RecoveryGuard, QNX Global Hackathon 2026  
Level: Intermediate · Host lab: approximately 20–30 minutes · Native lab: additional setup and experimentation

## 1. What you will learn

A process that stays alive after an upstream failure is not necessarily a process that remains useful. In this lab you will investigate that distinction with a five-service, AUV-inspired example. You will:

- Read QNX System Launch and Monitor (SLM) dependencies as a directed graph.
- Predict how a single process termination propagates through session dependencies.
- Express a recovery requirement as a machine-readable contract and use it as a CI quality gate.
- Change one dependency, compare the resulting architectures, and explain the trade-off.
- Optionally cross-compile native C services, run them under SLM on QNX 8.0, and compare observed PIDs with the model.

The host-side exercises require no QNX installation. The native portion requires a licensed QNX SDP installation and an isolated QNX target. Do not run fault injection on a production, connected vehicle, medical, or other safety-critical system. The example processes are inert test programs, not real AUV controllers.

## 2. Set up the host workbench

Install Git and Python with pip (Python 3.13 is the project's CI target). The commands below use Windows CMD; the native experiment was performed on Windows with VMware Workstation and an x86_64 QNX 8.0 target.

```cmd
git clone https://github.com/Emoji-100/recoveryguard-qnx.git
cd recoveryguard-qnx
git checkout v1.0.0
python -m venv .venv
.venv\Scripts\activate
python -m pip install streamlit networkx plotly pytest
python -m pytest tests -v
```

The release contains 64 automated tests; expect all 64 to pass. To run the host-side lab on Linux/macOS, use `python3 -m venv .venv` and `source .venv/bin/activate` instead. The recorded interactive host tests were performed on Windows.

Start the workbench:

```cmd
python -m streamlit run app.py
```

Open `http://localhost:8501` in your browser. Keep the terminal running and open a second terminal at the repository root (activate the same virtual environment) for the CLI exercises.

**Checkpoint:** Select **AUV demo** and **System Overview**. You should see 5 components, 4 dependencies, 1 root service, and a valid DAG.

## 3. Understand the SLM architecture

Open [`examples/underwater_system.xml`](examples/underwater_system.xml). An SLM component specifies an executable, any prerequisites, and a repair policy. For example, the navigation process depends on the sensor process:

```xml
<SLM:component name="navigation_service">
    <SLM:command>/bin/navigation_service</SLM:command>
    <SLM:depend state="session">sensor_service</SLM:depend>
    <SLM:repair>restart</SLM:repair>
</SLM:component>
```

A session dependency ties the dependent's lifecycle to its prerequisite; a stateless dependency does not require that dependent to restart when the prerequisite restarts. Refer to the [QNX 8.0 SLM reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/slm.html) for the full semantics.

RecoveryGuard draws edges from prerequisites toward dependents:

```mermaid
flowchart LR
    S[sensor_service] -->|session| N[navigation_service]
    N -->|session| M[mission_controller]
    M -->|session| C[motor_controller]
    S -.->|stateless| T[telemetry_service]
```

In **Dependency Explorer**, select `sensor_service`. Identify its two direct dependents and four total dependents. Note that there is no prerequisite of the sensor in this graph.

**Exercise:** Before running any simulation, write down which processes you expect to be replaced if the sensor terminates unexpectedly. Does a stateless edge eliminate the declared dependency, or only change its lifecycle behavior?

## 4. Simulate the sensor failure

Open **Failure Simulator** and select `sensor_service` in **Inject a modeled component failure**. This is a static simulation, not a command sent to a QNX target.

| Component | Predicted status |
|---|---|
| sensor_service | FAILED_RESTART |
| navigation_service | CASCADE_RESTART |
| mission_controller | CASCADE_RESTART |
| motor_controller | CASCADE_RESTART |
| telemetry_service | POTENTIAL_FUNCTIONAL_RISK |

Expected restart impact: **4/5 = 80%**. Expected total modeled impact: **5/5 = 100%**. The telemetry process is not in the restart set, but it is structurally dependent on the failed sensor.

Scroll to **Why is this component affected?** and choose `telemetry_service` under **Inspect an impact explanation**. The witness path is `sensor_service → telemetry_service`, with a stateless edge. Then choose `motor_controller` to inspect the session chain through navigation and mission.

**Checkpoint:** Explain why the two percentages differ. They describe the fraction of components classified by the model, not failure probabilities or measured downtime.

## 5. Turn a requirement into a recovery contract

Open [`examples/recovery_contracts.json`](examples/recovery_contracts.json). Find `REQ-003`, which sets a maximum restart impact of 60% for every individual failure scenario. The `*` selector expands into one check per component, not simultaneous failures.

```json
{
    "id": "REQ-003",
    "description": "No single failure should restart more than 60% of the system.",
    "scenario": "*",
    "type": "max_restart_percentage",
    "threshold": 60
}
```

In **Recovery Contracts**, filter the results to FAIL. The demo has eight checks: six pass, two fail, none are unknown. The two failing checks concern the sensor failure: restart impact above the limit (REQ-003), and potential functional exposure of telemetry (REQ-004).

In your second Windows CMD terminal, run:

```cmd
python -m recoveryguard_cli --slm examples/underwater_system.xml --contracts examples/recovery_contracts.json --report reports/lab_baseline.json
echo %ERRORLEVEL%
```

Expected gate result: `6 PASS / 2 FAIL / 0 UNKNOWN`, exit code `1`. On a POSIX shell use `echo $?` instead of the CMD command.

A nonzero exit here is intentional. The tool rejects an architecture that violates the supplied modeled requirements. A gate returns `0` for passing evaluated checks, `1` for violations without unknown checks, and `2` for uncertainty or invalid analysis. See [`CI_USAGE.md`](CI_USAGE.md) for pipeline integration.

## 6. Modify one dependency yourself

Do not edit the shipped baseline. From the repository root in Windows CMD:

```cmd
copy examples\underwater_system.xml examples\lab_candidate.xml
notepad examples\lab_candidate.xml
```

In the `mission_controller` component only, change the state of its dependency on `navigation_service` from `session` to `stateless`. The relevant element should read:

```xml
<SLM:depend state="stateless">navigation_service</SLM:depend>
```

Do not remove the edge or change any other property. Save the file. The shipped [`examples/underwater_system_v2.xml`](examples/underwater_system_v2.xml) is a reference solution if you get stuck.

In the sidebar choose **Upload files** and upload the following files into the matching slots:

| Upload field | Local file |
|---|---|
| Baseline SLM XML | `examples/underwater_system.xml` |
| Candidate SLM XML | `examples/lab_candidate.xml` |
| Recovery contracts JSON | `examples/recovery_contracts.json` |

Open **Architecture Comparison**, choose `sensor_service` under **Inspect scenario**, and use the **Stacked** or **Side by side** graph layout. Check that there is exactly one changed dependency.

| Sensor failure metric | Baseline | Candidate |
|---|---:|---:|
| Restart count | 4 | 2 |
| Restart impact | 80% | 40% |
| Potential functional risk count | 1 | 3 |
| Total modeled impact | 100% | 100% |
| Contract pass rate (all checks) | 75% | 87.5% |

The model classifies the sensor and navigation scenarios as trade-offs; three other scenarios are unchanged. Mission and motor now remain outside the modeled restart set during sensor failure, but both enter the potential functional risk set.

Run the CLI for the candidate:

```cmd
python -m recoveryguard_cli --slm examples/lab_candidate.xml --contracts examples/recovery_contracts.json --report reports/lab_candidate.json
echo %ERRORLEVEL%
```

Expected: `7 PASS / 1 FAIL / 0 UNKNOWN`, exit code `1`. The change fixes the sensor case of REQ-003 but not REQ-004. Do not weaken or delete REQ-004 merely to make the gate pass.

**Checkpoint:** A 40-percentage-point reduction in restart impact is a 50% relative reduction in restarted processes. It is not proof of a safer system, faster recovery, or continuous access to valid data.

## 7. Explore competing engineering decisions

Return to **AUV demo** and select **Engineering Review**. Set **Maximum experiments** to 20. Four eligible edges are evaluated in this example. The tool changes one dependency at a time on a copy of the graph.

Find these hypothetical changes:

| Dependency changed from session to stateless | Fixed checks | New contract failures | New potential risk pairs |
|---|---:|---:|---:|
| sensor → navigation | 1 | 0 | 3 |
| navigation → mission | 1 | 0 | 4 |
| mission → motor | 1 | 1 | 3 |

A risk pair is a failure-scenario/component combination, not a distinct process count. The last change violates REQ-002 because the motor is explicitly required to restart after a mission controller failure.

**Exercise:** Which changes merit further investigation? What additional runtime behavior would you test? Consider stale data, reconnection, state reinitialization, and fallback behavior before changing real lifecycle dependencies.

Use **Criticality Ranking** to identify the component with the widest modeled reach, and **Report Export → Download complete engineering report** to save the analysis. None of these experiments deploys a change to the real system.

## 8. Optional native lab — test the model on QNX 8.0

### Prepare a disposable target

Install QNX SDP 8.0 using the licensed QNX Software Center. On Windows, VMware Workstation with an x86_64 QNX image matches the recorded test environment. Follow the official [QNX target setup](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.qnxsdp.quickstart/topic/create_target_system.html) and [mkqnximage reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/m/mkqnximage.html).

For a Windows installation at `C:\qnx800`, an example is:

```cmd
call C:\qnx800\qnxsdp-env.bat
mkdir C:\RGTestVM
cd /d C:\RGTestVM
mkqnximage --type=vmware --arch=x86_64 --hostname=recoveryguard
mkqnximage --run
```

If automatic launch fails, open the generated `.vmx` using VMware. Nested virtualization is not required for this lab. Confirm the target version with `uname -a` in the guest. Keep it on an isolated test network, use your own authorized SSH credentials, and verify the host key before accepting it.

### Cross-compile and provision the test processes

Return to the repository root in the SDK-initialized Windows CMD. Build the included [`validation/rg_service.c`](validation/rg_service.c):

```cmd
cd validation
qcc -Vgcc_ntox86_64 -o rg_service rg_service.c
```

In the guest, create `/data/recoveryguard`. Transfer `rg_service` and the two XML files from `validation/` (not the `examples/` XML files, which contain illustrative paths) using your authorized file transfer method. Provision `slm` and `slmctl` from your legitimate QNX installation if they are not already present on the guest. The original experiment used the SDK's x86_64 `usr/sbin/slm` and `bin/slmctl` in the test directory. The repository does not redistribute these binaries.

For a full transfer checklist and troubleshooting notes, see [`validation/README.md`](validation/README.md). If following the commands below, make sure both utilities are available in `/data/recoveryguard`; otherwise adapt the executable paths to your installation.

On the QNX guest:

```sh
cd /data/recoveryguard
for name in sensor_service navigation_service mission_controller motor_controller telemetry_service; do
    cp rg_service "$name"
    chmod +x "$name"
done
chmod +x slm slmctl
ldd ./slm
ldd ./slmctl
pidin ar | grep slogger2
```

Resolve any missing library or logging service before continuing.

### Run the baseline experiment

On the QNX guest, start the test supervisor with an isolated control endpoint:

```sh
./slm -n /dev/rg_slm -s all -VV underwater_system.xml > slm_runtime.log 2>&1 &
./slmctl -n /dev/rg_slm 'active -v'
```

Proceed only after all five test services are ACTIVE and INITIALIZED. Check that there is exactly one running instance of each test executable. Save the initial PIDs:

```sh
./slmctl -n /dev/rg_slm 'active -v' > baseline_pids.txt
cat baseline_pids.txt
```

Identify the **current numeric PID** of the test `sensor_service` and confirm its identity in `pidin ar`. In the disposable guest only, replace `CURRENT_SENSOR_PID` in the next command with that verified PID. Never copy the historical PIDs from the evidence files into a kill command.

```sh
kill -9 CURRENT_SENSOR_PID
sleep 10
./slmctl -n /dev/rg_slm 'active -v' > after_sensor_failure.txt
cat after_sensor_failure.txt
```

Verify that all five services are again ACTIVE and INITIALIZED. If recovery is incomplete, retain the output as evidence and investigate rather than treating missing processes as successful restarts.

### Repeat with the candidate

Preserve the baseline snapshots and log. Use a fresh equivalent disposable VM or restart the test VM and ensure no old test supervisors or services remain. Re-provision files as required; do not terminate unrelated processes. The clean restart is a reproducibility recommendation rather than the exact manual teardown used in the original run.

```sh
cd /data/recoveryguard
./slm -n /dev/rg_slm_v2 -s all -VV underwater_system_v2.xml > slm_runtime_v2.log 2>&1 &
./slmctl -n /dev/rg_slm_v2 'active -v' > baseline_v2_pids.txt
cat baseline_v2_pids.txt
```

Check the five active services and the absence of duplicate test processes again. Replace `CURRENT_SENSOR_PID` with the verified current sensor PID from the candidate experiment:

```sh
kill -9 CURRENT_SENSOR_PID
sleep 10
./slmctl -n /dev/rg_slm_v2 'active -v' > after_sensor_failure_v2.txt
cat after_sensor_failure_v2.txt
```

Verify the final statuses and preserve the candidate evidence. Shut down the disposable lab VM when finished. Consult the [slmctl reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/slmctl.html) for query and lifecycle commands.

## 9. Compare predictions with the recorded evidence

If you cannot run a native target, complete this exercise using the raw records committed to the repository. The following are the actual before/after PIDs captured on December 14, 2026, using QNX 8.0.0 x86_64 in VMware Workstation.

| Service | V1 before → after | V1 predicted / observed replacement | V2 before → after | V2 predicted / observed replacement |
|---|---|---|---|---|
| Sensor | 1343513 → 1392665 | Yes / Yes | 1536026 → 1654810 | Yes / Yes |
| Navigation | 1343514 → 1392666 | Yes / Yes | 1536028 → 1654811 | Yes / Yes |
| Mission | 1343516 → 1392668 | Yes / Yes | 1536030 → 1536030 | No / No |
| Motor | 1343517 → 1392669 | Yes / Yes | 1536031 → 1536031 | No / No |
| Telemetry | 1343515 → 1343515 | No / No | 1536029 → 1536029 | No / No |

Open the original records: [V1 before](validation/evidence/baseline_pids.txt), [V1 after](validation/evidence/after_sensor_failure.txt), [V2 before](validation/evidence/baseline_v2_pids.txt), [V2 after](validation/evidence/after_sensor_failure_v2.txt). The [validation report](validation/README.md) links the runtime logs and describes the methodology.

Calculate observed restart impact as changed PIDs divided by five, for active services at both snapshots. The recorded results are 80% for V1 and 40% for V2. All ten binary predictions match these two observed sets of process replacements.

### Interpret the result correctly

This is a match on two controlled experiments, not an estimate of general prediction accuracy. The ten-second wait is an observation window, not measured recovery latency. PID snapshots do not provide a full timeline. The minimal C test programs do not exchange actual sensor data, so the experiment cannot validate data freshness, functional risk, availability, or functional safety. The host model supports a limited subset of SLM configurations and single-component failures; see the [project README](README.md) for its limitations.

## 10. Knowledge check and next steps

1. Why can a stateless dependent still be marked at risk? Because its declared prerequisite relationship remains, even when SLM does not restart it.
2. What changed in the candidate? A single navigation-to-mission edge changed its lifecycle state; no component or edge was removed.
3. Why did the CLI still exit with code 1? One modeled requirement, REQ-004, remains violated.
4. What did the native experiment validate? Observed process replacement in two specific configurations, not functional correctness or real-time timing.

You have now taken a QNX SLM configuration from inspection through a recovery contract, counterfactual design review, CI gate, and experimental verification. To extend the exercise, create your own supported configuration and requirements, predict a different single-component failure, and measure it on an isolated QNX test target.

RecoveryGuard is released under the [MIT License](LICENSE). It is an independent engineering workbench, not a QNX-certified safety tool.
