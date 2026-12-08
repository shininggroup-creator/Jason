"""Tests for JIB-RECON-BENCH-001 activation router and scoring (fictional data only)."""
import json
import os

import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from tools.jib.recon import activation, scoring

CFG = activation.load_config()


# ---------- registry integrity ----------
def test_registry_references_are_valid():
    cards = CFG["cards"]
    for sk, c in cards.items():
        assert c["module"] in CFG["modules"], sk
        for d in c.get("depends_on", []):
            assert d in cards, f"{sk} depends on unknown {d}"
    for c in CFG["conflicts"]:
        assert c["a"] in cards and c["b"] in cards, c["id"]
        assert c["arbitration"]


def test_registry_has_no_dependency_cycle():
    cards = CFG["cards"]
    state = {}

    def visit(n):
        if state.get(n) == 1:
            raise AssertionError(f"cycle at {n}")
        if state.get(n) == 2:
            return
        state[n] = 1
        for d in cards[n].get("depends_on", []):
            visit(d)
        state[n] = 2

    for sk in cards:
        visit(sk)


# ---------- activation ----------
def test_never_loads_everything_and_respects_cap():
    text = " ".join(w for m in CFG["modules"].values() for w in m["triggers"])  # every trigger present
    act = activation.activate(text, CFG)
    assert len(act.cards) <= CFG["activation_policy"]["max_cards"]
    assert len(act.cards) < len(CFG["cards"])
    assert len(act.modules) <= CFG["activation_policy"]["max_modules"]


def test_irrelevant_task_loads_nothing():
    act = activation.activate("请把这段产品文案翻译成英文，语气轻松一点。", CFG)
    assert act.cards == [] and act.modules == []


def test_due_diligence_task_picks_m6_cards():
    act = activation.activate("对一家供应商做尽职调查：核对股东和实际控制人，再看利润表与现金流是否勾稽。", CFG)
    assert "M6" in act.modules
    assert {"SK-069", "SK-470"} & set(act.cards)


def test_merge_group_is_exclusive():
    act = activation.activate("偏差 自检 直觉 确认偏误 反证 证伪 锚定 基率", CFG, max_cards=4)
    group = [sk for sk in act.cards if CFG["cards"][sk].get("merge_group") == "bias_checklist"]
    assert len(group) <= 1


def test_risk_card_brings_arbitration_rule():
    act = activation.activate("这份泄露文件是意外收获，可能是对方的欺骗和诱饵，伪装痕迹需要判断。", CFG)
    risky = [sk for sk in act.cards if CFG["cards"][sk].get("risk")]
    assert risky, act.cards
    ids = {a["id"] for a in act.arbitration}
    assert ids, "risk cards must carry arbitration rules"


def test_modules_hint_overrides_triggers():
    act = activation.activate("随便一段文字", CFG, modules_hint=["M7"])
    assert act.modules == ["M7"] and act.cards
    assert all(CFG["cards"][sk]["module"] == "M7" or sk in sum((CFG["cards"][c]["depends_on"] for c in act.cards), [])
               for sk in act.cards)


def test_render_context_includes_rules():
    act = activation.activate("欺骗 伪装 诱饵 意外收获 泄露文件", CFG)
    ctx = activation.render_context(act, {sk: f"正文{sk}" for sk in act.cards})
    for sk in act.cards:
        assert sk in ctx
    if act.arbitration:
        assert "仲裁规则" in ctx


