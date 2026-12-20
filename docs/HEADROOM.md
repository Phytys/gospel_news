# Compare shared-host monitoring offline

**Release remains on hold. No VPS measurements have been taken.** The [comparison script](../scripts/check_headroom.py) reads two local JSON files. It cannot reach a host, query Docker, send traffic or authorize a switch. Exercise it with the [invented unit-test data](../tests/infra/test_headroom.py) now.

```bash
python -m unittest discover -s tests/infra -p 'test_headroom.py' -v
```

Later, with separate authorization for monitoring and a reviewed policy, compare an anonymized export from existing monitoring. Keep both files outside Git. Exclude hostnames, addresses, paths, credentials, request details and user data. Never load-test the shared server, probe neighboring apps, or start a candidate to produce a passing report. Absent observations remain an open [release condition](DEPLOYMENT.md#future-release-checklist).

```bash
python scripts/check_headroom.py "$POLICY_JSON" "$MONITORING_JSON"
```

Exit 0 means the supplied numbers met the supplied thresholds. Exit 1 reports breaches or synthetic input. Exit 2 means invalid or missing evidence. The report always sets `release_authorized` to false. Verify provenance, completeness and host identity separately. A file cannot prove how it was collected.

## Owner policy

Set thresholds and the full roster **before** reviewing observations. All numbers are nonnegative integers. Round available capacities down and demands, elapsed outages and latencies up. Use every field exactly once. Unknown keys and duplicate keys fail.

| Key | Required values |
|---|---|
| `reserve` | Positive minimum remaining `cpu_milli`, `memory_mib`, `disk_mib`, `inodes`. One CPU is 1,000 millicores. |
| `additional_peak` | Same four keys. Budget all additional peak demand above baseline, including the complete candidate, overlap, restore, rollback, standby copies, images, logs, indexes and WAL. Include backup CPU, RAM and inodes here. One candidate alone reserves at least 2,000 millicores and 1,536 MiB under [Compose](../docker-compose.yml). |
| `backup_mib` | Positive extra space for the Gospel Lens backup and temporary copies, counted separately from `additional_peak.disk_mib`. |
| `coverage` | Positive `min_seconds`, `min_samples`, `min_requests` per app, `max_disk_p95_ms` per window and `max_age_s` for the whole export. |
| `neighbors` | Map with `echo`, `spendzec` and a separate alias such as `other_1` for each additional app. Each entry has positive `max_p95_ms`, permitted `max_increase_ms` over baseline, and `max_error_ppm` (errors per million requests, below one million). |

The baseline margin subtracts all additional peak demand, the backup disk allowance and the reserve from observed free resources. During activity and recovery, the margin subtracts only the reserve because the observed work already consumed its share. Use comparable, representative windows. An observation of the old application cannot validate new candidate behavior. Do not combine independent filesystems into a single optimistic total. This checker assumes a single constrained storage pool. Review separate quotas and mount points independently.

## Monitoring export

- `source` must be `existing_monitoring` or `synthetic`. Synthetic input always blocks.
- `cgroup_v2` contains readings for `db`, `api`, `worker` and `web`. For each, provide `quota_us` and `period_us` from effective `cpu.max`, `memory_bytes` from `memory.max`, `swap_bytes` from `memory.swap.max`, and `pids` from `pids.max`. Use existing evidence of active controllers for that exact workload and window. Never substitute requested Compose values or local fixture results. Unlimited, unknown or mismatched readings fail. The checker models one instance per service. Check parent limits, competing workloads and actual enforcement independently.
- `baseline`, `during` and `recovery` are consecutive, non-overlapping windows of the same host and workload. Each has three objects.
  - `window` contains `start` inclusive and `end` exclusive in Unix seconds, `samples` covering all metrics, `disk_p95_ms`, `restarts` and `oom_kills` for the monitored services.
  - `free` gives the observed minimum for each of the four reserve keys over the window.
  - `neighbors` must match the entire policy roster. Each entry has `requests`, `errors`, `p95_ms`, `restarts` and `unavailable_s`. Any restart, outage or OOM event blocks. The script compares both absolute and baseline-relative latency and calculates errors from counts.

A passing comparison leaves egress, I/O throughput, network boundaries, database recovery, image review and all other [release safeguards](DEPLOYMENT.md) in place.
