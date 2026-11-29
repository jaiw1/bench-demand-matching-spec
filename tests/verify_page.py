"""Check the published page against the engine output, independently of build.py's templates.
Every decision-table row must equal an engine decision; workflow counts must equal engine counts;
labels and caveats must be present. Exits 1 on any failure."""
import html, json, os, re, sys
from collections import Counter
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
raw = open(os.path.join(ROOT, "docs", "index.html")).read()
text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<style.*?</style>", "", raw, flags=re.S))))
R = json.load(open(os.path.join(ROOT, "results", "decisions.json")))
fx = json.load(open(os.path.join(ROOT, "fixture", "fixture.json")))
name = {p["id"]: p["name"].replace(" (fictional)", "") for p in fx["people"]}
fails = []
tbody = re.search(r'<table class="dt">.*?<tbody>(.*?)</tbody>', raw, re.S).group(1)
rows = re.findall(r'<tr class="(\w+)"><td class=mono>(\w+)</td><td>([^<]+)</td><td><span class="pill \w+">(\w+)</span>', tbody)
pairs = {(p["demand"], name[p["person"]]): p["outcome"] for p in R["pairs"]}
for cls, d, n, o in rows:
    if n == "–":
        if R["demands"][d]["status"] != "HOLD" or o.upper() != "HOLD":
            fails.append(f"request row {d} wrong")
    elif pairs.get((d, n)) != o.upper() or cls != o.lower():
        fails.append(f"row {d} {n}: page {o}, engine {pairs.get((d, n))}")
shown = {(d, n) for _, d, n, _ in rows if n != "–"}
hidden = [k for k, p in pairs.items() if k not in shown]
skill = sum(1 for p in R["pairs"] if p["primary"] == "SKILL_MISSING")
if len(hidden) != skill or any(next(p for p in R["pairs"] if (p["demand"], name[p["person"]]) == k)["primary"] != "SKILL_MISSING" for k in hidden):
    fails.append("rows left out of the table are not exactly the skill rejects")
c = Counter(p["outcome"] for p in R["pairs"])
held = sum(v["status"] == "HOLD" for v in R["demands"].values())
for s in [f"{len(fx['demands'])} requests", f"{held} held", f"{c['REJECT']} of {len(R['pairs'])} pairs rejected", f"{c['HOLD']} held",
          f"{len(R['proposals'])} proposed", f"from {c['MATCH']} matches", f"Not shown: {skill} pairs",
          f"{len(R['proposals'])} of {sum(v['status']=='OPEN' for v in R['demands'].values())} open requests",
          "PROPOSED REQUIREMENTS · SYNTHETIC EXAMPLE", "Not Prismforce's product requirements or internals", "Fictional firm, clients and people"]:
    if s not in text:
        fails.append(f"missing on page: {s}")
if "D3" in {p["demand"] for p in R["proposals"]}:
    fails.append("page says D3 gets no proposal but engine proposed one")
for q in re.findall(r"<q>(.*?)</q>", raw):
    src = open(os.path.join(ROOT, "src", "jd.html" if "Vertical" in q else "home.html"), errors="ignore").read()
    if html.unescape(q) not in html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", src))):
        fails.append(f"quote not found in source: {q}")
if fails:
    print("FAILED"); [print(" -", f) for f in fails]; sys.exit(1)
print(f"OK: {len(rows)} table rows match the engine, {skill} hidden rows are all skill rejects, workflow counts match, quotes found in sources, labels present")
