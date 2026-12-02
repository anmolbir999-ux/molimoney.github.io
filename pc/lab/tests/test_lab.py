"""Tests for the research lab's data and model-evaluation functions (Part K). No network, synthetic prices only.
Run:  pc\\lab\\.venv\\Scripts\\python -m unittest discover -s pc/lab/tests      (from the project folder)
"""
import gzip
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

TMP = tempfile.mkdtemp(prefix="moli-labtest-")
os.environ["MOLI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import common  # noqa: E402
import intelligence as I  # noqa: E402


def synth(n, seed=1, drift=0.0004):
    rng = np.random.default_rng(seed)
    c = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.015, n)))
    d = np.busday_offset("2010-01-04", np.arange(n), roll="forward").astype(str).tolist()
    return {"d": d, "o": c.tolist(), "h": (c * 1.01).tolist(), "l": (c * 0.99).tolist(), "c": c.tolist(), "v": rng.uniform(1e6, 2e6, n).tolist(), "ac": c.tolist()}


class Features(unittest.TestCase):
    def test_features_are_causal(self):
        b = synth(800, 2)
        X1, _, _, ok1 = common.features(b)
        b2 = json.loads(json.dumps(b))
        for k in ("c", "ac", "o", "h", "l"):
            b2[k][600:] = [v * 3 for v in b2[k][600:]]
        X2, _, _, ok2 = common.features(b2)
        np.testing.assert_array_equal(X1[:600][ok1[:600]], X2[:600][ok2[:600]])

    def test_label_is_up_after_horizon(self):
        b = synth(400, 3)
        _, y, _, _ = common.features(b, horizon=20)
        c = np.array(b["ac"])
        self.assertEqual(y[10], float(c[30] > c[10]))
        self.assertTrue(np.isnan(y[-1]), "no label without a known future")

    def test_dataset_skips_indices_and_fx(self):
        cache = {"AAA": synth(500, 1), "^NSEI": synth(500, 2), "INR_X": synth(500, 3), "GC_F": synth(500, 4)}
        X, y, d, s = common.dataset(cache)
        self.assertEqual(set(s), {"AAA"})


class Monitoring(unittest.TestCase):
    def test_psi_zero_for_same_and_large_for_shift(self):
        rng = np.random.default_rng(0)
        a = rng.normal(0, 1, 20000)
        self.assertLess(I.psi(a, rng.normal(0, 1, 5000)), 0.02)
        self.assertGreater(I.psi(a, rng.normal(1.5, 1, 5000)), 0.25)

    def test_page_hinkley_detects_rise_only(self):
        rng = np.random.default_rng(1)
        self.assertIsNone(I.page_hinkley(rng.uniform(0.4, 0.5, 300)))
        x = np.r_[rng.uniform(0.4, 0.5, 150), rng.uniform(0.7, 0.8, 150)]
        hit = I.page_hinkley(x)
        self.assertIsNotNone(hit)
        self.assertGreaterEqual(hit, 150)

    def test_scores_base_rate_has_zero_skill(self):
        y = np.r_[np.ones(60), np.zeros(40)]
        s = I.scores(np.full(100, 0.6), y, 0.6)
        self.assertAlmostEqual(s["skill"], 0.0, places=9)
        self.assertGreater(I.scores(y * 0.8 + 0.1, y, 0.6)["skill"], 0.5)


class Regimes(unittest.TestCase):
    def test_regime_is_causal_and_labels_uptrend(self):
        b = synth(1500, 5, drift=0.002)
        rs = I.regime_series(b)
        self.assertTrue(rs["trend"][-1] == "up")
        b2 = json.loads(json.dumps(b))
        b2["ac"][1200:] = [v * 0.3 for v in b2["ac"][1200:]]
        rs2 = I.regime_series(b2)
        self.assertEqual(list(rs["trend"][:1200]), list(rs2["trend"][:1200]))
        self.assertEqual(list(rs["vol"][:1200]), list(rs2["vol"][:1200]))


class DataChecks(unittest.TestCase):
    def test_anomalies_find_bad_tick_but_not_clean_data(self):
        clean, bad = synth(1000, 7), synth(1000, 8)
        for k in ("c", "ac"):
            bad[k][700] = bad[k][700] * 3  # +200% then back next day
        bad["d"][500] = bad["d"][499]       # duplicate date
        per, _ = I.c6_anomalies({"CLEAN": clean, "BAD": bad})
        self.assertNotIn("CLEAN", per)
        text = " ".join(per["BAD"])
        self.assertIn("duplicate", text)
        self.assertIn("suspicious ticks", text)

    def test_cache_reader_skips_damaged_files(self):
        cache = Path(TMP) / "cache"
        cache.mkdir(exist_ok=True)
        (cache / "GOOD.json.gz").write_bytes(gzip.compress(json.dumps({"bars": synth(400)}).encode()))
        (cache / "BROKEN.json.gz").write_bytes(b"not gzip")
        self.assertEqual(list(common.load_cache()), ["GOOD"])

    def test_single_instance_lock(self):
        self.assertTrue(common.single_instance("unittest"))
        self.assertFalse(common.single_instance("unittest"))


class Learning(unittest.TestCase):
    def test_decision_rule_needs_dev_and_unseen_gains(self):
        import learning as Lr

        def rows(dev, new):
            out = []
            for s, gains in (("development", dev), ("unseen", new)):
                for g in gains:
                    out.append({"set": s, "res": {"production": {"ret": 10, "maxDd": -10}, "c": {"ret": 10 + g, "maxDd": -10}}})
            return out
        self.assertEqual(Lr.decide("c", rows([2, 2], [3, 3]))[0], "accepted")
        self.assertEqual(Lr.decide("c", rows([-1, -1], [3, 3]))[0], "rejected")
        self.assertEqual(Lr.decide("c", rows([2, 2], [0.5, 0.5]))[0], "rejected")
        self.assertEqual(Lr.decide("c", rows([2, 2], [6, -1, -1]))[0], "rejected", "better in too few unseen windows")

    def test_mistake_categories_match_review_js(self):
        import learning as Lr
        self.assertEqual(Lr.categories({"account": "brain-memory", "details": "x with extended+low_volume"}),
                         ["Chasing a stretched price", "Signal without volume confirmation"])


if __name__ == "__main__":
    unittest.main()
