import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ob_holdout_stats.py"
spec = importlib.util.spec_from_file_location("ob_holdout_stats", SCRIPT)
stats = importlib.util.module_from_spec(spec)
assert spec.loader
spec.loader.exec_module(stats)


class HoldoutStatsTests(unittest.TestCase):
    @staticmethod
    def fixture():
        rows = []
        for ident in range(144):
            family = f"f{ident // 36}"
            length = (ident // 12) % 3 + 10
            variant = ident % 2
            target = [ident % 5, 1, 2, 3]
            truth = [target[0] + variant, 1, 2, 3]
            expected = target + truth
            for arm in stats.ARMS:
                specialist = arm != "free"
                rows.append({"id": ident, "family": family, "length": length, "variant": variant,
                    "target": target, "truth": truth, "arm": arm,
                    "first": target[:] if specialist else expected[:],
                    "second": truth[:] if specialist else expected[:],
                    "final": expected[:], "semantic": expected[:], "tokens": 100 + (arm == "blind"),
                    "prompt": 60, "seconds": 1.0, "calls": 3, "failures": 0, "truncated": 0})
        return rows

    def test_complete_fixture_and_summaries(self):
        result = stats.analyze(self.fixture(), seed=7)
        self.assertEqual(result["n_records"], 432)
        self.assertEqual(result["arms"]["shared"]["strict"]["joint"]["passes"], 144)
        self.assertEqual(result["arms"]["free"]["prior_joint_to_final_strict"]["retained"], 144)
        self.assertEqual(result["paired"]["blind_vs_free"]["measures"]["strict"]["discordance"]["discordant_n"], 0)
        ci = result["paired"]["shared_vs_free"]["measures"]["generation_tokens"]["paired_stratified_bootstrap"]
        self.assertEqual(ci["n_strata"], 24)
        self.assertEqual(ci["ci95"], [0.0, 0.0])

    def test_duplicate_cell_rejected(self):
        rows = self.fixture()
        duplicate = dict(rows[0])
        duplicate["_source"] = "duplicate.json"
        with self.assertRaisesRegex(ValueError, "duplicate cells"):
            stats.validate(rows + [duplicate])

    def test_inconsistent_ground_truth_rejected(self):
        rows = self.fixture()
        rows[-1] = dict(rows[-1], truth=[99, 1, 2, 3])
        with self.assertRaisesRegex(ValueError, "inconsistent ground truth"):
            stats.validate(rows)

    def test_null_outputs_count_as_missing_and_miss(self):
        rows = self.fixture()
        for row in rows:
            if row["id"] == 0 and row["arm"] == "free":
                row["final"] = None
                row["semantic"] = None
        result = stats.analyze(rows, seed=7)
        free = result["arms"]["free"]
        self.assertEqual(free["strict"]["missing"], 1)
        self.assertEqual(free["strict"]["joint"]["passes"], 143)
        self.assertEqual(free["semantic"]["joint"]["conditional_on_parse_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
