#!/usr/bin/env bash
# Retain a fail-closed entry point for old bookmarks and automation.
printf '%s\n' 'Working-tree deployment is retired. No files have been transferred.' \
  'Review docs/DEPLOYMENT.md and docs/CONTAINERS.md. Release is on hold.' >&2
exit 1
