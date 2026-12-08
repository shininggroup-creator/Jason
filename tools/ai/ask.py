#!/usr/bin/env python3
"""Jason AI 团队统一调用入口：在一个对话窗口里直接调用 10 个 AI。

用法：
  python3 tools/ai/ask.py list                       # 列出可用 AI
  python3 tools/ai/ask.py deepseek "问题"             # 问单个 AI
  python3 tools/ai/ask.py kimi,qwen,gemini "问题"     # 问多个（并行）
  python3 tools/ai/ask.py all "问题"                  # 10 个全问（并行）
  echo "长文本" | python3 tools/ai/ask.py kimi -      # 从标准输入读问题
  可选：--model 指定模型  --max-tokens N  --system "系统提示"  --json 输出 JSON

凭证：只从环境变量读取（见 PROVIDERS 中的 key_env），绝不写进仓库。
在 Claude Code 云端会话中，代理会自动注入凭证，不需要设置环境变量。
花钱规则：每次调用都按 token 计费，批量或长文本调用前须 Jason 确认预算（AGENTS.md 第 8 条）。
"""
import argparse
import os
import sys as _sys

# 以脚本方式运行（python3 tools/ai/ask.py）时，把仓库根目录加入路径，以便使用中文提示模块
_sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import tools.jib.zh_cli  # noqa: E402,F401  argparse 提示改为中文
from tools.jib.zh_cli import zh_json  # noqa: E402
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

ARK_CN = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"

# name: (中文名, 分工, endpoint, 默认模型, 凭证环境变量, token 参数名或接口类型)
# 接口类型：gemini = Google 原生 generateContent；responses = Perplexity Agent API；其余为 OpenAI 兼容 chat/completions
PROVIDERS = {
    "chatgpt":    ("ChatGPT",        "功能开发、脚本、测试",        "https://api.openai.com/v1/chat/completions",                         "gpt-5.5",                   "OPENAI_API_KEY",     "max_completion_tokens"),
    "gemini":     ("Gemini",         "实时搜索、竞品、PR 审查",      "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", "gemini-3.8-flash", "GEMINI_API_KEY", "gemini"),
    "deepseek":   ("DeepSeek",       "推理与测算（数字以它为准）",   "https://api.deepseek.com/chat/completions",                          "deepseek-v4-pro",           "DEEPSEEK_API_KEY",   "max_tokens"),
    "kimi":       ("Kimi",           "超长文档、深度研究、压缩",     "https://api.moonshot.ai/v1/chat/completions",                        "kimi-k3.1-pro",             "MOONSHOT_API_KEY",   "max_tokens"),
    "doubao":     ("豆包",           "多模态、中文日常",             ARK_CN,                                                               "doubao-seed-2-1-turbo-260628","ARK_API_KEY",        "max_tokens"),
    "qwen":       ("千问 Qwen",      "文案、翻译、高频编码",         ARK_CN,                                                               "qwen3-32b-20250429",        "ARK_API_KEY",        "max_tokens"),
    "glm":        ("智谱 GLM",       "中文推理、第二意见",           ARK_CN,                                                               "glm-5-4-261123",            "ARK_API_KEY",        "max_tokens"),
    "grok":       ("Grok",           "实时 X/网络信息、第二意见",    "https://api.x.ai/v1/chat/completions",                               "grok-4.7",                  "XAI_API_KEY",        "max_tokens"),
    "minimax":    ("MiniMax",        "长文本、语音相关",             "https://api.minimax.io/v1/chat/completions",                         "MiniMax-M4",                "MINIMAX_API_KEY",    "max_tokens"),
    "perplexity": ("Perplexity",     "带引用的联网检索",             "https://api.perplexity.ai/v1/responses",                             "perplexity/sonar",          "PERPLEXITY_API_KEY", "responses"),
}
TEAM_ORDER = list(PROVIDERS)


