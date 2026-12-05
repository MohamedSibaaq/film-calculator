"""Exercise the actual shell deployer with a simulated Docker daemon.

Only OS paths, PATH and the root precondition are adapted for the sandbox.
Argument validation, deployment ordering, state updates and rollback run unchanged.
"""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = 'ghcr.io/example/film-calculator'
OLD = REPOSITORY + '@sha256:' + 'a' * 64
NEW = REPOSITORY + '@sha256:' + 'b' * 64


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.config = self.base / 'config'
        self.config.mkdir()
        self.state = self.base / 'state'
        self.state.mkdir()
        (self.config / 'deploy.env').write_text(
            f'IMAGE_REPOSITORY={REPOSITORY}\nDOMAIN=example.com\nPORT=5000\n'
        )
        self.calls = self.base / 'calls'
        binary = self.base / 'bin'
        binary.mkdir()
        docker = binary / 'docker'
        docker.write_text('''#!/usr/bin/env python3
import json, os, sys
with open(os.environ['MOCK_CALLS'], 'a') as out:
    out.write(json.dumps({'args': sys.argv[1:], 'image': os.environ['IMAGE']}) + '\\n')
if 'pull' in sys.argv and os.environ.get('FAIL_PULL') == '1':
    sys.exit(1)
if 'up' in sys.argv and os.environ['IMAGE'] == os.environ.get('FAIL_IMAGE'):
    sys.exit(1)
''')
        docker.chmod(0o755)
        script = (ROOT / 'deployment/deploy-image.sh').read_text()
        script = script.replace('$EUID -eq 0 && ', '')
        script = script.replace('/etc/film-calculator', str(self.config))
        script = script.replace('/var/lib/film-calculator', str(self.state))
        script = script.replace('/var/log/film-calculator-deploy.log', str(self.base / 'log'))
        script = script.replace('/run/lock/film-calculator-deploy.lock', str(self.base / 'lock'))
        script = script.replace('export PATH=/usr/sbin:/usr/bin:/sbin:/bin',
                                f'export PATH={binary}:/usr/sbin:/usr/bin:/sbin:/bin')
        self.script = self.base / 'deployer'
        self.script.write_text(script)
        self.env = dict(os.environ, MOCK_CALLS=str(self.calls))

    def run_deploy(self, *args, **env):
        return subprocess.run(['bash', str(self.script), *args], env={**self.env, **env},
                              text=True, capture_output=True, timeout=10)

    def docker_calls(self):
        return [json.loads(line) for line in self.calls.read_text().splitlines()]

    def test_accepts_only_one_exact_digest_from_configured_repository(self):
        invalid = [(), (NEW, 'extra'), ('',), ('main',),
                   ('ghcr.io/other/app@sha256:' + 'b' * 64,),
                   (REPOSITORY + '@sha256:' + 'B' * 64,),
                   (NEW + '; touch /tmp/should-not-exist',),
                   (NEW + '\n' + NEW,)]
        for args in invalid:
            with self.subTest(args=args):
                result = self.run_deploy(*args)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.calls.exists(), 'Rejected input must not reach Docker')

    def test_success_records_current_and_previous_after_health_check(self):
        (self.state / 'current-image').write_text(OLD + '\n')
        result = self.run_deploy(NEW)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.state / 'current-image').read_text().strip(), NEW)
        self.assertEqual((self.state / 'previous-image').read_text().strip(), OLD)
        calls = self.docker_calls()
        self.assertIn('pull', calls[0]['args'])
        self.assertIn('--wait', calls[1]['args'])
        self.assertNotIn('build', str(calls))

    def test_pull_failure_does_not_change_running_service_or_state(self):
        (self.state / 'current-image').write_text(OLD + '\n')
        result = self.run_deploy(NEW, FAIL_PULL='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((self.state / 'current-image').read_text().strip(), OLD)
        self.assertEqual(len(self.docker_calls()), 1)
        self.assertIn('not changed', result.stdout)

    def test_failed_health_restores_previous_digest_and_fails_release(self):
        (self.state / 'current-image').write_text(OLD + '\n')
        result = self.run_deploy(NEW, FAIL_IMAGE=NEW)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('previous image restored', result.stdout)
        self.assertEqual([c['image'] for c in self.docker_calls()], [NEW, NEW, OLD])
        self.assertEqual((self.state / 'current-image').read_text().strip(), OLD)

    def test_initial_failure_does_not_record_an_unhealthy_image(self):
        result = self.run_deploy(NEW, FAIL_IMAGE=NEW)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.state / 'current-image').exists())
        self.assertIn('no previous image', result.stdout)

    def test_redeploy_does_not_overwrite_rollback_reference(self):
        (self.state / 'current-image').write_text(NEW + '\n')
        (self.state / 'previous-image').write_text(OLD + '\n')
        self.assertEqual(self.run_deploy(NEW).returncode, 0)
        self.assertEqual((self.state / 'previous-image').read_text().strip(), OLD)


