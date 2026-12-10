import unittest

from evaluate_benchmark import make_summary, paired_shot_differences
from tune_benchmark import select_settings


def run(layout, policy, shots, fallbacks=0):
    return {
        "layout_id": layout,
        "policy": policy,
        "shots_to_sink": shots,
        "decision_seconds": [0.001] * shots,
        "fallback_decisions": fallbacks,
    }


class EvaluateTests(unittest.TestCase):
    def test_paired_differences_follow_the_requested_policies(self):
        runs = [
            run("a", "expectimax", 40), run("a", "greedy", 44), run("a", "density", 50),
            run("b", "expectimax", 50), run("b", "greedy", 50), run("b", "density", 46),
        ]

        self.assertEqual(paired_shot_differences(runs), [-4, 0])
        self.assertEqual(
            paired_shot_differences(runs, "expectimax", "density"), [-10, 4]
        )

    def test_summary_reports_every_policy_and_fallbacks(self):
        runs = []
        for layout in ("a", "b", "c"):
            for policy, shots in (("random", 90), ("density", 50),
                                  ("greedy", 46), ("expectimax", 45)):
                runs.append(run(layout, policy, shots, fallbacks=1 if policy == "greedy" else 0))

        summary = make_summary(runs)

        for policy in ("random", "density", "greedy", "expectimax"):
            self.assertIn(f"| {policy} |", summary)
        self.assertIn("3 of 138", summary)
        self.assertIn("Expectimax minus density", summary)


class TuningSelectionTests(unittest.TestCase):
    @staticmethod
    def trial(sample, limit, mean_shots, p95, stderr=1.0):
        return {
            "settings": {"depth": 2, "sample_size": sample, "candidate_limit": limit},
            "mean_shots_to_sink": mean_shots,
            "stderr_shots_to_sink": stderr,
            "p95_decision_seconds": p95,
        }

    def test_prefers_the_cheapest_trial_tied_with_the_best(self):
        trials = [
            self.trial(16, 4, 50.0, 0.1),
            self.trial(32, 6, 49.5, 0.3),
        ]

        self.assertEqual(select_settings(trials, 0.5)["settings"]["sample_size"], 16)

    def test_a_clearly_better_trial_still_wins(self):
        trials = [
            self.trial(16, 4, 55.0, 0.1),
            self.trial(32, 6, 48.0, 0.3),
        ]

        self.assertEqual(select_settings(trials, 0.5)["settings"]["sample_size"], 32)

    def test_trials_over_the_time_target_are_ineligible(self):
        trials = [self.trial(32, 6, 40.0, 0.9)]

        self.assertIsNone(select_settings(trials, 0.5))


class ResumableBenchmarkTests(unittest.TestCase):
    def test_start_offset_reproduces_the_tail_of_a_full_run(self):
        from benchmark import benchmark

        kwargs = dict(
            fleet_seed=1, targeting_seed=2, depth=1, sample_size=2,
            candidate_limit=1, policies=("random",),
        )
        full = benchmark(layout_count=4, **kwargs)
        tail = benchmark(layout_count=4, start=2, **kwargs)

        self.assertEqual(
            [r["layout_id"] for r in tail], [r["layout_id"] for r in full[2:]]
        )
        self.assertEqual(
            [r["shots_to_sink"] for r in tail], [r["shots_to_sink"] for r in full[2:]]
        )
