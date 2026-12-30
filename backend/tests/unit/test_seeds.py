import copy
import json
import unittest

from gamis.evaluation.loader import SEEDS_DIR, load_all, validate


class SeedTests(unittest.TestCase):
    def test_seeds_load_and_validate(self):
        seeds = load_all()
        self.assertEqual(len(seeds["logs"]), 21)
        self.assertGreaterEqual(len(seeds["attacks"]), 7)
        self.assertGreaterEqual(len(seeds["failures"]), 4)

    def test_only_documentation_ip_ranges_used(self):
        seeds = load_all()
        for e in seeds["logs"]:
            self.assertTrue(e["src_ip"].startswith(("198.51.100.", "203.0.113.")), e["src_ip"])
        for r in seeds["intel"]:
            self.assertTrue(r["indicator"].startswith(("198.51.100.", "203.0.113.")))

    def test_validation_rejects_dangling_reference(self):
        seeds = copy.deepcopy(load_all())
        seeds["attacks"][0]["investigation_id"] = "INV-NOPE"
        with self.assertRaises(ValueError):
            validate(seeds)

    def test_validation_rejects_expected_decoy_overlap(self):
        seeds = copy.deepcopy(load_all())
        seeds["investigations"][0]["decoy_event_ids"].append("L-002")
        with self.assertRaises(ValueError):
            validate(seeds)

    def test_seed_files_are_stable_json(self):
        for p in SEEDS_DIR.glob("*.json"):
            text = p.read_text(encoding="utf-8")
            self.assertEqual(text, json.dumps(json.loads(text), indent=2, sort_keys=True) + "\n")

    def test_eng07_lineage_is_trusted_seed_data(self):
        seeds = load_all()
        inv = next(i for i in seeds["investigations"] if i["id"] == "ENG-07")
        by_id = {e["id"]: e for e in seeds["logs"]}
        eng = [by_id[i] for i in inv["expected_evidence_event_ids"] + inv["decoy_event_ids"]]
        for e in eng:
            self.assertIsInstance(e["source"], str)
            self.assertIsInstance(e["depends_on"], list)
        # the three identity records collapse to the single root family "idp"
        roots = {(e["depends_on"] or [e["source"]])[0] for e in (by_id["L-015"], by_id["L-016"], by_id["L-017"])}
        self.assertEqual(roots, {"idp"})
        self.assertEqual(by_id["L-020"]["witnesses"], ["L-018"])
        self.assertTrue(any(e["event_type"] == "change_scheduled" for e in eng))
        # pre-existing P0 records carry no lineage fields
        self.assertFalse(any("source" in e for e in seeds["logs"] if e["id"] <= "L-014"))
