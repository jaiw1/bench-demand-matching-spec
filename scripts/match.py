"""Reference implementation of the PROPOSED bench-to-demand matching rules.

Written to make the spec testable: every rule on the page is a function here, and
tests/expected.json states the outcome each fixture pair must get. This is a
sketch for discussing requirements, not Prismforce's product logic.

Order of evaluation (most severe wins):
  1. Demand checks   duplicate or stale demand -> the demand is held and no pairs are evaluated
  2. Hard rules      any failure -> REJECT
  3. Review flags    any flag    -> HOLD, routed to a named approver
  4. Otherwise       MATCH, ranked by score; the best match per demand is proposed,
                     never using more of a person's free capacity than they have
"""
import json
import sys
from datetime import date, timedelta

REJECT, HOLD, MATCH = "REJECT", "HOLD", "MATCH"
APPROVER = {
    "DUPLICATE_DEMAND": "Demand owner", "STALE_DEMAND": "Demand owner (reconfirm with client)",
    "STRETCH_SKILL": "Practice lead", "STALE_PROFILE": "Employee + manager (refresh skills)",
    "CONFLICT_OF_INTEREST": "Account lead + client", "SOFT_BOOKED": "Resource manager",
    "SPLIT_ALLOCATION": "Resource manager + delivery lead",
}
d = date.fromisoformat


def norm_role(s):
    return " ".join(s.lower().split())


def demand_checks(dm, demands, as_of, rules):
    """Return (code, detail) if the demand itself must be held."""
    key = (dm["client"], dm["project"], norm_role(dm["role"]), dm["start"])
    for other in demands:
        if other["id"] < dm["id"] and (other["client"], other["project"], norm_role(other["role"]), other["start"]) == key:
            return "DUPLICATE_DEMAND", f"same client, project, role and start as {other['id']}"
    age = (as_of - d(dm["last_confirmed"])).days
    if age > rules["demand_stale_days"]:
        return "STALE_DEMAND", f"last confirmed {age} days ago (> {rules['demand_stale_days']})"
    return None


def overlap(a, b):
    return max(0, min(a[1], b[1]) - max(a[0], b[0]))


def months_between(a, b):
    return (b.year - a.year) * 12 + (b.month - a.month)


def evaluate(p, dm, as_of, rules):
    rejects, holds = [], []
    # skills: absent or 2+ levels short -> reject; exactly 1 short -> stretch hold
    for skill, need in dm["must"].items():
        have = p["skills"].get(skill, 0)
        if have <= need - 2:
            rejects.append(("SKILL_MISSING", f"{skill} {have} < {need}"))
        elif have == need - 1:
            holds.append(("STRETCH_SKILL", f"{skill} {have}, needs {need}"))
    late = (d(p["available_from"]) - d(dm["start"])).days
    if late > rules["availability_grace_days"]:
        rejects.append(("NOT_AVAILABLE", f"free {late} days after start (> {rules['availability_grace_days']})"))
    need_share = dm["allocation"]
    if p["free_share"] <= 0:
        rejects.append(("NO_CAPACITY", "fully hard-booked"))
    elif p["free_share"] < need_share:
        if dm["split_allowed"] and p["free_share"] / need_share >= rules["min_share_for_split"]:
            holds.append(("SPLIT_ALLOCATION", f"{p['free_share']:.0%} free of {need_share:.0%} asked"))
        else:
            rejects.append(("NO_CAPACITY", f"{p['free_share']:.0%} free of {need_share:.0%} asked"))
    if dm["onsite_city"] and p["city"] != dm["onsite_city"] and not p["relocate"]:
        rejects.append(("LOCATION", f"onsite {dm['onsite_city']}, based in {p['city']}"))
    ov = overlap(p["window_utc"], dm["client_window_utc"])
    if ov < dm["min_overlap_h"]:
        rejects.append(("TIMEZONE", f"{ov} h overlap (< {dm['min_overlap_h']})"))
    if dm["restrictions"].get("background_check") and not p["background_check"]:
        rejects.append(("CLIENT_RULE", "client requires background check"))
    comp = dm["restrictions"].get("no_competitor")
    for emp in p["past_employers"]:
        if comp and emp["name"] == comp and months_between(d(emp["left"]), as_of) < rules["conflict_lookback_months"]:
            holds.append(("CONFLICT_OF_INTEREST", f"left {comp} {months_between(d(emp['left']), as_of)} months ago"))
    stale = (as_of - d(p["skills_updated"])).days
    if stale > rules["skill_profile_stale_days"]:
        holds.append(("STALE_PROFILE", f"skills last updated {stale} days ago"))
    for b in p["bookings"]:
        demand_end = d(dm["start"]) + timedelta(days=rules["demand_horizon_days"])
        if b["type"] == "soft" and d(b["from"]) <= demand_end and d(b["to"]) >= d(dm["start"]):
            holds.append(("SOFT_BOOKED", f"soft-booked on {b['demand']}"))
    if rejects:
        return REJECT, rejects + holds, None
    if holds:
        return HOLD, holds, None
    score = 100 - 5 * max(0, late) + 5 * sum(1 for s in dm["nice"] if s in p["skills"]) \
        + 5 * sum(p["skills"][s] - n for s, n in dm["must"].items())
    return MATCH, [], score


def run(fx):
    as_of, rules = d(fx["as_of"]), fx["rules"]
    out = {"demands": {}, "pairs": [], "proposals": []}
    free = {p["id"]: p["free_share"] for p in fx["people"]}
    for dm in fx["demands"]:
        dc = demand_checks(dm, fx["demands"], as_of, rules)
        out["demands"][dm["id"]] = {"status": HOLD if dc else "OPEN", "code": dc[0] if dc else None,
                                    "detail": dc[1] if dc else None, "approver": APPROVER.get(dc[0]) if dc else None}
        if dc:
            continue
        matches = []
        for p in fx["people"]:
            outcome, reasons, score = evaluate(p, dm, as_of, rules)
            out["pairs"].append({"demand": dm["id"], "person": p["id"], "outcome": outcome,
                                 "primary": reasons[0][0] if reasons else "ALL_RULES_PASS",
                                 "reasons": reasons, "score": score,
                                 "approver": APPROVER.get(reasons[0][0]) if outcome == HOLD else None})
            if outcome == MATCH:
                matches.append((score, p["id"]))
        for score, pid in sorted(matches, key=lambda x: (-x[0], x[1])):
            if free[pid] >= dm["allocation"]:
                free[pid] -= dm["allocation"]
                out["proposals"].append({"demand": dm["id"], "person": pid, "score": score, "share": dm["allocation"]})
                break
    return out


if __name__ == "__main__":
    fx = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "fixture/fixture.json"))
    r = run(fx)
    json.dump(r, open("results/decisions.json", "w"), indent=1)
    from collections import Counter
    print(Counter(x["outcome"] for x in r["pairs"]), r["proposals"], {k: v["status"] for k, v in r["demands"].items()})
    for x in r["pairs"]:
        if x["outcome"] != REJECT or x["primary"] != "SKILL_MISSING":
            print(x["demand"], x["person"], x["outcome"], x["primary"], x["reasons"], x["score"])
