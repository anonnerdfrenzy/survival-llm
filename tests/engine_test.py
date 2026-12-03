"""The engine choice and the Ollama adapters, with no LM Studio and no Ollama running.

Covers which engine settings.json and SURVIVAL_LLM_ENGINE pick, how /api/tags and /api/show become the model
record the rest of the app already reads, how a pull's per-file progress adds up, and how /api/chat lines
become the chunks chat_events() already consumes.

Usage: .venv/bin/python tests/engine_test.py
"""
import io
import json
import os
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="engine-test-")
os.environ["SURVIVAL_LLM_APP_DIR"] = TMP
os.environ["SURVIVAL_LLM_ENGINE"] = "lmstudio"
os.environ["LMSTUDIO_HOST"] = "127.0.0.1:9"
os.environ["OLLAMA_HOST"] = "127.0.0.1:9"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import core  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


def settings(data):
    with open(os.path.join(TMP, "settings.json"), "w", encoding="utf-8") as f:
        json.dump(data, f)


# ---------- which engine, and which host ----------
os.environ.pop("SURVIVAL_LLM_ENGINE", None)
check("no setting: Ollama", core.engine_name() == "ollama" and core.engine_label() == "Ollama")
settings({"engine": "lmstudio"})
check("settings.json can pick LM Studio", core.engine_name() == "lmstudio" and core.engine_label() == "LM Studio")
settings({"engine": "ollama"})
check("settings.json picks Ollama", core.engine_name() == "ollama" and core.engine_label() == "Ollama")
settings({"engine": "something-else"})
check("an unknown setting stays Ollama", core.engine_name() == "ollama")
os.environ["SURVIVAL_LLM_ENGINE"] = "ollama"
check("SURVIVAL_LLM_ENGINE overrides the file", core.engine_name() == "ollama")
os.environ["OLLAMA_HOST"] = "http://127.0.0.1:11434/"
check("OLLAMA_HOST may be a full URL", core.host() == "http://127.0.0.1:11434")
os.environ["SURVIVAL_LLM_ENGINE"] = "lmstudio"
os.environ["LMSTUDIO_HOST"] = "127.0.0.1:1234"
check("LM Studio's host is its own", core.host() == "http://127.0.0.1:1234")
os.environ["LMSTUDIO_HOST"] = "127.0.0.1:9"

# ---------- /api/tags and /api/show ----------
SHOWS = {
    "gemma4:latest": {
        "capabilities": ["completion", "tools", "thinking"],
        "details": {"family": "gemma4"},
        "model_info": {"gemma4.context_length": 131072},
    },
    "qwen3.8:27b": {
        "capabilities": ["completion", "tools", "thinking"],
        "thinking": {"values": ["low", "medium", "high", "max"]},
        "details": {"family": "qwen3"},
        "model_info": {"qwen3.context_length": 40960},
    },
}


def fake_open(path, body=None, timeout=900):
    if path == "/api/tags":
        payload = {"models": [
            {"name": "gemma4:latest", "details": {"family": "gemma4"}},
            {"name": "nomic-embed-text:latest", "details": {"family": "nomic-bert"}},
            {"name": "qwen3.8:27b", "details": {"family": "qwen3"}},
        ]}
    elif path == "/api/show":
        payload = SHOWS.get((body or {}).get("model"), {})
    else:
        raise OSError("no server")
    return io.BytesIO(json.dumps(payload).encode())


os.environ["SURVIVAL_LLM_ENGINE"] = "ollama"
core.clear_engine_cache()
core._open = fake_open
names = core.installed_models()
check("Ollama tags become the installed chat models", names == ["gemma4:latest", "qwen3.8:27b"], names)
gemma = core.model_record("gemma4:latest")
check("a thinking capability with no levels is the on toggle, and tools are tools",
      gemma["capabilities"].get("trained_for_tool_use") is True
      and gemma["capabilities"]["reasoning"]["allowed_options"] == ["on"]
      and gemma["max_context_length"] == 131072, gemma)
check("the chat still loads at 32,768 when the model allows more", core.context_length("gemma4:latest") == 32768)
check("a model that only lists thinking off does not reason",
      core.reasoning_options({"thinking": {"values": [False]}, "capabilities": ["thinking"]}) == [])
check("true is on, and max is the no-limit effort",
      core.reasoning_options({"thinking": {"values": [False, True, "low", "max"]}}) == ["off", "on", "low", "xhigh"])
qwen = core.record_from_show("qwen3.8:27b", SHOWS["qwen3.8:27b"])
check("named thinking levels are the options think_setting already reads",
      qwen["capabilities"]["reasoning"]["allowed_options"] == ["low", "medium", "high", "xhigh"], qwen)
check("Off stays off even when the model lists low",
      core.think_setting("qwen3.8:27b", {"thinking"}, "off") == "off")
check("a toggle-only model thinks at medium",
      core.think_setting("gemma4:latest", {"thinking"}, "short") == "medium")

# ---------- pull progress ----------
layers = {}
check("a status line with no sizes adds nothing",
      core.ollama_pull_progress(layers, {"status": "pulling manifest"}) is None and layers == {})
first = core.ollama_pull_progress(layers, {"digest": "a", "completed": 40, "total": 100})
second = core.ollama_pull_progress(layers, {"digest": "b", "completed": 10, "total": 50})
check("each file's progress is added, so the bar does not jump back", first == (40, 100) and second == (50, 150),
      (first, second))
