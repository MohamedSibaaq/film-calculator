#!/usr/bin/env bash
# Install root-owned, mode 0755, at /usr/local/bin/film-calculator-ssh.
set -euo pipefail
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
exec /usr/bin/sudo -n /usr/local/sbin/film-calculator-deploy "${SSH_ORIGINAL_COMMAND:-}"
