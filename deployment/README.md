# Image deployment

CI tests Python, audits dependencies with pip-audit, scans source with Bandit, and scans repository secrets, infrastructure and images with Trivy. HIGH/CRITICAL vulnerabilities with available fixes block releases. Unfixed image vulnerabilities remain visible in a separate report and do not block deployment. HIGH/CRITICAL infrastructure findings, secrets and scanner failures still block releases. pip-audit reports all Python advisories and blocks those with a fix available, regardless of severity; unfixed Python advisories do not block releases. The repository secret scan checks all severities. Image builds happen only after the repository checks pass. The image smoke test must pass before publication. This is a security baseline, not a compliance certification.

PRs (including forks) receive no deployment credentials or package write permission. Only successful runs on `main` publish to GHCR, then deploy through the `production` environment. A manual run on another branch cannot deploy. Scheduled scans do not publish or deploy. Actions are pinned to commits, the scanner and base image have explicit versions, and Dependabot proposes updates. Configure branch protection to require `validate`, `repository-scan` and `build`, disallow direct pushes, and require review of workflow/deployment changes. Public workflow logs and uploaded image artifacts are public: they contain application code and scan findings, never server configuration.

## One-time server setup

Use your administrative SSH account for provisioning. Production requires Linux x86-64, Docker Engine with Compose v2 supporting `--wait`, Caddy, sudo, bash and flock. CI builds x86-64 images; ARM servers need a separate build matrix before use. Install current stable Docker/Caddy packages from their official repositories and apply OS security updates. Review changes before replacing a shared Caddy service. The Caddy snippet needs the `github.com/mholt/caddy-ratelimit` module; the package alone does not include it. Validate the custom module build and keep it updated when Caddy updates. The legacy `deploy.sh` builds on the server and is not used by CI/CD.

Install the generic deployment files as root, outside any checkout that the deploy account could modify:

```sh
sudo install -d -o root -g root -m 700 /etc/film-calculator
sudo install -o root -g root -m 600 deployment/compose.production.yml /etc/film-calculator/compose.yaml
sudo install -o root -g root -m 755 deployment/deploy-image.sh /usr/local/sbin/film-calculator-deploy
sudo install -o root -g root -m 755 deployment/ssh-command.sh /usr/local/bin/film-calculator-ssh
sudo install -o root -g root -m 755 deployment/cleanup-legacy.sh /usr/local/sbin/film-calculator-cleanup
sudo install -o root -g root -m 600 /dev/null /etc/film-calculator/deploy.env
sudoedit /etc/film-calculator/deploy.env
```

Root-owned `deploy.env` (use your values on the server only):

```sh
IMAGE_REPOSITORY=ghcr.io/owner/film-calculator
DOMAIN=example.com
PORT=5000
```

Keep all path components, scripts, Compose config and this file root-owned and unwritable by the deploy account. Config is sourced by root and must never come from SSH input or the deploy user. The production image includes `config.yaml`; edits must go through CI rather than a server bind mount.

Create a dedicated `film-deploy` account with a locked password, home directory, `/bin/bash` shell, and **no docker group membership**. Some SSH configurations reject locked accounts; verify key authentication while keeping password authentication disabled. Install a new Ed25519 public key in its `~/.ssh/authorized_keys` with this prefix, on one line:

```text
restrict,command="/usr/local/bin/film-calculator-ssh" ssh-ed25519 PUBLIC_KEY deployment-only
```

For older OpenSSH without `restrict`, explicitly disable PTY, forwarding, agent forwarding, X11 forwarding and user rc. Keep the home, `.ssh` and authorized_keys root-owned so the deploy account cannot edit its restrictions; OpenSSH reads these files as the user: use root ownership with a dedicated `film-deploy` group, mode 0750 on `.ssh`, 0640 on authorized_keys, and mode 0755 on its root-owned home. The account must have no other writable paths that affect the forced command. Do not grant it general sudo or a Docker socket.

Use `sudo visudo -f /etc/sudoers.d/film-calculator-deploy` to install:

```sudoers
film-deploy ALL=(root) NOPASSWD: /usr/local/sbin/film-calculator-deploy *
```

The wrapper rejects all arguments except a single exact `ghcr.io/owner/film-calculator@sha256:<64 lowercase hex digits>` reference. Arguments are never evaluated as shell code. A compromised key could request another digest from this same image repository; keep GHCR write access restricted. Key rotation: add a new restricted public key, replace the environment secret, test deployment, then remove the old public key. Retain your administrative key for maintenance, separately from the automation key.

## GitHub configuration

Create an environment named `production`, restrict deployment branches to `main`, and configure required reviewers if appropriate. Add these **environment secrets**, not committed files or plain workflow variables:

| Secret | Value |
| --- | --- |
| `DEPLOY_HOST` | Server DNS name or IPv4 address |
| `DEPLOY_PORT` | SSH port (default 22) |
| `DEPLOY_USER` | Dedicated account, e.g. `film-deploy` |
| `DEPLOY_SSH_KEY` | New deployment-only Ed25519 private key |
| `DEPLOY_KNOWN_HOSTS` | Verified server host public key line, including `[host]:port` for a nonstandard port |

