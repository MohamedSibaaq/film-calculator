"""Report all Python advisories; fail on fixable advisories or audit errors."""
import json
from pathlib import Path
import subprocess
import tempfile


def evaluate(report):
    if not isinstance(report, dict) or not isinstance(report.get('dependencies'), list):
        raise ValueError('Dependency audit did not produce a complete report')
    if not report['dependencies']:
        raise ValueError('Dependency audit returned no packages')
    fixable = 0
    for dependency in report['dependencies']:
        if dependency.get('skip_reason') or 'vulns' not in dependency:
            raise ValueError('A dependency could not be audited')
        for finding in dependency['vulns']:
            fixes = finding['fix_versions']
            status = 'BLOCK: fix available' if fixes else 'REPORT: no fix available'
            print(f"{dependency['name']} {finding['id']}: {status}")
            fixable += bool(fixes)
    return fixable


def main():
    with tempfile.TemporaryDirectory() as directory:
        report_path = Path(directory) / 'audit.json'
        result = subprocess.run([
            'pip-audit', '--strict', '-r', 'requirements.txt',
            '--format', 'json', '--output', str(report_path),
        ], check=False)
        if result.returncode not in (0, 1) or not report_path.is_file():
            raise RuntimeError('Dependency scanner failed')
        report = json.loads(report_path.read_text())
        fixable = evaluate(report)
        findings = sum(len(d['vulns']) for d in report['dependencies'])
        if result.returncode == 1 and not findings:
            raise RuntimeError('Dependency scanner failed without reporting advisories')
        return int(fixable > 0)


if __name__ == '__main__':
    raise SystemExit(main())
