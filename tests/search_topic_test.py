"""Checks the search tool's topic: a value outside the list (gpt-oss sent source names such as "Ready.gov") searches
everything instead of matching nothing, an empty search gives one message whatever the topic, and the tool's
description lists the topics. No Ollama and no library: a fake library records the topic it was asked for.

Usage: .venv/bin/python tests/search_topic_test.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import core  # noqa: E402
from library.search import TOPICS  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


class FakeLibrary:
    def __init__(self, hits):
        self.hits, self.topics = hits, []

    def search(self, query, topic=None, limit=8):
        self.topics.append(topic)
        return self.hits


HIT = [{"id": 7, "title": "Generators", "source": "Ready.gov", "official": True, "snippet": "Outdoors only."}]

for sent, used in [("Ready.gov", "any"), ("WikiMed", "any"), ("emergency", "emergency"), ("Medical", "medical"), (" howto ", "howto"),
                   (None, "any"), ("", "any")]:
    lib = FakeLibrary(HIT)
    text, event = core.run_tool(lib, "search_library", {"query": "generator", "topic": sent})
    check(f"topic {sent!r} searches as {used!r}", lib.topics == [used] and event["topic"] == used,
          f"searched {lib.topics}, event {event['topic']}")
    check(f"topic {sent!r} still returns the hits", "[id 7] Generators" in text, text)

# An empty topic search already means the whole library had nothing, so the message doesn't suggest another topic.
for sent in ("medical", "Ready.gov"):
    text, _ = core.run_tool(FakeLibrary([]), "search_library", {"query": "generator", "topic": sent})
    check(f"an empty search with topic {sent!r} gives the plain message",
          text == "No results. Try different or fewer keywords.", text)

spec = next(t for t in core.TOOLS if t["function"]["name"] == "search_library")["function"]["parameters"]
desc = spec["properties"]["topic"]["description"]
check("the topic description lists every topic", all(t in desc for t in TOPICS), desc)

print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
