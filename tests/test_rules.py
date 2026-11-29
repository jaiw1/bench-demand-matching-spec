"""Run the engine on the fixture and check it against tests/expected.json plus invariants.
Exits 1 on any failure. Usage: python3 tests/test_rules.py"""
import json, os, sys
from collections import Counter
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import match

fx = json.load(open(os.path.join(ROOT, "fixture", "fixture.json")))
exp = json.load(open(os.path.join(ROOT, "tests", "expected.json")))
r = match.run(fx)
fails, n = [], 0
for did, e in exp["demands"].items():
    n += 1
    got = r["demands"][did]
    if got["status"] != e["status"] or (e.get("code") and got["code"] != e["code"]):
        fails.append(f"{did}: expected {e}, got {got}")
pairs = {(p["demand"], p["person"]): p for p in r["pairs"]}
for e in exp["pairs"]:
    n += 1
    got = pairs.get((e["demand"], e["person"]))
    if not got or got["outcome"] != e["outcome"] or got["primary"] != e["primary"]:
        fails.append(f"{e['demand']}x{e['person']} ({e['ac']}): expected {e['outcome']}/{e['primary']}, got {got and (got['outcome'], got['primary'])}")
props = [{k: p[k] for k in ("demand", "person", "share")} for p in r["proposals"]]
n += 1
if props != exp["proposals"]:
    fails.append(f"proposals: expected {exp['proposals']}, got {props}")
c = Counter(p["outcome"] for p in r["pairs"])
for k in ("MATCH", "HOLD", "REJECT"):
    n += 1
    if c[k] != exp["counts"][k]:
        fails.append(f"count {k}: expected {exp['counts'][k]}, got {c[k]}")
# invariants
open_d = [k for k, v in r["demands"].items() if v["status"] == "OPEN"]
held_d = [k for k, v in r["demands"].items() if v["status"] == "HOLD"]
inv = {
    "evaluated pairs = open demands x people": len(r["pairs"]) == len(open_d) * len(fx["people"]) == exp["counts"]["evaluated_pairs"],
    "held demands never evaluated": not any(p["demand"] in held_d for p in r["pairs"]) and len(held_d) == exp["counts"]["held_demands"],
    "every HOLD has an approver": all(p["approver"] for p in r["pairs"] if p["outcome"] == "HOLD") and all(r["demands"][k]["approver"] for k in held_d),
    "every non-MATCH has a reason": all(p["reasons"] for p in r["pairs"] if p["outcome"] != "MATCH"),
    "MATCH only when no reasons": all(not p["reasons"] and p["score"] is not None for p in r["pairs"] if p["outcome"] == "MATCH"),
    "proposals only from MATCH": all(pairs[(p["demand"], p["person"])]["outcome"] == "MATCH" for p in r["proposals"]),
    "no person over-allocated": all(sum(p["share"] for p in r["proposals"] if p["person"] == q["id"]) <= q["free_share"] + 1e-9 for q in fx["people"]),
    "at most one proposal per demand": max(Counter(p["demand"] for p in r["proposals"]).values()) == 1,
    "engine is deterministic": json.dumps(match.run(fx), sort_keys=True) == json.dumps(r, sort_keys=True),
}
for k, ok in inv.items():
    n += 1
    if not ok:
        fails.append(f"invariant failed: {k}")
os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
json.dump(r, open(os.path.join(ROOT, "results", "decisions.json"), "w"), indent=1)
json.dump({"checks": n, "failures": fails}, open(os.path.join(ROOT, "results", "test_report.json"), "w"), indent=1)
if fails:
    print("FAILED"); [print(" -", f) for f in fails]; sys.exit(1)
print(f"OK: {n} checks passed ({len(exp['pairs'])} pair cases, {len(exp['demands'])} demand cases, 3 counts, 1 proposal set, {len(inv)} invariants)")
