# Bench-to-demand matching: proposed requirements (synthetic example)

**Live page: https://jaiw1.github.io/bench-demand-matching-spec/**

This is a one-page requirements draft for matching bench staff to client requests at an IT services firm. Every request–person pair ends in one of three states:

- **matched**, ranked by score
- **held**, and sent to a named approver
- **rejected**, with a reason

The page shows the workflow, a decision table, user stories, 12 acceptance criteria, edge cases, discovery questions for the client, and the data fields.

**This is a proposal written as a practice exercise.** It is not Prismforce's product requirements, logic or integrations. The firm, clients and people are fictional.

```bash
python3 tests/test_rules.py    # runs the reference rules on fixture/fixture.json; 31 checks vs tests/expected.json + invariants
python3 scripts/build.py       # renders docs/index.html from the results (refuses if tests failed)
python3 tests/verify_page.py   # checks every table row and count on the page against the engine output
```

| File | What it is |
|---|---|
| `fixture/fixture.json` | Synthetic requests and bench people, with the rule thresholds |
| `scripts/match.py` | Reference implementation of the proposed rules |
| `tests/expected.json` | Outcome each case must get, written by hand from the rules |

Standard-library Python 3.8+.

Jai Wadhwa · jai.w8a@gmail.com
