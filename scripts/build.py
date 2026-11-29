"""Render docs/index.html from the fixture and the engine's decisions.
Run tests/test_rules.py first; this refuses to build if the tests failed.
Usage: python3 scripts/build.py
"""
import html
import json
import os
import shutil
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
fx = json.load(open(os.path.join(ROOT, "fixture", "fixture.json")))
R = json.load(open(os.path.join(ROOT, "results", "decisions.json")))
T = json.load(open(os.path.join(ROOT, "results", "test_report.json")))
if T["failures"]:
    sys.exit("tests failed; not building")
E = html.escape
people = {p["id"]: p for p in fx["people"]}
dem = {x["id"]: x for x in fx["demands"]}
c = Counter(p["outcome"] for p in R["pairs"])
held = [k for k, v in R["demands"].items() if v["status"] == "HOLD"]
open_d = [k for k, v in R["demands"].items() if v["status"] == "OPEN"]
prop = {p["demand"]: p for p in R["proposals"]}
LABEL = {
    "ALL_RULES_PASS": "All rules pass", "SKILL_MISSING": "Missing must-have skill", "STRETCH_SKILL": "One level short on a must-have",
    "NOT_AVAILABLE": "Free too late", "NO_CAPACITY": "No capacity", "LOCATION": "Wrong city for onsite",
    "TIMEZONE": "Too little overlap", "CLIENT_RULE": "Client rule", "CONFLICT_OF_INTEREST": "Recent competitor employer",
    "STALE_PROFILE": "Skills profile out of date", "SOFT_BOOKED": "Soft-booked elsewhere", "SPLIT_ALLOCATION": "Partial capacity",
    "DUPLICATE_DEMAND": "Duplicate request", "STALE_DEMAND": "Request not reconfirmed",
}

# decision table: every non-skill outcome plus demand-level holds (skill rejects summarised)
rows = []
for did in open_d:
    for p in [x for x in R["pairs"] if x["demand"] == did and x["primary"] != "SKILL_MISSING"]:
        why = "; ".join(r[1] for r in p["reasons"]) if p["reasons"] else f"score {p['score']}"
        nxt = ("Proposed, awaiting resource manager" if prop.get(did, {}).get("person") == p["person"] else "Ranked lower") if p["outcome"] == "MATCH" \
            else (p["approver"] if p["outcome"] == "HOLD" else "Not shown to approvers")
        rows.append((did, people[p["person"]]["name"].replace(" (fictional)", ""), p["outcome"], LABEL[p["primary"]], why, nxt))
skill_rejects = sum(1 for x in R["pairs"] if x["primary"] == "SKILL_MISSING")
for did in held:
    v = R["demands"][did]
    rows.append((did, "–", "HOLD", LABEL[v["code"]], v["detail"], v["approver"]))
trs = "".join(
    f'<tr class="{o.lower()}"><td class=mono>{E(d)}</td><td>{E(n)}</td><td><span class="pill {o.lower()}">{o.title()}</span></td>'
    f'<td><b>{E(l)}</b><span class=why>{E(w)}</span></td><td class=nx>{E(x)}</td></tr>' for d, n, o, l, w, x in rows)

dem_rows = "".join(
    f"<tr><td class=mono>{x['id']}</td><td>{E(x['client'])}</td><td>{E(x['role'].strip())}</td>"
    f"<td>{', '.join(f'{k} ≥{v}' for k, v in x['must'].items())}</td><td>{x['start']}</td><td>{x['allocation']:.0%}</td>"
    f"<td>{E(x['onsite_city'] or 'remote')}</td><td>{E(', '.join(f'{k}: {v}' for k, v in x['restrictions'].items()) or '–')}</td></tr>"
    for x in fx["demands"])

