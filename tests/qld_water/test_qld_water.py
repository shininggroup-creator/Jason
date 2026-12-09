"""JPIS-WATER-001 水岸模型测试。全部虚构数据。"""
import copy
import unittest

from tools.qld_water import checklist, facility, models, recon_bridge, rules

GOV = "https://www.goldcoast.qld.gov.au/x"


def comps(n, waterfront=True, price=2_000_000):
    return [{"price": price + i * 50_000, "land_sqm": 650, "frontage_m": 20, "waterfront": waterfront} for i in range(n)]


def rec(**kw):
    r = {"id": "T1", "address": "1 Fictional Ct", "lga": "Gold Coast", "land_sqm": 650, "frontage_m": 20,
         "price": {"lo": 1_600_000, "hi": 1_700_000, "text": "$1.6m-$1.7m"},
         "facility": {"frontage": "direct", "access": "private", "exists": "advertised"},
         "market": {"suburb_median_house": 1_900_000, "comps": comps(3)}, "checks": {}}
    r.update(kw)
    return r


def all_ok():
    return {i: {"status": "ok", "note": "已核", "source": GOV} for i in checklist.IDS}


class Facility(unittest.TestCase):
    def test_three_states_are_separate(self):
        self.assertEqual(facility.classify({"frontage": "direct", "access": "private", "exists": "advertised"})["label"],
                         "private_advertised")
        self.assertEqual(facility.classify({"frontage": "direct", "exists": "verified"})["label"], "private_exists")
        self.assertEqual(facility.classify({"frontage": "direct", "exists": "verified", "legal": "approval_found"})["label"],
                         "private_legal")
        full = facility.classify({"frontage": "direct", "exists": "verified", "legal": "approval_found", "usable": "verified"})
        self.assertEqual(full["label"], "private_legal_usable")
        self.assertEqual(full["gaps"], [])

    def test_existence_does_not_imply_legal_or_usable(self):
        c = facility.classify({"frontage": "direct", "exists": "verified"})
        self.assertEqual(c["legal"], "unknown")
        self.assertEqual(c["usable"], "unknown")
        self.assertTrue(any("审批" in g for g in c["gaps"]))

    def test_view_public_shared_marked_separately(self):
        self.assertEqual(facility.classify({"water_view": True})["label"], "water_view_only")
        self.assertEqual(facility.classify({"frontage": "across_road", "exists": "advertised"})["label"], "water_view_only")
        self.assertEqual(facility.classify({"frontage": "direct", "access": "public"})["label"], "public_mooring_access")
        self.assertEqual(facility.classify({"frontage": "direct", "access": "shared", "exists": "advertised"})["label"],
                         "shared_mooring")

    def test_listing_text(self):
        f = facility.from_listing_text("Deep water frontage with 12m pontoon, power and water")
        self.assertEqual(f, {"access": "private", "exists": "advertised", "frontage": "direct"})
        self.assertEqual(facility.from_listing_text("Shared pontoon for residents")["access"], "shared")
        self.assertNotIn("legal", facility.from_listing_text("Council approved pontoon"))


class Checklist(unittest.TestCase):
    def test_missing_is_unknown(self):
        n = checklist.normalize({})
        self.assertEqual(len(n), 12)
        self.assertTrue(all(v["status"] == "unknown" for v in n.values()))

    def test_ok_without_source_downgraded(self):
        n = checklist.normalize({"W06": {"status": "ok", "note": "中介说有审批"}})
        self.assertEqual(n["W06"]["status"], "unknown")

    def test_checklist_file_in_sync(self):
        import json
        with open(checklist.CHECKLIST_PATH, encoding="utf-8") as f:
            d = json.load(f)
        self.assertEqual(d["checklists"], checklist.RECON_CHECKLIST["checklists"])


class Rules(unittest.TestCase):
    def test_lga_rules_not_mixed(self):
        gc = {r["id"] for r in rules.rules_for("Gold Coast")}
        rc = {r["id"] for r in rules.rules_for("Redland")}
        self.assertFalse(any(i.startswith("RC-") for i in gc))
        self.assertFalse(any(i.startswith("GC-") for i in rc))

    def test_unknown_lga_refused(self):
        with self.assertRaises(KeyError):
            rules.rules_for("Brisbane")

    def test_every_rule_has_source_and_confidence(self):
        for lga in rules.BY_LGA:
            for r in rules.rules_for(lga):
                self.assertTrue(r["source"].startswith("https://"))
                self.assertIn(r["confidence"], {"confirmed", "partial", "unknown"})


