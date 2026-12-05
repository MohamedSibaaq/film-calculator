# Changelog

All notable changes to this project will be documented in this file.

The format is inspired by Keep a Changelog and this project follows semantic-style release notes.

## [Unreleased]

### Changed
- Replaced the dockerized nginx reverse proxy with host-level Caddy. `docker-compose.yml` now only runs the Flask app, bound to `127.0.0.1:${PORT}`; a new [`Caddyfile`](Caddyfile) ships as an importable snippet for a shared Caddyfile on the host, so other services can be reverse-proxied the same way without touching this repo. Caddy also handles HTTPS automatically (no certbot step).
- Removed the FiyavalhuMV nginx server-block workaround; that routing now belongs entirely to the host's shared Caddyfile via its own app-specific snippet.
- Extracted `index.html`'s inline `<style>`/`<script>` blocks to `assets/styles.css`/`assets/app.js`, and removed the last few inline `style="..."` attributes in favor of default CSS classes toggled from JS.

### Security
- Closed a full security-audit pass on the Caddy migration:
  - `/api/` rate limiting (30 req/min/IP) requires a reviewed host Caddy build including the `caddy-ratelimit` module. Operators must install and maintain that build separately; the repository does not provision or update host Caddy. `deploy.sh` only prints migration guidance and exits.
  - Added a proper `Strict-Transport-Security` header (Flask and Caddy both), since Caddy's automatic HTTPS never implied HSTS on its own.
  - CSP no longer needs `unsafe-inline` for `script-src`/`style-src` now that all JS/CSS is same-origin, out of `index.html`.
  - `GET`/`HEAD`-only is now enforced in Flask itself, not just at the Caddy edge.
  - Local development CORS allows both `http://localhost` and the localhost origin using the configured `PORT`, including when `DOMAIN` is a production hostname.
  - `Dockerfile` uses a digest-pinned Python 3.14 Alpine base and installs available OS security patches during CI builds.
  - The Caddy systemd env override file is now `chmod 600`.
- Hardened Flask response headers with CSP, COOP, and CORP defaults for direct app traffic and defence-in-depth behind nginx.
- Added trusted reverse-proxy handling (`ProxyFix`) and capped request body size to reduce header spoofing and oversized request risk.
- Tightened nginx request handling with method allowlisting (`GET`/`HEAD` only), small body limits, and shorter client/send timeouts.
- Disabled TLS session tickets in HTTPS config and added modern isolation/security headers in both nginx runtime and template configs.
- Added deny rules for hidden and VCS path access (`/.` and `.git`) at the proxy layer.
- Applied CIS-aligned container hardening in Compose: `no-new-privileges`, dropped Linux capabilities, and read-only root filesystem for the Flask app container.
- Updated nginx image channel from fixed `1.27-alpine` to `stable-alpine` for ongoing stable security updates.

### Planned
- Add CI pipeline for linting, Docker build validation, and basic smoke tests.
- Add automated test coverage for calculator logic and config API responses.
- Add domain-level health endpoint checks (nginx + Flask) for production monitoring.
- Integrate an exchange-rate API to fetch and cache conversion rates on a schedule.
- Detect user region and auto-select a sensible default display currency based on geolocation.
- Add a manual currency selector so users can override the auto-detected currency anytime.
- Allow users to set and persist a preferred primary currency for all totals and comparisons.
- Show base pricing plus converted values using current rates for the preferred currency.
- Add import and export for saved calculator presets.
- Add Python-powered exportable PDF report generation for calculator results.
- Improve accessibility: keyboard drag support, stronger focus states, and better color contrast checks.
- Add richer metadata in `config.yaml` (film latitude, process notes, expiration notes).
- Add basic analytics-friendly event hooks (privacy-preserving, self-hostable option).

## [2026-05-27b] - UX Features, Privacy, and Film Catalog Expansion

### Added
- Per-roll Expired Film toggle with badge and comparison table column.
- Privacy consent modal shown on first load with Essential Only and Reject Non-Essential options.
- Dedicated `privacy.html` page covering tracking, cookies, local storage, data collection, and user choices.
- Privacy Policy link in the main page footer.
- Light/dark theme toggle button in the header and privacy page; preference persisted in `localStorage`.
- `[data-theme="light"]` CSS overrides for the full UI color scheme.
- CDN brand logo rendering via Clearbit for all supported brands, with brand-initials fallback on load error.
- Brand column added to comparison table with inline logo and brand name.
- `BRAND_DOMAINS` map in `index.html` for all 11 supported film brands.
- Film catalog expanded: Kentmere, Foma, ADOX, ORWO, Rollei, Harman brands added.
- Additional stocks added to Kodak (Ektachrome E100, Pro Image 100, Double-X 5222, Panatomic-X), Fujifilm (Sensia 100), Ilford (Pan F Plus 50), and Lomography (LomoChrome variants).
- `CHANGELOG.md` and `suggestions.md` created for release notes and AI-suggested improvements.
- `suggestions.md` added to `.gitignore` as a local-only planning file.

### Changed
- Removed Google Fonts CDN import to avoid third-party font requests; system font stack used instead.
- `select` option backgrounds now use CSS variables for correct light/dark rendering.
- Card result panel and comparison table header backgrounds switched to `var(--bg-subtle)` variable.
- Reset Roll now clears the Expired Film flag.
- Privacy policy updated to disclose external CDN requests made when brand logos are displayed.

### Security
- `referrerpolicy="no-referrer"` set on all CDN logo images.
- Third-party font CDN dependency removed to reduce external request surface.

---

## [2026-05-27] - Production and UX Upgrade

### Added
- Flask backend (`app.py`) to serve static files and expose `/api/config`.
- Server-side YAML parsing with `PyYAML` (`yaml.safe_load`).
- Dockerized runtime with Python slim base image and non-root execution.
- Gunicorn app serving for production container runtime.
- Nginx reverse proxy setup with internal-only app networking.
- API rate limiting for `/api/` endpoints in nginx.
- `.env` and `.env.example` support for deployment configuration.
- `.gitignore` rules for environment files and certificate material.
- Generated runtime nginx config support (`nginx.conf` from template flow).

### Changed
- Frontend now loads runtime config from `/api/config` instead of client-side YAML parsing.
- `config.yaml` is now the primary data source for app settings, film formats, and film brands.
- UI modernized for improved readability, comparison workflow, and responsive behavior.
- README deployment instructions updated to show the live website URL.

### Security
- App container runs as a dedicated non-root user.
- Flask service is not exposed directly to host ports; nginx is the public entrypoint.
- TLS-ready nginx configuration enabled for Let us Encrypt certificate usage.

### Ops
- Added container health checks to improve service readiness and restart behavior.
- Added template-driven nginx startup path for environment-specific domain substitution.

### Credits
- Original project by andikaraditya: https://github.com/andikaraditya/film-calculator
- Fork maintained by MohamedSibaaq: https://github.com/MohamedSibaaq/film-calculator
