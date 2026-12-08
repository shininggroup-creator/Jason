"""Split the sealed exam into one file per question and write per-job answer prompts.
usage: EXAM_DIR=<dir> python3 -m tools.jib.exam001.prep <kbsearch_cmd>"""
import hashlib
import json
import os
import random
import sys
from tools.jib.zh_cli import zh_json

FORBID_Q = ("expected", "answer", "reference", "anchors", "deductions", "solution")

COMMON = """你是一名考生，正在参加一场能力实战考试。全程中文，JSON 键名用英文。
题目文件：{QFILE}（一道题，JSON）。请独立完成。
本组可用资源：{RES}

规则（违反即作废）：
- 只允许读取题目文件和上面列出的本组资源；只允许写入答卷文件 {AFILE}（可在 {WORK} 下写计算脚本）。
- 禁止读取任何其他文件或目录（包括 {EXAM_DIR} 下的 sealed、run、grading、score，以及仓库 /home/user/Jason 的其他文件）。
- 禁止联网（WebFetch、WebSearch、firecrawl 等），禁止调用得到大脑（GetNote）工具，禁止启动子任务。工具调用总数不超过 20 次。
- 题目可能含干扰信息、证据不足、错误假设或不适用的思维模型。证据不足时要明确指出并说明需要补充什么；不适用的方法要拒绝套用并说明原因。不要编造题目中没有的数据或来源。

答卷：写一个 JSON 对象到 {AFILE}：
{{"qid":"…","choices":{{"c1":"B"}},"numbers":{{"n1":12.5}},"decisions":{{"s1":"support"}},"refuse":{{"r1":true}},"text":"完整文字作答：推理过程、结论、需要补充的证据"}}
- 只填写题目 answer_spec 中出现的字段；choices 只写字母；numbers 只写纯数值（单位按题目要求）；refuse 写 true/false。
写完用 python3 检查 JSON 合法。最后只回复一行：qid 和答卷路径。"""

RES = {"A": "无（只凭你自己的能力作答；不得使用任何知识库、技能卡或检索工具）。",
       "B": ("Jason 学习知识库与技能卡（Skill）。检索命令：bash {KB} \"关键词\" [条数]，返回知识库中最相关的技能卡和资料笔记全文；"
             "技能卡目录可读 /home/user/Jason/docs/jib/skill-card-index.md。建议先检索与本题相关的方法卡和资料，再结合作答。")}


def main(kb_cmd):
    d = os.environ["EXAM_DIR"]
    qs = [json.loads(l) for l in open(os.path.join(d, "pub", "questions.jsonl"), encoding="utf-8") if l.strip()]
    for q in qs:
        bad = [k for k in FORBID_Q if k in json.dumps(q, ensure_ascii=False)]
        if any(k in q for k in FORBID_Q) or any(k in q.get("answer_spec", {}) for k in FORBID_Q):
            raise SystemExit("题目里带有答案字段：%s %s" % (q["qid"], bad))
        p = os.path.join(d, "pub", "q", q["qid"] + ".json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(q, f, ensure_ascii=False, indent=1)
        os.chmod(p, 0o600)
    jobs = [{"qid": q["qid"], "group": g} for q in qs for g in ("A", "B")]
    random.Random(20261208).shuffle(jobs)
    for j in jobs:
        w = os.path.join(d, "run", j["group"], "work_" + j["qid"])
        os.makedirs(w, exist_ok=True)
        j["afile"] = os.path.join(d, "run", j["group"], j["qid"] + ".json")
        j["prompt"] = COMMON.format(QFILE=os.path.join(d, "pub", "q", j["qid"] + ".json"),
                                    RES=RES[j["group"]].format(KB=kb_cmd), AFILE=j["afile"], WORK=w, EXAM_DIR=d)
    with open(os.path.join(d, "jobs.json"), "w", encoding="utf-8") as f:
        json.dump(jobs, f, ensure_ascii=False, indent=1)
    base = {g: hashlib.sha256(COMMON.encode()).hexdigest()[:12] for g in "AB"}
    print(zh_json({"questions": len(qs), "jobs": len(jobs), "base_prompt_sha": base}))


if __name__ == "__main__":
    main(sys.argv[1])
