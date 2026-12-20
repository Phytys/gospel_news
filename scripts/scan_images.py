"""Scan four *local* Docker image filesystems with an offline Grype database.

Run off-host, with a verified Grype binary on PATH and its database preloaded.
Use the full local image IDs from docker image inspect, never mutable tags.
The database image comes from the inspected Compose pin. Nothing is pulled,
uploaded or started. Exit 2 with a JSON report means High/Critical review
required. Without a report, the scan is incomplete. Exit 0 means no matches
at those two severities.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
APP_SERVICES = ("api", "worker", "web")
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
REVIEW = ("Critical", "High")


def image_id(value):
    if not IMAGE_ID.fullmatch(value):
        raise ValueError("Expected a complete local Docker image ID")
    return value


def db_reference(compose):
    refs = re.findall(r"^  db:\n(?:    [^\n]*\n)*?    image: (sha256:[0-9a-f]{64})$", compose, re.M)
    if len(refs) != 1:
        raise ValueError("Expected exactly one local database image ID in Compose")
    return refs[0]


def scanner_info(scan):
    descriptor = scan["descriptor"]
    status = descriptor["db"]["status"]
    config = descriptor["configuration"]
    if (descriptor["name"] != "grype" or status["valid"] is not True
            or config["search"]["scope"] != "squashed" or config["externalSources"]["enable"]
            or config["only-fixed"] or config["only-notfixed"] or config["ignore-wontfix"]
            or config["exclude"]):
        raise ValueError("Expected a valid offline, unfiltered scan of the final filesystem")
    db = {k: status[k] for k in ("schemaVersion", "built")}
    # Private mirrors can embed signed URLs or local paths in the source field.
    if re.fullmatch(r"https://grype\.anchore\.io/databases/[\w./:-]+\?checksum=sha256%3A[\da-f]{64}",
                    status.get("from") or ""):
        db["from"] = status["from"]
    return {"name": descriptor["name"], "version": descriptor["version"], "db": db}


def summarize(scan, expected_id):
    target = scan["source"]["target"]
    if target["imageID"] != image_id(expected_id):
        raise ValueError("Scanned image identity mismatch")
    counts, fixes = Counter(), Counter()
    groups = defaultdict(list)
    for match in scan["matches"]:
        vuln, pkg = match["vulnerability"], match["artifact"]
        severity = vuln["severity"]
        counts[severity] += 1
        if severity not in REVIEW:
            continue
        fix = vuln["fix"]
        if fix["state"] == "fixed":
            fixes[severity] += 1
        key = (pkg["type"], pkg["name"], pkg["version"], severity, fix["state"], tuple(fix["versions"]))
        groups[key].append(vuln["id"])
    return {
        "image_id": expected_id,
        "platform": f'{target["os"]}/{target["architecture"]}',
        "distribution": f'{scan["distro"]["name"]} {scan["distro"]["version"]}',
        "scanned_at": scan["descriptor"]["timestamp"],
        "matches": dict(sorted(counts.items())),
        "matches_with_fixes": {level: fixes[level] for level in REVIEW},
        "review": [
            {"package": f"{kind}:{name}", "installed": version, "severity": severity,
             "fix": state, "fixed_in": list(versions), "advisories": sorted(ids)}
            for (kind, name, version, severity, state, versions), ids in sorted(groups.items())
        ],
    }


def scan_images(app_ids):
    if set(app_ids) != set(APP_SERVICES) or len(set(app_ids.values())) != len(APP_SERVICES):
        raise ValueError("Expected distinct API, worker and web images")
    refs = {name: image_id(app_ids[name]) for name in APP_SERVICES}
    refs["db"] = db_reference((ROOT / "docker-compose.yml").read_text())
    binary = shutil.which("grype")
    if not binary:
        raise ValueError("Install a verified Grype binary and preload its database")
    binary = Path(binary).resolve()
    cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "grype" / "db"
    db_dir = Path(os.environ.get("GRYPE_DB_CACHE_DIR", cache)).resolve()
    images, scanner = {}, None
    with tempfile.TemporaryDirectory() as work:
        env = {
            "PATH": os.environ["PATH"], "HOME": work, "TMPDIR": work, "GOMAXPROCS": "2",
            "GRYPE_CHECK_FOR_APP_UPDATE": "false", "GRYPE_DB_AUTO_UPDATE": "false",
            "GRYPE_DB_CACHE_DIR": str(db_dir), "GRYPE_EXTERNAL_SOURCES_ENABLE": "false",
            "GRYPE_EXTERNAL_SOURCES_MAVEN_SEARCH_MAVEN_UPSTREAM": "false",
        }

        def run(*cmd):
            return subprocess.check_output(cmd, env=env, cwd=work, timeout=300)

        docker = ("docker", "--host=unix:///var/run/docker.sock", "image")
        archive = Path(work) / "image.tar"
        for service, ref in refs.items():
            local_id = image_id(run(*docker, "inspect", ref, "--format", "{{.Id}}").decode().strip())
            if local_id != ref or (service == "db" and local_id in app_ids.values()):
                raise ValueError("Unexpected local image ID")
            run(*docker, "save", "-o", archive, local_id)
            scan = json.loads(run(binary, f"docker-archive:{archive}", "-o", "json"))
            archive.unlink()
            info = scanner_info(scan)
            if scanner is not None and scanner != info:
                raise ValueError("Grype database changed during scanning")
            scanner = info
            images[service] = summarize(scan, local_id)
    return {
        "scope": "Local image filesystems only. Package/advisory matches require review. "
                 "No exploitability or release approval is implied.",
        "scanner": {**scanner, "binary_sha256": sha256(binary.read_bytes()).hexdigest()},
        "compose_db_reference": refs["db"],
        "checkout_dockerfile_sha256": {
            name: sha256((ROOT / "apps" / name / "Dockerfile").read_bytes().replace(b"\r\n", b"\n")).hexdigest()
            for name in refs
        },
        "review_required": any(image["review"] for image in images.values()),
        "images": images,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in APP_SERVICES:
        parser.add_argument("--" + name, required=True, metavar="sha256:…")
    args = parser.parse_args()
    try:
        report = scan_images(vars(args))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as error:
        print(f"Image scan incomplete ({type(error).__name__})", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 2 if report["review_required"] else 0


if __name__ == "__main__":
    sys.exit(main())