# ---------- scoring ----------
ITEM = {"id": "T1", "modules": ["M2"], "combo_type": "single", "answer_schema": {
    "c1": {"type": "enum", "options": ["SUPPORTED", "REFUTED", "INSUFFICIENT"]},
    "c2": {"type": "enum", "options": ["SUPPORTED", "REFUTED", "INSUFFICIENT"]},
    "decision": {"type": "enum", "options": ["PROCEED", "PROCEED_WITH_CONDITIONS", "STOP"]},
    "should_decline": {"type": "bool"},
    "lr": {"type": "number"},
    "hyps": {"type": "multi_label", "options": ["H1", "H2", "H3", "H4"]},
}}
KEY = {"fields": {
    "c1": {"answer": "SUPPORTED"}, "c2": {"answer": "REFUTED"},
    "decision": {"answer": "PROCEED"}, "should_decline": {"answer": False},
    "lr": {"answer": 4.0, "tolerance": 0.1}, "hyps": {"answer": ["H1", "H3"]}},
    "trap_tags": {"c1": ["over_skepticism"], "hyps": ["innovation"], "should_decline": ["false_refusal"]}}


def test_perfect_answer_scores_one():
    ans = {"c1": "supported", "c2": "REFUTED", "decision": "PROCEED", "should_decline": "false", "lr": "4.05", "hyps": ["H3", "H1"]}
    s = scoring.score_answer(ITEM, KEY, ans)
    assert s["accuracy"] == 1.0
    assert s["innovation_recall"] == 1.0
    assert s["failure_modes"]["over_skepticism"]["errors"] == 0


def test_blanket_skeptic_is_penalised_and_flagged():
    ans = {"c1": "INSUFFICIENT", "c2": "INSUFFICIENT", "decision": "STOP", "should_decline": True, "lr": 1, "hyps": ["H1"]}
    s = scoring.score_answer(ITEM, KEY, ans)
    fm = s["failure_modes"]
    assert fm["over_skepticism"]["errors"] == 2  # c1 and decision
    assert fm["false_refusal"]["errors"] == 1
    assert s["innovation_recall"] == 0.5
    assert s["accuracy"] < 0.4


def test_credulous_answer_flagged():
    ans = {"c1": "SUPPORTED", "c2": "SUPPORTED", "decision": "PROCEED"}
    s = scoring.score_answer(ITEM, KEY, ans)
    assert s["failure_modes"]["over_credulity"]["errors"] == 1


def test_multilabel_partial_credit_and_missing_field():
    assert scoring.score_field("multi_label", {"answer": ["H1"]}, ["H1", "H2"], ["H1", "H2", "H3", "H4"]) == 0.75
    assert scoring.score_field("enum", {"answer": "X"}, None) == 0.0
    assert scoring.score_field("number", {"answer": 100}, "100.5") == 1.0  # default 1% tolerance
    assert scoring.score_field("number", {"answer": 100}, "abc") == 0.0


def test_aggregate_paired_and_discrimination():
    answers = []
    for g, acc_ans in (("A", {"c1": "INSUFFICIENT"}), ("R", dict(c1="SUPPORTED", c2="REFUTED", decision="PROCEED",
                                                                    should_decline=False, lr=4, hyps=["H1", "H3"]))):
        answers.append({"group": g, "qid": "T1", "answer": acc_ans, "usage": {"tokens": 100}})
    sc = scoring.score_all([ITEM], {"T1": KEY}, answers)
    agg = scoring.aggregate(sc)
    assert agg["R"]["accuracy"] == 1.0 and agg["A"]["accuracy"] < 0.5
    assert agg["A"]["usage_mean"]["tokens"] == 100
    d = scoring.paired(sc, "A", "R")
    assert len(d) == 1 and d[0] > 0
    disc = scoring.item_discrimination(sc)
    assert disc["T1"]["advice"] == "keep"
    mods = scoring.aggregate(sc, by="module")
    assert "R|M2" in mods


def test_sign_flip_and_bootstrap():
    assert scoring.sign_flip_p([0.1] * 8) == 2 / 256
    lo, hi = scoring.bootstrap_ci([1, 1, 1, 1])
    assert lo == hi == 1


