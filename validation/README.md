# QNX 8.0 runtime validation

**Experiment date:** December 14, 2026  
**Target:** QNX 8.0.0 x86_64 (x86pc), VMware Workstation on Windows  
**Toolchain:** QNX SDP 8.0, `qcc -Vgcc_ntox86_64`  
**Scope:** Single injected process termination per architecture; process lifecycle observations only.

## Hypothesis and design

The baseline architecture contains five native processes. The sensor is upstream of navigation and telemetry. Navigation is upstream of mission, and mission is upstream of motor. All processes have an explicit restart repair policy. The sensor-to-telemetry dependency is stateless; the other three edges are session dependencies. The candidate changes only the navigation-to-mission dependency to stateless.

RecoveryGuard predicts that sensor termination restarts four services in the baseline, but only two in the candidate. It also flags a larger set of non-restarted dependent services as potential functional risks in the candidate. Only the process restart predictions are tested here.

## Recorded PID observations

### Baseline (V1)

| Component | PID before | PID after | Predicted restart | Observed PID change |
|---|---:|---:|---|---|
| sensor_service | 1343513 | 1392665 | Yes | Yes |
| navigation_service | 1343514 | 1392666 | Yes | Yes |
| mission_controller | 1343516 | 1392668 | Yes | Yes |
| motor_controller | 1343517 | 1392669 | Yes | Yes |
| telemetry_service | 1343515 | 1343515 | No | No |

### Candidate (V2)

| Component | PID before | PID after | Predicted restart | Observed PID change |
|---|---:|---:|---|---|
| sensor_service | 1536026 | 1654810 | Yes | Yes |
| navigation_service | 1536028 | 1654811 | Yes | Yes |
| mission_controller | 1536030 | 1536030 | No | No |
| motor_controller | 1536031 | 1536031 | No | No |
| telemetry_service | 1536029 | 1536029 | No | No |

All services were reported ACTIVE and INITIALIZED at both snapshot endpoints. After baseline teardown, an old telemetry process persisted temporarily; it and the old SLM instance were addressed before fault injection in V2. A process listing before the V2 injection showed exactly one running instance of each of the five test services (excluding the grep process).

Observed restart impact is the number of changed service PIDs divided by five. It was 80% in V1 and 40% in V2, matching the corresponding model predictions. There were 10/10 matching binary predictions across the two experiments. This is not a statistical accuracy estimate.

## Reproduce the experiments

Use a disposable, isolated QNX 8.0 test VM, not a production or safety-critical system. The native services are identical minimal C test programs, not actual underwater controllers.

### 1. Build and deploy the native test service

In Windows CMD, from the repository root after initializing the installed QNX SDP environment (`qnxsdp-env.bat`):

```cmd
cd validation
qcc -Vgcc_ntox86_64 -o rg_service rg_service.c
```

Provision QNX SLM and slmctl using a legitimately installed QNX SDK and target. In the original experiment the x86_64 SDK copies of `usr/sbin/slm` and `bin/slmctl` were transferred to the VM's `/data/recoveryguard` directory. QNX binaries are not distributed in this repository. Ensure the target has the required libraries and `slogger2` running. Create that target directory, then transfer `rg_service`, `underwater_system.xml`, and `underwater_system_v2.xml` using your authorized file-transfer method. The recorded experiment used SSH/SCP with `-o MACs=hmac-sha2-256` on the local VM network to resolve a Windows OpenSSH compatibility issue.

### 2. Prepare five service executables

On the QNX target:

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

### 3. Run the baseline

```sh
./slm -n /dev/rg_slm -s all -VV underwater_system.xml > slm_runtime.log 2>&1 &
./slmctl -n /dev/rg_slm 'active -v'
```

Confirm all five components are ACTIVE and INITIALIZED before recording the baseline. If they are not, inspect the log and resolve the problem before proceeding.

```sh
./slmctl -n /dev/rg_slm 'active -v' > baseline_pids.txt
cat baseline_pids.txt
```

In the test VM only, use the **current** PID of `sensor_service` from this output; never reuse a PID from the recorded experiment. Replace `CURRENT_SENSOR_PID` in the following example with that numeric PID after verifying the process identity:

```sh
kill -9 CURRENT_SENSOR_PID
sleep 10
./slmctl -n /dev/rg_slm 'active -v' > after_sensor_failure.txt
cat after_sensor_failure.txt
```

Compare the PID of each service before and after. A changed PID with the component active at the final snapshot is evidence of a replacement process. An unchanged PID is interpreted as no observed replacement at the sampled endpoints.

### 4. Run the candidate

Preserve baseline logs and snapshots before teardown. To avoid orphaned services or overlapping supervisors, restart the disposable VM (or use a fresh equivalent VM), then verify there are no leftover test processes. The target files must be present after the restart; re-copy them if necessary. Do not stop unrelated system services.

```sh
cd /data/recoveryguard
./slm -n /dev/rg_slm_v2 -s all -VV underwater_system_v2.xml > slm_runtime_v2.log 2>&1 &
./slmctl -n /dev/rg_slm_v2 'active -v'
```

Once all five are active and initialized, capture the candidate baseline:

```sh
./slmctl -n /dev/rg_slm_v2 'active -v' > baseline_v2_pids.txt
cat baseline_v2_pids.txt
```

Verify there is exactly one instance of each test service. Then replace `CURRENT_SENSOR_PID` with the current candidate sensor PID:

```sh
kill -9 CURRENT_SENSOR_PID
sleep 10
./slmctl -n /dev/rg_slm_v2 'active -v' > after_sensor_failure_v2.txt
cat after_sensor_failure_v2.txt
```

The fresh-VM step above is a recommended reproducibility improvement to the original manual teardown procedure; it was not the exact sequence used in the recorded experiment.

## Raw evidence

- [Baseline PIDs](evidence/baseline_pids.txt) and [baseline after failure](evidence/after_sensor_failure.txt)
- [Candidate PIDs](evidence/baseline_v2_pids.txt) and [candidate after failure](evidence/after_sensor_failure_v2.txt)
- [Preserved baseline runtime log](evidence/baseline_runtime_evidence.log)
- [Full baseline log including teardown](evidence/slm_runtime.log)
- [Candidate runtime log](evidence/slm_runtime_v2.log)
- [Baseline target XML](underwater_system.xml), [candidate target XML](underwater_system_v2.xml), and [native C source](rg_service.c)

The snapshots and logs were copied from the target following the experiments. The PID tables above are transcribed from the observed terminal output.

## What this does not establish

The ten-second interval is a fixed observation window, not a measured recovery time. PID snapshots do not provide a complete temporal event trace. The C programs do not exchange real sensor or control data, so these experiments cannot validate potential functional risk, service readiness, data continuity, availability, real-time deadlines or safety. The two experiments were not repeated enough to characterize variability. The host-side test suite complements this evidence but does not extend it to all QNX SLM configurations.

Official reference: [SLM](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/slm.html) and [slmctl](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/slmctl.html).
