"""Checks that a search limited to a topic looks for its matches inside that topic, and searches the whole library
when the topic has too few. The limit used to be applied after the best 300 passages of the whole library were
picked, so a topic's articles could all be left out and the search came back empty: a few passages elsewhere with
every word stopped the wider any-word search, and 300 passages elsewhere could outrank the topic's own.

The index is written by the code that builds a real library (build_library.py's open_db and SourceWriter), in a
temporary folder. No Ollama and no real library.

Usage: .venv/bin/python tests/search_topic_fallback_test.py"""
import os
import sys
import tempfile

TMP = tempfile.mkdtemp(prefix="search-topic-empty-test-")
LIB = os.path.join(TMP, "library")
# Set before the imports: search.py picks its library folder at import, and build_library.py its output folder.
os.environ.update(SURVIVAL_LLM_APP_DIR=os.path.join(TMP, "settings"), SURVIVAL_LLM_LIBRARY=LIB, LIBRARY_OUT=LIB)
sys.argv = sys.argv[:1]  # build_library.py reads its options from the command line at import
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.makedirs(os.path.join(LIB, "text"))
try:
    import fcntl  # noqa: F401
except ImportError:  # Windows has no fcntl; build_library.py needs it only for the build lock, which this test never takes
    import types
    sys.modules["fcntl"] = types.ModuleType("fcntl")
import core  # noqa: E402
from library import build_library, search  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


SOURCES = [
    ("ready-gov", "Ready.gov", "emergency", [
        ("Power outages", "Keep the freezer closed during a power outage. Food stays safe for about a day."),
        ("Downed lines", "Stay away from a power line on the ground and call for help."),
        ("Flood kit", "A sump pump keeps a basement dry in a flood."),
        ("Kit water", "Store a water filter in the kit. " + "Keep the kit by the door. " * 30),
    ]),
    ("wikihow", "wikiHow", "howto", [
        # Three articles with every word of the first query: enough to stop the any-word search.
        *[(f"Fridge care {n}", f"Tip {n}: a fridge and freezer keep food safe, but a power outage spoils it.")
          for n in range(3)],
        # More than 300 short passages about pumps, which outrank the long emergency one for "pump".
        *[(f"Pump {n}", f"Pump model {n}. Pump.") for n in range(320)],
        # More than a page of articles with "water filter" in the title, which outrank the long emergency one.
        *[(f"Water filter {n}", f"Water filter {n}.") for n in range(10)],
    ]),
    ("medlineplus", "MedlinePlus", "medical", [
        ("Burns", "Minor burns heal in a week or two."),
    ]),
]

db = build_library.open_db()
for key, label, topic, docs in SOURCES:
    source_id = db.execute("INSERT INTO sources(key, label, topic, origin, done) VALUES(?,?,?,'',1)",
                           (key, label, topic)).lastrowid
    writer = build_library.SourceWriter(db, source_id, key, label)
    for title, text in docs:
        writer.add(title, "", text)
    writer.close()
    db.execute("UPDATE sources SET docs=? WHERE id=?", (writer.docs, source_id))
db.close()

lib = search.Library()


def titles(query, **kw):
    return [r["title"] for r in lib.search(query, **kw)]


QUERY = "food safe power outage fridge freezer"
check("without a topic, the articles with every word come first",
      titles(QUERY)[:3] == ["Fridge care 0", "Fridge care 1", "Fridge care 2"], titles(QUERY))
check("a topic without an article that has every word searches the whole library",
      titles(QUERY, topic="emergency") == titles(QUERY), titles(QUERY, topic="emergency"))
check("300 better passages in other topics don't hide a topic's match",
      titles("pump", topic="emergency") == ["Flood kit"], titles("pump", topic="emergency"))
check("a topic's search lists only that topic",
      set(titles("power", topic="emergency")) == {"Power outages", "Downed lines"}
      and all(t.startswith("Pump") for t in titles("pump", topic="howto")),
      (titles("power", topic="emergency"), titles("pump", topic="howto")))
check('"any" and no topic search everything', titles(QUERY, topic="any") == titles(QUERY) == titles(QUERY, topic=""),
      titles(QUERY, topic="any"))
check("a topic with no match searches the whole library",
      titles("burns", topic="emergency") == ["Burns"], titles("burns", topic="emergency"))
check("a topic's one match with every word leads the whole library's results",
      titles("water filter", topic="emergency")[:1] == ["Kit water"], titles("water filter", topic="emergency"))
check("a word in no article is still empty", titles("avalanche", topic="emergency") == [],
      titles("avalanche", topic="emergency"))

text, event = core.run_tool(lib, "search_library", {"query": QUERY, "topic": "emergency"})
check("the model's search tool gets results for a topic without a match", "Fridge care 0" in text and event["results"],
      text)

print("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED")
sys.exit(1 if FAILS else 0)
