#!/bin/sh
# Read-only Linux snapshot. Run on the verified host. No SSH, app requests or file writes.
set -eu
export LC_ALL=C
local_engine() { docker --host=unix:///var/run/docker.sock "$@"; }

printf 'Host snapshot (UTC) '
date -u '+%F %T'
awk '{print "Load averages:", $1, $2, $3}' /proc/loadavg
awk '/^(MemTotal|MemAvailable|SwapFree):/ {print $1, int($2/1024), "MiB"}' /proc/meminfo
if command -v vmstat >/dev/null 2>&1; then
    vmstat 1 2 | awk 'END {print "Last second: CPU idle", $15 "%, I/O wait", $16 "%"}'
fi
if command -v ss >/dev/null 2>&1; then
    echo 'Listening sockets for web, API and common DB ports (no traffic sent)'
    listeners=$(ss -H -ltn)
    printf '%s\n' "$listeners" | awk '$4 ~ /:(3000|8010|5432|5433)$/ {
      port=$4
      sub(/^.*:/, "", port)
      print $4 ~ /^(127\.0\.0\.1|\[::1\]):/ ? $4 : "check non-loopback listener on port " port
    }'
else
    echo 'ss unavailable. Check port ownership separately.'
fi

local_engine info --format 'Docker {{.ServerVersion}} / CPUs {{.NCPU}} / cgroup {{.CgroupVersion}} {{.CgroupDriver}} / running containers {{.ContainersRunning}}'
root=$(local_engine info --format '{{.DockerRootDir}}')
if [ -d "$root" ]; then
    disk=$(df -Pm "$root")
    printf '%s\n' "$disk" | awk 'NR==2 {print "Docker filesystem free", $4, "MiB"}'
    inodes=$(df -Pi "$root")
    printf '%s\n' "$inodes" | awk 'NR==2 {print "Free inodes", $4}'
else
    echo 'Docker filesystem not visible. Verify space on the host.'
fi
for project in gospellens gospellens114; do
    echo "Project $project"
    local_engine ps -a --filter "label=com.docker.compose.project=$project" \
      --format '{{.ID}} {{.Label "com.docker.compose.service"}} {{.Status}}'
    local_engine network ls --filter "label=com.docker.compose.project=$project" --format '{{.Name}}'
done
local_engine volume ls --filter 'name=^gospellens(114)?_pgdata$' --format 'Volume {{.Name}}'