class CleanupTests(unittest.TestCase):
    setUp = DeploymentTests.setUp
    run_deploy = DeploymentTests.run_deploy

    # Reuse the deployer fixture, but run the real cleanup operations in /tmp.
    def prepare_cleanup(self):
        self.legacy = self.base / 'legacy'
        self.legacy.mkdir()
        (self.legacy / '.git').mkdir()
        (self.legacy / 'app.py').write_text('# public application\n')
        (self.legacy / 'Dockerfile').write_text('CMD ["app:app"]\n')
        (self.legacy / 'Caddyfile').write_text('example.com { respond "ok" }\n')
        (self.legacy / '.env').write_text('DOMAIN=example.com\n')
        (self.state / 'current-image').write_text(NEW + '\n')
        self.backups = self.base / 'backups'
        script = (ROOT / 'deployment/cleanup-legacy.sh').read_text()
        script = script.replace('[[ $EUID -eq 0 ]]', '[[ true ]]')
        script = script.replace('/etc/film-calculator', str(self.config))
        script = script.replace('/var/lib/film-calculator', str(self.state))
        script = script.replace('/var/backups/film-calculator', str(self.backups))
        script = script.replace('/run/lock/film-calculator-deploy.lock', str(self.base / 'lock'))
        script = script.replace('^/(opt|srv)/[^/]+$', '^' + str(self.legacy) + '$')
        script = script.replace('== 0 ]]', f'== {os.getuid()} ]]')
        script = script.replace('install -o root -g root -m 644', 'install -m 644')
        binary = self.base / 'bin'
        script = script.replace('export PATH=/usr/sbin:/usr/bin:/sbin:/bin',
                                f'export PATH={binary}:/usr/sbin:/usr/bin:/sbin:/bin')
        self.script.write_text(script)
        (binary / 'docker').write_text('''#!/usr/bin/env python3
import os, sys
if 'ps' in sys.argv:
    print('test-container')
elif 'inspect' in sys.argv:
    print(os.environ['IMAGE'] if '{{.Config.Image}}' in sys.argv else os.environ.get('MOCK_HEALTH', 'healthy'))
else:
    sys.exit('Cleanup must not mutate Docker resources')
''')

    def test_cleanup_preview_leaves_checkout_and_secrets_untouched(self):
        self.prepare_cleanup()
        result = self.run_deploy('--legacy-dir', str(self.legacy))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Preview only', result.stdout)
        self.assertTrue((self.legacy / '.env').exists())
        self.assertFalse(self.backups.exists())

    def test_cleanup_archives_privately_and_preserves_imported_caddy_snippet(self):
        self.prepare_cleanup()
        result = self.run_deploy('--legacy-dir', str(self.legacy), '--apply')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([p.name for p in self.legacy.iterdir()], ['Caddyfile'])
        self.assertIn('example.com', (self.legacy / 'Caddyfile').read_text())
        self.assertEqual(self.backups.stat().st_mode & 0o777, 0o700)
        backup = next(self.backups.iterdir())
        self.assertTrue((backup / '.env').exists())
        self.assertTrue((backup / '.git').exists())
        result = self.run_deploy('--purge-backup', backup.name)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(backup.exists())
        result = self.run_deploy('--purge-backup', backup.name, '--apply')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(backup.exists())
        self.assertTrue((self.legacy / 'Caddyfile').exists())

    def test_cleanup_rejects_unhealthy_deployment_and_unsafe_paths(self):
        self.prepare_cleanup()
        result = self.run_deploy('--legacy-dir', str(self.legacy), '--apply', MOCK_HEALTH='unhealthy')
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue((self.legacy / '.env').exists())
        for args in [('--legacy-dir', '/'), ('--purge-backup', '../escape'),
                     ('--purge-backup', 'legacy-20261205T120000Z/../escape')]:
            self.assertNotEqual(self.run_deploy(*args).returncode, 0)


if __name__ == '__main__':
    unittest.main()