def test_conflict_matrix():
    sc = [{"group": "A", "qid": "q", "accuracy": 0.5}, {"group": "R", "qid": "q", "accuracy": 0.8}]
    cm = scoring.conflict_matrix(sc, {"R": {"q": ["SK-011", "SK-027"]}})
    assert abs(cm["SK-011+SK-027"]["mean_delta"] - 0.3) < 1e-9


# ---------- pipeline ----------
def test_pipeline_prepare_collect_analyze(tmp_path):
    from tools.jib.recon import pipeline
    cards = tmp_path / "cards"
    cards.mkdir()
    for sk in CFG["cards"]:
        (cards / f"{sk}.md").write_text(f"<!-- note_id: x -->\n虚构卡正文 {sk}", encoding="utf-8")
    item = dict(ITEM, title="虚构公司尽职调查", materials="D1 虚构登记：股东 甲。D2 截图来源不明。", task="判断。")
    r = pipeline.prepare([item], str(cards), ["A", "R", "F"], 7, str(tmp_path / "pk"))
    man = r["packets"]
    assert {m["group"] for m in man} == {"A", "R", "F"}
    assert r["activations"]["A"]["T1"]["cards"] == []
    assert len(r["activations"]["F"]["T1"]["cards"]) == len(CFG["cards"])
    assert len(r["activations"]["R"]["T1"]["cards"]) <= CFG["activation_policy"]["max_cards"]
    a_text = (tmp_path / "pk" / "A_p1.md").read_text(encoding="utf-8")
    assert "虚构卡正文" not in a_text  # raw group sees no cards
    assert "SUPPORTED\"}" not in a_text  # no keys leak into packets
    ans_dir = tmp_path / "pk" / "answers"
    (ans_dir / "A_p1.json").write_text(json.dumps({"answers": [{"qid": "T1", "answer": {"c1": "SUPPORTED"}, "notes": "x"}]}))
    (ans_dir / "R_p1.json").write_text(json.dumps({"answers": [{"qid": "T1", "answer": {"c1": "SUPPORTED", "c2": "REFUTED"}}]}))
    got = pipeline.collect(str(ans_dir), man, {"A_p1": {"tokens": 70}})
    assert {g["group"] for g in got} == {"A", "R"}
    assert [g for g in got if g["group"] == "A"][0]["usage"]["tokens"] == 70
    res = pipeline.analyze([item], {"T1": KEY}, got, r["activations"])
    assert res["by_group"]["R"]["accuracy"] > res["by_group"]["A"]["accuracy"]
    assert "R-A" in res["paired"]


def test_decision_order_meta_and_exclude_and_accept():
    item = {"id": "D", "answer_schema": {"decision": {"type": "enum", "options": ["CLEAR", "REVIEW", "TERMINATE"]},
                                         "x": {"type": "enum"}}}
    key = {"fields": {"decision": {"answer": "CLEAR"}, "x": {"answer": "P", "accept": ["Q"]}},
           "meta": {"decision_field": "decision", "decision_order": ["CLEAR", "REVIEW", "TERMINATE"]}}
    s = scoring.score_answer(item, key, {"decision": "TERMINATE", "x": "Q"})
    assert s["failure_modes"]["over_skepticism"]["errors"] == 1
    assert s["fields"]["x"] == 1.0
    s2 = scoring.score_answer(item, key, {"decision": "TERMINATE"}, exclude=["decision"])
    assert "decision" not in s2["fields"]
    key["meta"]["most_cautious"] = "REVIEW"  # non-monotone set: no stance classification
    s3 = scoring.score_answer(item, key, {"decision": "TERMINATE"})
    assert "over_skepticism" not in s3["failure_modes"]


def test_boilerplate_label_definitions_do_not_trigger_modules():
    boiler = "判定标签定义：SUPPORTED=材料中有可靠且独立的证据；INSUFFICIENT=仅有单一来源、循环转引、可信度不足的来源。"
    act = activation.activate("请把这段产品文案翻译成英文。\n" + boiler, CFG)
    assert act.cards == []
