"""Offline comparison of an anonymized monitoring export with approved limits. See docs/HEADROOM.md."""

import argparse
import json
from pathlib import Path
import re
import time

# One of each service from docker-compose.yml. Never infer enforcement from these values.
# CPU millicores, memory MiB, PID count.
LIMITS = {"db": (750, 512, 64), "api": (500, 384, 48), "worker": (250, 256, 32), "web": (500, 384, 48)}
RESOURCES = ("cpu_milli", "memory_mib", "disk_mib", "inodes")
WINDOWS = ("baseline", "during", "recovery")


class InvalidEvidence(ValueError):
    """Safe diagnostic containing only known field names and anonymized aliases."""


def require(ok, message):
    if not ok:
        raise InvalidEvidence(message)


def fields(obj, keys, label):
    require(type(obj) is dict and obj.keys() == set(keys), f"Invalid or missing fields in {label}")


def counts(obj, keys, label, minimum=0):
    fields(obj, keys, label)
    for k, n in obj.items():
        require(type(n) is int and n >= minimum, f"Invalid {label}.{k}")


def read_json(path):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), "Duplicate JSON key")
        return result

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def check(policy, export, now):
    fields(policy, ("reserve", "additional_peak", "backup_mib", "neighbors", "coverage"), "policy")
    reserve, extra = policy["reserve"], policy["additional_peak"]
    counts(reserve, RESOURCES, "reserve", 1)
    counts(extra, RESOURCES, "additional_peak", 1)
    require(type(policy["backup_mib"]) is int and policy["backup_mib"] > 0, "Invalid backup_mib")
    require(extra["cpu_milli"] >= sum(v[0] for v in LIMITS.values()) and
            extra["memory_mib"] >= sum(v[1] for v in LIMITS.values()), "Peak omits candidate resources")
    coverage = policy["coverage"]
    counts(coverage, ("min_seconds", "min_samples", "min_requests", "max_age_s", "max_disk_p95_ms"),
           "coverage", 1)
    neighbors = policy["neighbors"]
    require(type(neighbors) is dict and {"echo", "spendzec"} <= neighbors.keys() and
            all(re.fullmatch(r"echo|spendzec|other_[1-9][0-9]*", k) for k in neighbors),
            "Invalid neighbor roster")
    for name, limits in neighbors.items():
        counts(limits, ("max_p95_ms", "max_increase_ms", "max_error_ppm"), name)
        require(limits["max_p95_ms"] and limits["max_error_ppm"] < 1_000_000, "Invalid neighbor thresholds")

    fields(export, ("source", "cgroup_v2", *WINDOWS), "export")
    require(export["source"] in ("synthetic", "existing_monitoring"), "Unknown evidence source")
    failures = ["synthetic evidence"] if export["source"] == "synthetic" else []
    groups = export["cgroup_v2"]
    fields(groups, LIMITS, "effective cgroup readings")
    for name, (cpu, mib, pids) in LIMITS.items():
        g = groups[name]
        counts(g, ("quota_us", "period_us", "memory_bytes", "swap_bytes", "pids"), name)
        if (not g["period_us"] or 1000 * g["quota_us"] != cpu * g["period_us"] or
                (g["memory_bytes"], g["swap_bytes"], g["pids"]) != (mib * 1024**2, 0, pids)):
            failures.append(f"{name} effective cgroup limits")

    remaining = {}
    last_end = None
    for phase in WINDOWS:
        w = export[phase]
        fields(w, ("window", "free", "neighbors"), phase)
        stats = w["window"]
        counts(stats, ("start", "end", "samples", "disk_p95_ms", "restarts", "oom_kills"), phase)
        require(now - coverage["max_age_s"] <= stats["start"] < stats["end"] <= now and
                (last_end is None or last_end == stats["start"]), "Stale, future or disjoint windows")
        last_end = stats["end"]
        if (stats["end"] - stats["start"] < coverage["min_seconds"] or
                stats["samples"] < coverage["min_samples"]):
            failures.append(f"{phase} sample coverage")
        if stats["disk_p95_ms"] > coverage["max_disk_p95_ms"] or stats["restarts"] or stats["oom_kills"]:
            failures.append(f"{phase} disk latency, restart or OOM")
        counts(w["free"], RESOURCES, phase + ".free")
        remaining[phase] = {}
        for key in RESOURCES:
            margin = w["free"][key] - reserve[key]
            if phase == "baseline":
                margin -= extra[key]
                if key == "disk_mib":
                    margin -= policy["backup_mib"]
            remaining[phase][key] = margin
            if margin < 0:
                failures.append(f"{phase} insufficient {key}")
        fields(w["neighbors"], neighbors, phase + ".neighbors")
        for name, limits in neighbors.items():
            n = w["neighbors"][name]
            counts(n, ("requests", "errors", "p95_ms", "restarts", "unavailable_s"), f"{phase}.{name}")
            require(n["errors"] <= n["requests"], "Errors exceed requests")
            if (n["requests"] < coverage["min_requests"] or n["restarts"] or n["unavailable_s"] or
                    n["errors"] * 1_000_000 > limits["max_error_ppm"] * n["requests"] or
                    n["p95_ms"] > limits["max_p95_ms"] or
                    n["p95_ms"] - export["baseline"]["neighbors"][name]["p95_ms"] > limits["max_increase_ms"]):
                failures.append(f"{phase} {name} service level")

    return {"status": "blocked" if failures else "within_supplied_limits", "failures": failures,
            "margin_above_reserve": remaining, "release_authorized": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", type=Path)
    parser.add_argument("export", type=Path)
    args = parser.parse_args()
    try:
        result = check(read_json(args.policy), read_json(args.export), int(time.time()))
    except (OSError, ValueError, RecursionError) as exc:
        # Never echo contents or local paths from a malformed monitoring export.
        reason = str(exc) if isinstance(exc, InvalidEvidence) else "Cannot read policy or export"
        print(json.dumps({"status": "invalid_input", "reason": reason, "release_authorized": False}))
        return 2
    print(json.dumps(result, indent=2))
    return int(bool(result["failures"]))


if __name__ == "__main__":
    raise SystemExit(main())