again = core.ollama_pull_progress(layers, {"digest": "a", "completed": 100, "total": 100})
check("a later report for the same file replaces that file", again == (110, 150), again)
try:
    core.ollama_pull_progress(layers, {"error": "model not found"})
    check("an error line fails the download", False)
except RuntimeError as exc:
    check("an error line fails the download", str(exc) == "Download failed: model not found", exc)

# ---------- /api/chat chunks, and the request that produces them ----------
check("Off and the forced answer-now round do not think",
      core.ollama_think(False, {"low", "on"}) is False and core.ollama_think("off", {"on"}) is False)
check("a listed level is sent by name", core.ollama_think("high", {"low", "medium", "high"}) == "high")
check("a boolean thinking toggle is true", core.ollama_think("medium", {"on", "off"}) is True)
check("Ollama's max is its name for no limit", core.ollama_think("xhigh", {"max"}) == "max")

sent = {}


class FakeChat:
    def __iter__(self):
        yield b'{"message":{"thinking":"Look "}}\n'
        yield b'{"message":{"content":"Boil water."}}\n'
        yield (b'{"message":{"tool_calls":[{"function":{"name":"search_library",'
                b'"arguments":{"query":"water"}}}]},"done":true,"done_reason":"stop",'
                b'"eval_count":12,"eval_duration":2000000000}\n')

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def fake_post(path, body, stream=False):
    sent["path"], sent["body"] = path, body
    return FakeChat()


core._post = fake_post
stored = [
    {"role": "system", "content": "Be brief."},
    {"role": "user", "content": "How do I purify water?"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "search_library", "arguments": '{"query":"water"}'}}]},
    {"role": "tool", "tool_name": "search_library", "content": "boil it"},
]
chunks = list(core._stream("gemma4:latest", stored, core.TOOLS, "medium", {"temperature": 0.7, "num_predict": 64}))
body = sent["body"]
check("Ollama chat is the native endpoint, with the loaded context and keep-alive",
      sent["path"] == "/api/chat" and body["options"]["num_ctx"] == 32768 and body["keep_alive"] == "15m"
      and body["options"]["temperature"] == 0.7 and body["options"]["num_predict"] == 64, body)
check("a toggle-only model is asked to think with true, and the tools go with the request",
      body["think"] is True and body["tools"] == core.TOOLS)
tool_msg = body["messages"][2]
check("tool arguments are objects, and the tool result keeps its name",
      tool_msg["tool_calls"][0]["function"]["arguments"] == {"query": "water"}
      and body["messages"][3] == {"role": "tool", "tool_name": "search_library", "content": "boil it"},
      body["messages"])
check("thinking, the answer and a tool call arrive as the chunks chat already reads",
      chunks[0] == {"message": {"thinking": "Look "}}
      and chunks[1] == {"message": {"content": "Boil water."}}
      and chunks[2]["done"] is True and chunks[2]["eval_count"] == 12 and chunks[2]["eval_duration"] == 2000000000
      and chunks[2]["message"]["tool_calls"] == [
          {"function": {"name": "search_library", "arguments": '{"query": "water"}'}}], chunks)

# The same chunks, fed through chat_events, become the events the page shows.
def scripted(model, messages, tools, think, options):
    yield from chunks


core._stream = scripted
events = list(core.chat_events("gemma4:latest", None, [{"role": "user", "content": "How do I purify water?"}],
                               caps=set(), length="normal"))
kinds = [ev["type"] for ev in events]
check("those chunks become a thought, the answer text, and a finished turn",
      kinds[:2] == ["thinking", "token"] and events[0]["text"] == "Look " and events[1]["text"] == "Boil water."
      and kinds[-1] == "done" and events[-1]["tokens"] == 12, events)

# Answer-now (think False) sends false even for a model that otherwise thinks.
sent.clear()
core._post = fake_post
list(core._stream_ollama("gemma4:latest", [{"role": "user", "content": "hi"}], None, False, {}))
check("the forced answer-now round sends think false", sent["body"]["think"] is False, sent.get("body"))

# ---------- the catalog offers an Ollama tag only when the row has one ----------
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import server  # noqa: E402

check("an Ollama tag and the LM Studio id are the same catalog model",
      server.catalog_entry("granite4.2:8b")["key"] == "granite-8b"
      and server.catalog_entry("gemma4")["key"] == "gemma-e4b")
os.environ["SURVIVAL_LLM_ENGINE"] = "ollama"
offered = {row["key"]: row["model"] for row in server.machine_catalog([])}
check("Ollama downloads the library tag for this computer",
      offered.get("granite-8b") == "granite4.2:8b" and offered.get("gemma-e4b") == "gemma4:latest", offered)
extra = {"key": "no-tag", "name": "No tag", "maker": "Test", "min_ram": 1, "model": "publisher/no-tag", "gb": 1,
         "blurb": {"mac": "none", "win": "none"}}
server.CATALOG.append(extra)
for key in server.PREFERENCE:
    server.PREFERENCE[key] = [*server.PREFERENCE[key], "no-tag"]
skipped = {row["key"] for row in server.machine_catalog(["publisher/no-tag"])}
check("a recommended model with no Ollama tag is not offered as a download", "no-tag" not in skipped, skipped)
os.environ["SURVIVAL_LLM_ENGINE"] = "lmstudio"
lms = {row["key"]: row["model"] for row in server.machine_catalog([])}
check("LM Studio still downloads its own catalog id", "huggingface.co" in lms.get("granite-8b", ""), lms.get("granite-8b"))

print(f"\n{len(FAILS)} failed" if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