Generate the key on your trusted machine using `ssh-keygen -t ed25519 -f redeployment/film-deploy -C deployment-only`. An unattended key can have an empty passphrase because the workflow has no interactive agent; protect it as a credential. Never reuse or upload your personal server key. Verify the server host key fingerprint using an independent channel such as the provider console. Do not trust an unchecked `ssh-keyscan` result from the deployment job.

GHCR publication uses the short-lived `GITHUB_TOKEN` with `packages: write`; no PAT is needed in Actions. GHCR packages may start private even for public repositories. For anonymous server pulls, explicitly set the application package to public after its first publication. Public images and CI artifacts must contain only public runtime files. If keeping the package private, perform a one-time root `docker login ghcr.io` on the server using a separate read-only package token; keep that token off GitHub Actions and out of the repository. Enable GitHub secret scanning and push protection where available. Trivy checks the checkout, not all Git history: rotate any previously exposed credential even if it has since been deleted.

## Migration from server builds

1. Back up existing `.env`, Caddy configuration and local changes privately. Provision the files and account above using your administrative access. Do not copy the old repository's `.env` into an image.
2. Configure host Caddy with this repo's `Caddyfile` snippet. Set `FILM_CALCULATOR_DOMAIN` and `FILM_CALCULATOR_PORT` in a systemd drop-in for the Caddy service, matching `deploy.env`. Keep the snippet root-owned at `/opt/film-calculator/Caddyfile` if using `import /opt/*/Caddyfile`. Validate the **complete shared configuration**, including other applications' environment, before restarting Caddy. Use a restart to load changed systemd environment variables.
3. If the old nginx container still owns ports 80/443, stop that specific container in a maintenance window before starting Caddy. Never stop other applications' reverse proxies blindly. No certbot is required for Caddy-managed certificates.
4. Merge the reviewed migration and CI changes into `main`. First publication can succeed while deployment fails if GHCR is initially private: fix package access, then rerun the failed deployment job. The server pulls the published digest; no git clone, source upload or build is involved.
5. The Compose project name is `film-calculator`. Check the old stack's project name before migration. If it differs, stop the old app container before releasing its loopback port; retain it until the new deployment is verified. For a same-project migration, the new Compose definition replaces the old service. Legacy nginx or other orphan services are not automatically removed.
6. Confirm HTTPS, app/API responses, headers and the Caddy rate limiter externally. CI smoke tests the app container; it cannot verify your host Caddy, DNS or certificate configuration.
7. Preview and apply legacy cleanup using the commands below. Remove old admin-key entries only if you independently intend to revoke them; CI setup does not change your administrative access.

## Updating dependencies

The image uses Python 3.14 on Alpine, applies available OS package security upgrades during CI builds, installs only hashed wheels, then removes pip and its bundled installation tooling from the runtime. The original Debian base had unfixed HIGH findings; the Alpine base findings have upstream package fixes. The final built image must still pass Trivy before publication.

`requirements.in` lists direct dependencies; `requirements.txt` locks the complete runtime dependency set with package hashes. Regenerate it using Python 3.14 and current pip-tools: `pip-compile --upgrade --generate-hashes --strip-extras --output-file requirements.txt requirements.in`. Update direct version pins in requirements.in first. Dependabot combines Python, Docker and Actions version updates into one weekly `maintenance` PR. Security updates are also grouped, but GitHub only supports security grouping within each ecosystem, so a security PR per affected ecosystem can still appear. These are consolidated PRs, not dependent stacked branches. Enable grouped security updates in repository settings as well. Review the grouped PR and regenerate the lock when needed. See [GitHub grouping limitations](https://docs.github.com/en/code-security/reference/supply-chain-security/troubleshoot-dependabot/dependabot-errors). Update the Python image digest, Trivy version, action commits and host packages regularly; never bypass a failing scan simply to publish.

## Cleanup and rollback

The cleanup script refuses to run until the installed image deployment matches the recorded digest and is healthy. It only accepts a verified film-calculator checkout directly under `/opt` or `/srv`. It moves the checkout, including `.git`, local `.env` and build files, into a root-only backup; preserves the Caddy snippet at its original import path; and leaves Docker resources untouched.

```sh
sudo film-calculator-cleanup --legacy-dir /opt/film-calculator
sudo film-calculator-cleanup --legacy-dir /opt/film-calculator --apply
# Check the public site, Caddy reload, credentials and private backup first.
sudo film-calculator-cleanup --purge-backup legacy-YYYYMMDDTHHMMSSZ
sudo film-calculator-cleanup --purge-backup legacy-YYYYMMDDTHHMMSSZ --apply
```

Archiving does not free disk space; backup purging does. Purging permanently removes the saved checkout and its local files. There is no global Docker prune: old images can be reviewed separately using `docker system df` and `docker image ls`. Keep the current and previous image digests for rollback; do not delete volumes or another application's images.

Deployments serialize with flock, pull before changing the app, and wait up to 120 seconds for Docker health. Failed updates attempt to restore the recorded previous image and still fail the workflow. A first deployment has no automatic rollback. Brief interruption is possible; this is not a blue/green deployment. Current and previous successful references are root-only files under `/var/lib/film-calculator/`; detailed output remains in `/var/log/film-calculator-deploy.log` (configure logrotate on the host).

For a deliberate rollback, use administrative access and pass the saved digest as a single argument to `/usr/local/sbin/film-calculator-deploy`. This reuses the same health check and locking. Caddy and host configuration are maintained separately and are not overwritten during image deployments.
