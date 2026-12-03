"""The LM Studio chat adapter: a recorded /v1/chat/completions SSE body becomes the chunks the rest of the app
already understands, and the conversation is sent back as OpenAI messages without changing the stored shape.

Usage: .venv/bin/python tests/lmstudio_test.py"""
import os
import sys

os.environ.setdefault("LMSTUDIO_HOST", "127.0.0.1:9")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import core  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


# One completion: reasoning, answer text, a tool call split across deltas, then a length stop.
SSE = [
    'data: {"choices":[{"delta":{"reasoning_content":"Look "}}]}',
    'data: {"choices":[{"delta":{"reasoning":"it up."}}]}',
    'data: {"choices":[{"delta":{"content":"Boil water."}}]}',
    'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"id":"call_abc","function":{"name":"search_","arguments":""}}]}}]}',
    'data: {"choices":[{"delta":{"tool_calls":[{"index":0,"function":{"name":"library","arguments":"{\\"query\\":"}}]}}]}',
    'data: {"choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"function":{"arguments":"\\"water\\"}"}}]},"finish_reason":"length"}],"usage":{"completion_tokens":17}}',
    "data: [DONE]",
    'data: {"choices":[{"delta":{"content":"ignored after done"}}]}',
]
chunks = list(core.chat_chunks(SSE))
check("reasoning and content stream as they arrive",
      chunks[:3] == [{"message": {"thinking": "Look "}}, {"message": {"thinking": "it up."}},
                     {"message": {"content": "Boil water."}}], chunks[:3])
done = chunks[-1]
check("the stream ends once, after [DONE]", len(chunks) == 4 and done.get("done") is True, chunks)
check("a split tool call is one complete call on the finished chunk",
      done.get("message", {}).get("tool_calls") == [
          {"id": "call_abc", "function": {"name": "search_library", "arguments": '{"query":"water"}'}}], done)
check("finish_reason length and completion_tokens become done_reason and eval_count",
      done.get("done_reason") == "length" and done.get("eval_count") == 17, done)

# The stored chat stays in the app's shape; the request gets ids and tool_call_id.
stored = [
    {"role": "user", "content": "How do I purify water?"},
    {"role": "assistant", "content": "", "tool_calls": [
        {"function": {"name": "search_library", "arguments": {"query": "water"}}}]},
    {"role": "tool", "tool_name": "search_library", "content": "found a passage"},
]
sent = core.openai_messages(stored)
cid = stored[1]["tool_calls"][0].get("id")
check("a missing tool-call id is filled in on the stored call", isinstance(cid, str) and cid.startswith("call_"), cid)
check("the request pairs the tool result with that id",
      sent[1]["tool_calls"][0]["id"] == cid and sent[2] == {"role": "tool", "tool_call_id": cid,
                                                             "content": "found a passage"}, sent)
check("the stored tool result keeps its own shape", stored[2].get("tool_name") == "search_library" and "tool_call_id" not in stored[2])

check("a catalog id, a Hugging Face link and a listed key for Granite are the same model",
      core.same_model("https://huggingface.co/lmstudio-community/granite-4.2-8b-GGUF", "granite-4.2-8b")
      and core.same_model("qwen/qwen3.8-27b", "qwen/qwen3.8-27b@q4"))
check("different models stay different", not core.same_model("google/gemma-4-e4b", "granite-4.2-8b"))
check("a listed key with a publisher and a size is the catalog model",
      core.same_model("nvidia/nemotron-3.5-lightning", "nvidia-nemotron-3.5-lightning-30b-a3b"))
check("Nemotron Super and Lightning stay different",
      not core.same_model("nvidia/nemotron-3.5-super-vl", "nvidia-nemotron-3.5-lightning-30b-a3b"))

print(f"\n{len(FAILS)} failed" if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
