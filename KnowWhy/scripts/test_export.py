import unittest

from export import summarize


class SummaryTests(unittest.TestCase):
    trace = {"suspects": [
        {"location": "E1", "reason": "first"},
        {"location": "E2", "reason": "second"},
    ]}
    failed = {"location": "E1", "outcome": "failed", "proposal": "bad"}
    recovered = {"location": "E1", "outcome": "recovered", "proposal": "fallback"}
    passed = {"location": "E2", "outcome": "passed", "proposal": "fix"}

    def test_later_pass_takes_priority_over_recovery(self):
        self.assertEqual(summarize(self.trace, [self.recovered, self.passed]),
                         {"root_cause": "second", "solution": "fix"})

    def test_recovery_without_pass(self):
        self.assertEqual(summarize(self.trace, [self.failed, self.recovered]),
                         {"root_cause": "first", "solution": "fallback"})

    def test_no_solution(self):
        self.assertEqual(summarize(self.trace, [self.failed]), {})
        self.assertEqual(summarize(self.trace, []), {})