class Models(unittest.TestCase):
    def test_below_median_alone_is_not_undervalued(self):
        r = rec(market={"suburb_median_house": 3_000_000, "comps": []})
        a, b = models.model_a(r), models.model_b(r)
        self.assertTrue(a["below_median"])
        self.assertEqual(a["verdict"], "insufficient_evidence")
        self.assertEqual(b["verdict"], "insufficient_evidence")
        self.assertTrue(models.compare(r)["below_median_only"])

    def test_unknown_critical_items_block_undervalued(self):
        b = models.model_b(rec())
        self.assertEqual(b["verdict"], "low_price_possibly_explained")
        self.assertEqual(set(b["unknown_critical"]), set(models.CRITICAL_WATER_ITEMS))

    def test_all_verified_can_be_undervalued(self):
        r = rec(checks=all_ok(), facility={"frontage": "direct", "exists": "verified", "legal": "approval_found",
                                           "usable": "verified"})
        b = models.model_b(r)
        self.assertEqual(b["verdict"], "possible_undervalued")
        self.assertEqual(b["contingency"], (0, 0))

    def test_unapproved_pontoon_adds_contingency(self):
        b = models.model_b(rec(checks=all_ok()))
        self.assertEqual(b["contingency"], models.ASSUMPTIONS["pontoon_contingency"])

    def test_model_b_uses_only_waterfront_comps(self):
        r = rec(market={"suburb_median_house": 1_000_000, "comps": comps(3, waterfront=False, price=900_000)})
        self.assertEqual(models.model_b(r)["n_comps"], 0)
        self.assertEqual(models.model_a(r)["n_comps"], 3)

    def test_compare_flags_model_a_false_undervalued(self):
        r = rec(checks={i: {"status": "ok", "note": "x", "source": GOV} for i in checklist.MODEL_A_ITEMS},
                market={"suburb_median_house": 2_000_000, "comps": comps(3)})
        c = models.compare(r)
        self.assertEqual(c["A"]["verdict"], "possible_undervalued")
        self.assertTrue(c["A_false_undervalued_flag"])
        self.assertTrue(set(models.CRITICAL_WATER_ITEMS) <= set(c["new_risks_in_B"]))

    def test_poor_wall_and_bridge(self):
        r = rec(checks=all_ok(), wall={"condition": "poor", "owner": "owner"}, nav={"bridge_free": False},
                facility={"frontage": "direct", "exists": "verified", "legal": "approval_found", "usable": "verified"})
        b = models.model_b(r)
        lo, hi = models.ASSUMPTIONS["wall_rebuild_per_m"]
        self.assertEqual(b["contingency"], (lo * 20, hi * 20))
        self.assertTrue(any("桥梁" in n for n in b["notes"]))

    def test_draft_limit_and_council_levy(self):
        r = rec(checks=all_ok(), nav={"max_draft_m": 1.5}, wall={"owner": "council_levy", "condition": "poor"},
                facility={"frontage": "direct", "exists": "verified", "legal": "approval_found", "usable": "verified"})
        b = models.model_b(r)
        self.assertEqual(b["contingency"], (0, 0))          # 市政府统一维修：不计一次性重建
        self.assertTrue(any("差别税率" in n for n in b["notes"]))
        self.assertTrue(any("水深" in n for n in b["notes"]))

    def test_input_not_mutated(self):
        r = rec()
        before = copy.deepcopy(r)
        models.compare(r)
        self.assertEqual(r, before)


class Bridge(unittest.TestCase):
    def test_recon_runs_and_flags_unchecked_water_items(self):
        out = recon_bridge.check(rec(), "2026-12-09")
        self.assertEqual(set(out), set(recon_bridge.CAPS))
        self.assertTrue(all(v["status"] != "error" for v in out.values()), out)
        self.assertTrue(any("G4" in i for i in out["gaps"]["issues"]))

    def test_checked_items_not_flagged(self):
        out = recon_bridge.check(rec(checks=all_ok()), "2026-12-09")
        self.assertFalse(any("G4" in i for i in out["gaps"]["issues"]), out["gaps"])
        self.assertFalse(any(i.startswith("G1") for i in out["gaps"]["issues"]), out["gaps"])


if __name__ == "__main__":
    unittest.main()