ACS = [
    ("AC-1", "A request and a person pass every hard rule and have no review flag.", "The pair is a <b>match</b> and is ranked by score.", "D1 × Asha"),
    ("AC-2", "Two requests share client, project, role (ignoring case and spaces) and start date.", "The later one is <b>held as a duplicate</b> for the demand owner and is not matched.", "D4"),
    ("AC-3", f"A request was last confirmed more than {fx['rules']['demand_stale_days']} days ago.", "It is <b>held</b> until the client reconfirms it.", "D5"),
    ("AC-4", f"A person's skills were last updated more than {fx['rules']['skill_profile_stale_days']} days ago.", "The pair is <b>held</b>, not rejected, until the profile is refreshed.", "D3 × Farah"),
    ("AC-5", "A must-have skill is exactly one level short / two or more short or absent.", "<b>Hold</b> for the practice lead / <b>reject</b>.", "D1 × Bilal, D1 × Chen"),
    ("AC-6", f"A person is free more than {fx['rules']['availability_grace_days']} days after the start date.", "<b>Reject</b>.", "D2 × Dev"),
    ("AC-7", "Free share is below the ask.", "<b>Hold</b> for a split if splitting is allowed and they cover at least half the ask; otherwise <b>reject</b>. A match never uses more than the free share.", "D2 × Ivan, D2 × Kiran, D2 × Chen"),
    ("AC-8", "The role is onsite in another city (no relocation), or working hours overlap less than the minimum.", "<b>Reject</b>.", "D2 × Meera, D3 × Lena"),
    ("AC-9", "The client requires a background check and the person has none.", "<b>Reject</b>.", "D1 × Hana"),
    ("AC-10", f"The person left a client-named competitor less than {fx['rules']['conflict_lookback_months']} months ago.", "<b>Hold</b> for the account lead and client.", "D3 × Elena"),
    ("AC-11", "The person is soft-booked on something overlapping the role / hard-booked full time.", "<b>Hold</b> for the resource manager / <b>reject</b> (no capacity).", "D3 × Gopal, D2 × Kiran"),
    ("AC-12", "Several people match one request.", "Only the top score is proposed, and nothing is booked until the resource manager approves.", "D1, D2"),
]
ac_rows = "".join(f"<tr><td class=mono>{a}</td><td>{g}</td><td>{t}</td><td class=mono>{E(x)}</td><td class=ok>pass</td></tr>" for a, g, t, x in ACS)


def flow():
    # stage counts come from the engine output
    stages = [
        ("1", "Intake", f"{len(fx['demands'])} requests", ""),
        ("2", "Check the request", f"{len(held)} held", "duplicate, not reconfirmed"),
        ("3", "Hard rules", f"{c['REJECT']} of {len(R['pairs'])} pairs rejected", "skills, dates, capacity, place, client rules"),
        ("4", "Review flags", f"{c['HOLD']} held", "each sent to a named approver"),
        ("5", "Rank and propose", f"{len(R['proposals'])} proposed", f"from {c['MATCH']} matches"),
        ("6", "Approve and book", "human decision", "nothing is booked automatically"),
    ]
    cls = ["", "hold", "rej", "hold", "ok", ""]
    return "".join(f'<li class="{k}"><span class=no>{a}</span><b>{E(b)}</b><em>{E(cc)}</em><small>{E(dd)}</small></li>' for (a, b, cc, dd), k in zip(stages, cls))


