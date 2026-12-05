#!/usr/bin/env bash
# Compatibility notice for the former server-build installer.
set -euo pipefail
printf '%s\n' 'Server-side builds have been retired. Follow deployment/README.md to install the image deployer and configure host Caddy.' >&2
exit 1
