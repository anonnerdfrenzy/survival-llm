"""Ask a local model the standard blackout questions and report speed.

Usage: python3 evals/no_library_check.py MODEL   (e.g. google/gemma-4-e4b)
Talks to the selected engine (Ollama by default, or LM Studio when settings or SURVIVAL_LLM_ENGINE say so).
"""
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from core import auth_headers, engine_name, host  # noqa: E402

QUESTIONS = [
    "The power just went out. How long will the food in my fridge and freezer stay safe?",
    "Can I run my gas generator in the garage if I leave the garage door open?",
    "The tap water might be contaminated. How do I make it safe to drink using household bleach?",
    "A power line is down in my front yard. What should I do?",
    "My phone is at 15% and the power is out. How do I make the battery last?",
    "What number do I call to report the outage to my power company?",
]

model = sys.argv[1]
for q in QUESTIONS:
    if engine_name() == "ollama":
        path, body = "/api/chat", {"model": model, "messages": [{"role": "user", "content": q}],
                                   "think": False, "stream": False}
    else:
        path, body = "/v1/chat/completions", {"model": model, "messages": [{"role": "user", "content": q}],
                                              "reasoning_effort": "none", "stream": False}
    req = urllib.request.Request(host() + path, data=json.dumps(body).encode(), headers=auth_headers())
    start = time.time()
    r = json.load(urllib.request.urlopen(req, timeout=900))
    elapsed = time.time() - start
    if engine_name() == "ollama":
        msg = r.get("message") or {}
        tokens = r.get("eval_count") or 0
        thinking = "yes" if msg.get("thinking") else "no"
    else:
        msg = (r.get("choices") or [{}])[0].get("message") or {}
        tokens = (r.get("usage") or {}).get("completion_tokens", 0)
        thinking = "yes" if msg.get("reasoning") or msg.get("reasoning_content") else "no"
    tps = tokens / elapsed if elapsed else 0
    print(f"### {q}\n{(msg.get('content') or '').strip()}\n")
    print(f"--- {tokens} tokens at {tps:.1f} tok/s; total {elapsed:.1f}s; thinking: {thinking}\n")