page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Bench-to-demand matching spec · proposed</title>
<meta name="description" content="A proposed requirements one-pager for matching bench staff to client demand at an IT services firm, with a synthetic test fixture.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Atkinson+Hyperlegible:wght@400;700&family=Fira+Code:wght@400;500&display=swap">
<style>
/* Direction: a business analyst's spec on a whiteboard. Three outcome colours used everywhere: green match, amber hold, grey reject. */
:root{{
  --bg:#eef0ee; --paper:#ffffff; --ink:#1a1e24; --ink-2:#5a616b; --rule:#d9ddd9;
  --ok:#1f7a4d; --ok-bg:#e8f4ec; --hold:#a86a0c; --hold-bg:#fbf1df; --rej:#7d838c; --rej-bg:#f0f1f2; --acc:#2a4d8f;
  --sans:"Atkinson Hyperlegible",-apple-system,"Segoe UI",Roboto,sans-serif;
  --mono:"Fira Code",ui-monospace,Menlo,Consolas,monospace;
  color-scheme:light;
}}
*{{box-sizing:border-box}}
html{{-webkit-text-size-adjust:100%}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 var(--sans)}}
.page{{background:var(--paper);max-width:66rem;margin:0 auto;padding:0 2rem 2rem}}
.label{{font-family:var(--mono);font-size:.72rem;color:var(--ink-2);border-bottom:1px solid var(--rule);padding:.6rem 0;margin:0 0 1rem}}
.label b{{color:var(--hold);font-weight:500}}
.kick{{font-family:var(--mono);font-size:.74rem;color:var(--ink-2)}}
h1{{font-size:1.9rem;line-height:1.15;margin:.25rem 0 .4rem;max-width:32ch}}
.q{{margin:0;color:var(--ink-2);max-width:62ch}}
ol.flow{{list-style:none;margin:1.1rem 0 0;padding:0;display:grid;grid-template-columns:repeat(6,1fr);gap:0}}
ol.flow li{{position:relative;padding:.55rem .6rem .5rem;border-top:4px solid var(--ink);background:#f6f7f6;margin-right:14px}}
ol.flow li::after{{content:"";position:absolute;right:-14px;top:50%;margin-top:-8px;border:8px solid transparent;border-left:9px solid var(--ink-2)}}
ol.flow li:last-child{{margin-right:0}} ol.flow li:last-child::after{{display:none}}
ol.flow li.hold{{border-color:var(--hold);background:var(--hold-bg)}} ol.flow li.rej{{border-color:var(--rej);background:var(--rej-bg)}} ol.flow li.ok{{border-color:var(--ok);background:var(--ok-bg)}}
.no{{font-family:var(--mono);font-size:.68rem;color:var(--ink-2)}}
ol.flow b{{display:block;font-size:.92rem;line-height:1.2}}
ol.flow em{{display:block;font-style:normal;font-weight:700;font-size:.9rem;margin-top:.2rem}}
ol.flow li.hold em{{color:var(--hold)}} ol.flow li.rej em{{color:var(--rej)}} ol.flow li.ok em{{color:var(--ok)}}
ol.flow small{{display:block;color:var(--ink-2);font-size:.74rem;line-height:1.3;margin-top:.15rem}}
@media(max-width:820px){{
  ol.flow{{grid-template-columns:1fr 1fr;gap:.5rem}}
  ol.flow li{{margin-right:0}} ol.flow li::after{{display:none}}
}}
.take{{margin:1rem 0 0;border-left:4px solid var(--hold);padding:.1rem 0 .1rem .8rem;font-size:1rem;max-width:66ch}}
h2.sec{{font-family:var(--mono);font-size:.72rem;font-weight:500;color:var(--ink-2);margin:1.6rem 0 .4rem}}
table{{border-collapse:collapse;width:100%}}
th,td{{text-align:left;vertical-align:top;padding:.42rem .5rem;border-bottom:1px solid var(--rule);font-size:.88rem}}
thead th{{font-size:.7rem;font-weight:700;color:var(--ink-2);border-bottom:1.5px solid var(--ink);white-space:nowrap}}
.mono{{font-family:var(--mono);font-size:.78rem}}
.pill{{font-size:.74rem;font-weight:700;padding:.05rem .45rem;border-radius:3px;white-space:nowrap}}
.pill.match{{background:var(--ok-bg);color:var(--ok)}} .pill.hold{{background:var(--hold-bg);color:var(--hold)}} .pill.reject{{background:var(--rej-bg);color:var(--rej)}}
.why{{display:block;color:var(--ink-2);font-size:.78rem}}
.nx{{color:var(--ink-2);font-size:.82rem}}
.dt td:nth-child(4){{min-width:11rem}} .dt td:nth-child(5){{min-width:8rem}}
.scroll{{overflow-x:auto}}
.note{{font-size:.84rem;color:var(--ink-2);margin:.5rem 0 0}}
.more{{margin-top:2rem}}
details{{border-top:1px solid var(--rule)}} details:last-of-type{{border-bottom:1px solid var(--rule)}}
summary{{cursor:pointer;padding:.85rem 0;font-weight:700;list-style:none;display:flex;justify-content:space-between;gap:1rem}}
summary::-webkit-details-marker{{display:none}}
summary::after{{content:"+";font-family:var(--mono);color:var(--ink-2)}}
details[open] summary::after{{content:"−"}}
summary small{{font-weight:400;color:var(--ink-2);margin-left:.5rem}}
summary:focus-visible{{outline:2px solid var(--acc);outline-offset:2px}}
.in{{padding:0 0 1.2rem}} .in p{{margin:.45rem 0 0}}
ul,ol.l{{margin:.4rem 0 0;padding-left:1.15rem}} li{{margin:.22rem 0}}
td.ok{{color:var(--ok);font-weight:700}}
.ac td{{min-width:9rem}} .ac td:first-child,.ac td:last-child{{min-width:0;white-space:nowrap}}
code{{font-family:var(--mono);font-size:.82em}}
pre{{font-family:var(--mono);font-size:.76rem;background:#f4f5f4;padding:.7rem .8rem;overflow-x:auto;margin:.5rem 0 0}}
footer{{max-width:66rem;margin:0 auto;padding:1rem 2rem 2rem;font-size:.8rem;color:var(--ink-2)}}
a{{color:var(--acc);text-underline-offset:2px}}
@media(max-width:600px){{
  body{{font-size:14.5px}} .page{{padding:0 1rem 1.5rem}} footer{{padding:1rem}}
  h1{{font-size:1.42rem}} .q{{font-size:.94rem}}
  ol.flow li{{padding:.45rem .5rem .4rem}} ol.flow b{{font-size:.86rem}} ol.flow em{{font-size:.84rem}} ol.flow small{{font-size:.7rem}}
  .take{{font-size:.94rem}}
}}
</style>
</head>
<body>
<main class="page">
  <p class="label"><b>PROPOSED REQUIREMENTS · SYNTHETIC EXAMPLE</b> · my own draft for discussion. Not Prismforce's product requirements or internals. Fictional firm, clients and people.</p>
  <div class="kick">Requirements one-pager · bench-to-demand matching at an IT services firm</div>
  <h1>Which bench people can fill which client requests, and who decides the rest?</h1>
  <p class="q">Every request–person pair ends in one of three states: matched, held for a named approver, or rejected with a reason.</p>

  <ol class="flow" aria-label="Proposed matching workflow with counts from the synthetic example">{flow()}</ol>

  <p class="take"><b>In the synthetic example:</b> {len(R['proposals'])} of {len(open_d)} open requests get an automatic proposal. D3 gets none. Its best people are soft-booked, recently at a competitor, or out of date, so the spec sends each to a named approver instead of guessing.</p>

  <h2 class="sec">DECISION TABLE · SYNTHETIC FIXTURE</h2>
  <div class="scroll"><table class="dt">
    <thead><tr><th>Req</th><th>Person</th><th>Result</th><th>Why</th><th>Next step</th></tr></thead>
    <tbody>{trs}</tbody>
  </table></div>
  <p class="note">Not shown: {skill_rejects} pairs rejected for a missing must-have skill. All {len(R['pairs'])} pair decisions are in <a href="decisions.json">decisions.json</a>.</p>

  <div class="more">
    <details>
      <summary><span>User stories<small>who needs what</small></span></summary>
      <div class="in"><ul>
        <li><b>As a resource manager</b>, I want each open request matched against the bench with a reason for every result, so I can staff it without re-checking spreadsheets. <span class=mono>AC-1, AC-12</span></li>
        <li><b>As a delivery lead</b>, I want partial-capacity and soft-booked people flagged rather than hidden, so I can choose whether to split or swap. <span class=mono>AC-7, AC-11</span></li>
        <li><b>As an account lead</b>, I want client rules (background checks, competitor restrictions) applied before anyone is proposed, so we never put forward someone the client will refuse. <span class=mono>AC-9, AC-10</span></li>
        <li><b>As a practice lead</b>, I want near-miss skill matches routed to me, so I can approve a stretch assignment or plan training. <span class=mono>AC-5</span></li>
        <li><b>As a demand owner</b>, I want duplicate and unconfirmed requests caught, so the bench isn't held for work that won't start. <span class=mono>AC-2, AC-3</span></li>
        <li><b>As an employee on the bench</b>, I want an out-of-date profile to trigger a refresh request rather than a silent rejection. <span class=mono>AC-4</span></li>
      </ul></div>
    </details>

    <details>
      <summary><span>Acceptance criteria<small>12, all passing on the fixture</small></span></summary>
      <div class="in scroll"><table class="ac">
        <thead><tr><th>ID</th><th>Given</th><th>Then</th><th>Fixture case</th><th>Test</th></tr></thead>
        <tbody>{ac_rows}</tbody>
      </table>
      <p class="note">Order of evaluation: request checks, then hard rules (any failure rejects), then review flags (any flag holds), then rank. A pair keeps every reason, not just the first.</p></div>
    </details>

    <details>
      <summary><span>Edge cases<small>beyond the fixture</small></span></summary>
      <div class="in"><ul>
        <li><b>Skill names that differ by source</b> ("ReactJS" vs "React"): map them to one taxonomy before matching, and log anything unmapped.</li>
        <li><b>A request edited after a proposal</b> (new start date or skills): re-run the match and tell whoever approved it.</li>
        <li><b>Upstream sync fails</b> (HR or project data late): show the data as of its last refresh and block new proposals past a set age.</li>
        <li><b>Leave inside the window</b>: count it as partial availability, not full.</li>
        <li><b>Two requests want the same person</b>: propose by request priority, and never double-allocate (AC-12).</li>
        <li><b>Rehires and transfers</b>: competitor-lookback dates come from the employment history, not the joining date.</li>
        <li><b>Work permits for onsite roles abroad</b>: treat as a client rule, so missing means reject.</li>
      </ul></div>
    </details>

    <details>
      <summary><span>Discovery questions for the client<small>before building</small></span></summary>
      <div class="in"><ol class="l">
        <li>Which system is the source of truth for skills, for availability and for bookings? How often does each refresh?</li>
        <li>What counts as a duplicate request in your process? Do the same client, project and role with a different start date count?</li>
        <li>How many days late can someone start before the client objects? Does that differ by client?</li>
        <li>Can roles be split between two part-time people? If so, what is the smallest share you'd accept?</li>
        <li>Which client restrictions exist today (background checks, competitor lookback, location, citizenship), and where are they recorded?</li>
        <li>Who approves stretch assignments and conflicts? What is their turnaround?</li>
        <li>Should held people stay reserved while waiting for approval, or remain visible to other requests?</li>
        <li>What should a resource manager see on day one: a ranked list, a single proposal, or both?</li>
      </ol></div>
    </details>

    <details>
      <summary><span>Data fields<small>the fixture's shape</small></span></summary>
      <div class="in">
        <div class="scroll"><table>
          <thead><tr><th>Req</th><th>Client</th><th>Role</th><th>Must-have</th><th>Start</th><th>Share</th><th>Where</th><th>Client rules</th></tr></thead>
          <tbody>{dem_rows}</tbody>
        </table></div>
        <p class="note">Person fields: skills with levels 1–5 and last-updated date, available-from date, free share, bookings (soft or hard), city and relocation, working hours in UTC, background check, past employers with leaving date. Full fixture: <a href="fixture.json">fixture.json</a>.</p>
      </div>
    </details>

    <details>
      <summary><span>How it's tested<small>{T['checks']} checks</small></span></summary>
      <div class="in">
        <p><code>scripts/match.py</code> is a small reference implementation of the rules above, so the spec can be tested. <code>tests/expected.json</code> holds the outcome each case must get, written by hand from the rules. <code>tests/test_rules.py</code> runs {T['checks']} checks: the 13 pair cases, 5 request cases, outcome counts, the proposals, and invariants (no over-allocation, every hold has an approver, held requests are never evaluated, the same input gives the same output).</p>
<pre>python3 tests/test_rules.py   # {T['checks']} checks, exits 1 on any failure
python3 scripts/build.py      # renders this page from the results</pre>
        <p class="note">Code: <a href="https://github.com/jaiw1/bench-demand-matching-spec">github.com/jaiw1/bench-demand-matching-spec</a></p>
      </div>
    </details>

    <details>
      <summary><span>Context and sources<small>public only</small></span></summary>
      <div class="in">
        <p>Prismforce's job post describes the company as <q>a Vertical SaaS company revolutionizing the Talent Supply Chain for global Technology, R&amp;D/Engineering, and IT Services companies</q>. Its site mentions <q>skills-first bench management</q>. This one-pager picks one such problem and writes requirements for it as a practice exercise. It does not describe how Prismforce's product works or what it integrates with.</p>
        <ul>
          <li><a href="https://prismforce.keka.com/careers/jobdetails/164104">Prismforce: Business Analyst job post</a></li>
          <li><a href="https://www.prismforce.com/">Prismforce website</a></li>
        </ul>
      </div>
    </details>
  </div>
</main>
<footer>
  <p>Work sample by Jai Wadhwa · <a href="mailto:jai.w8a@gmail.com">jai.w8a@gmail.com</a>. Proposed requirements written for discussion, using a synthetic fixture. Not affiliated with Prismforce. No real client, company or employee data.</p>
</footer>
</body>
</html>
"""
open(os.path.join(ROOT, "docs", "index.html"), "w").write(page)
shutil.copy(os.path.join(ROOT, "fixture", "fixture.json"), os.path.join(ROOT, "docs", "fixture.json"))
shutil.copy(os.path.join(ROOT, "results", "decisions.json"), os.path.join(ROOT, "docs", "decisions.json"))
print("built docs/index.html")