def ask(name, prompt, model=None, max_tokens=1024, system=None, timeout=180):
    cn, _, url, default_model, key_env, tok_param = PROVIDERS[name]
    key = os.environ.get(key_env, "proxy-injected")  # 云端会话由代理替换
    model = model or default_model
    t0 = time.time()
    try:
        if tok_param == "gemini":
            body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"maxOutputTokens": max_tokens}}
            if system:
                body["systemInstruction"] = {"parts": [{"text": system}]}
            r = requests.post(url.format(model=model), json=body, timeout=timeout,
                              headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        elif tok_param == "responses":
            body = {"model": model, "input": prompt, "max_output_tokens": max_tokens}
            if system:
                body["instructions"] = system
            r = requests.post(url, json=body, timeout=timeout,
                              headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        else:
            msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
            body = {"model": model, "messages": msgs, tok_param: max_tokens}
            r = requests.post(url, json=body, timeout=timeout,
                              headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {"raw": r.text[:500]}
        if r.status_code != 200:
            return {"ai": name, "name": cn, "ok": False, "status": r.status_code, "error": json.dumps(data, ensure_ascii=False)[:500]}
        citations = None
        if tok_param == "gemini":
            parts = data["candidates"][0].get("content", {}).get("parts", [])
            answer = "".join(x.get("text", "") for x in parts)
            um = data.get("usageMetadata", {})
            usage = {"total_tokens": um.get("totalTokenCount")}
        elif tok_param == "responses":
            texts, citations = [], []
            for item in data.get("output", []):
                for c in item.get("content", []) or []:
                    if c.get("type") == "output_text":
                        texts.append(c.get("text", ""))
                        citations += [a.get("url") for a in c.get("annotations", []) if a.get("url")]
            answer, usage = "".join(texts), data.get("usage", {})
        else:
            answer, usage = data["choices"][0]["message"].get("content") or "", data.get("usage", {})
            citations = data.get("citations")
        return {"ai": name, "name": cn, "ok": True, "model": data.get("model", model), "answer": answer.strip(),
                "usage": usage, "citations": citations or None, "seconds": round(time.time() - t0, 1)}
    except Exception as e:  # 网络或解析错误
        return {"ai": name, "name": cn, "ok": False, "error": f"{type(e).__name__}: {e}"[:500]}


def main():
    p = argparse.ArgumentParser(description="Jason AI 团队统一调用")
    p.add_argument("targets", help="list | all | 名称，逗号分隔：" + ",".join(TEAM_ORDER))
    p.add_argument("prompt", nargs="?", default=None, help="问题；'-' 表示从标准输入读")
    p.add_argument("--model", help="指定模型（只能和单个 AI 一起用）")
    p.add_argument("--max-tokens", type=int, default=1024, help="回答的最大 token 数")
    p.add_argument("--system", help="系统提示词")
    p.add_argument("--json", action="store_true", help="以 JSON 输出")
    a = p.parse_args()

    if a.targets == "list":
        for k, v in PROVIDERS.items():
            print(f"{k:11s} {v[0]:10s} {v[3]:28s} {v[1]}")
        return
    names = TEAM_ORDER if a.targets == "all" else [t.strip() for t in a.targets.split(",")]
    bad = [n for n in names if n not in PROVIDERS]
    if bad:
        sys.exit(f"未知 AI：{bad}；可用：{TEAM_ORDER}")
    prompt = sys.stdin.read() if a.prompt in (None, "-") else a.prompt
    if len(names) > 1 and a.model:
        sys.exit("--model 只能和单个 AI 一起用")

    with ThreadPoolExecutor(max_workers=len(names)) as ex:
        results = list(ex.map(lambda n: ask(n, prompt, a.model, a.max_tokens, a.system), names))
    if a.json:
        print(zh_json(results, ensure_ascii=False, indent=2))
        return
    for r in results:
        head = f"===== {r['name']} ({r.get('model', '')}) "
        if r["ok"]:
            u = r.get("usage") or {}
            print(f"{head}耗时 {r['seconds']} 秒，tokens {u.get('total_tokens', '?')}\n{r['answer']}\n")
            if r.get("citations"):
                print("引用：", *r["citations"][:8], sep="\n  ")
        else:
            print(f"{head}失败 {r.get('status', '')}\n{r['error']}\n")


if __name__ == "__main__":
    main()
