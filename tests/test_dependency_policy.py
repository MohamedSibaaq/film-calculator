import unittest

from scripts.audit_dependencies import evaluate


class DependencyPolicyTests(unittest.TestCase):
    def report(self, fixes):
        return {'dependencies': [{'name': 'example', 'vulns': [
            {'id': 'CVE-EXAMPLE', 'fix_versions': fixes}
        ]}]}

    def test_unfixed_advisory_does_not_block(self):
        self.assertEqual(evaluate(self.report([])), 0)

    def test_fixed_advisory_blocks(self):
        self.assertEqual(evaluate(self.report(['2.0'])), 1)

    def test_empty_or_incomplete_report_is_not_a_pass(self):
        for report in [{}, {'dependencies': []}, {'dependencies': [{'skip_reason': 'unknown package'}]}]:
            with self.subTest(report=report), self.assertRaises(ValueError):
                evaluate(report)
