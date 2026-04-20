# Phase B — Data Fixtures

## Phase Summary

Produce the static data the system consumes at runtime: the mock developer database (looked up by the Delegator agent), a tiny mock codebase (searched by the Reproducer agent), and a 20-entry labeled golden dataset used by Phase F tests.

## Goal

Three ready-to-load artifacts under `data/`:

- `data/developers.json` — 6 developer records
- `data/mock_codebase/*.py` — 4–6 realistic source files
- `data/golden_dataset.json` — 20 labeled bug reports

## Prerequisites

- Phase A complete (only because it establishes the repo layout and `.gitignore` — Phase B does not import any Python module).

## What to Build (Checklist)

- [ ] `data/developers.json` (verbatim content below)
- [ ] `data/mock_codebase/auth.py`
- [ ] `data/mock_codebase/payment.py`
- [ ] `data/mock_codebase/database.py`
- [ ] `data/mock_codebase/api_handler.py`
- [ ] `data/golden_dataset.json` — 20 entries (5 per member)

## Team Allocation

All four members contribute 5 golden-dataset entries each. Split the mock codebase ownership alongside agent ownership so the file names echo each member's domain:

| Member | Mock codebase file(s) | Golden dataset entries (5 each) |
|---|---|---|
| Member 1 (Coordinator, tags like routing/api) | `api_handler.py` | 5 cases tagged with varied "is it even a bug" edge cases |
| Member 2 (Classifier — severity) | (optional helper) | 5 cases across P0/P1/P2/P3 |
| Member 3 (Reproducer — codebase search) | `auth.py`, `database.py` | 5 cases needing `related_files` |
| Member 4 (Delegator — assignment) | `payment.py` | 5 cases with clear expertise needs |

---

## Detailed Specs

### B.1 `data/developers.json`

```json
[
  {
    "name": "Ada Fernando",
    "expertise": ["auth", "security", "api"],
    "current_workload": 3,
    "timezone": "Asia/Colombo",
    "in_business_hours": true
  },
  {
    "name": "Ben Silva",
    "expertise": ["payment", "database", "api"],
    "current_workload": 5,
    "timezone": "Asia/Colombo",
    "in_business_hours": true
  },
  {
    "name": "Chandi Perera",
    "expertise": ["ui", "mobile"],
    "current_workload": 2,
    "timezone": "Asia/Colombo",
    "in_business_hours": true
  },
  {
    "name": "Dilshan Rajapaksa",
    "expertise": ["performance", "database"],
    "current_workload": 7,
    "timezone": "America/New_York",
    "in_business_hours": false
  },
  {
    "name": "Erandi Wijesinghe",
    "expertise": ["security", "auth", "api"],
    "current_workload": 4,
    "timezone": "Europe/London",
    "in_business_hours": false
  },
  {
    "name": "Farhan Ismail",
    "expertise": ["ui", "performance", "mobile"],
    "current_workload": 1,
    "timezone": "Asia/Colombo",
    "in_business_hours": true
  }
]
```

### B.2 `data/mock_codebase/` guidance

Create small realistic Python files (20–50 lines each). Function names must match bug keywords so the `codebase_searcher` tool (Phase C) returns meaningful hits:

| File | Suggested symbols |
|---|---|
| `auth.py` | `login`, `logout`, `validate_session`, `reset_password` |
| `payment.py` | `process_payment`, `refund`, `charge_card`, `verify_webhook` |
| `database.py` | `connect_db`, `query`, `begin_transaction`, `commit` |
| `api_handler.py` | route handlers + middleware, `handle_request`, `auth_middleware` |

Keep the code plausible but harmless — these files will be read by the search tool but never executed.

### B.3 `data/golden_dataset.json` — entry schema

Each of the 20 entries must follow this structure:

```json
{
  "id": "bug_001",
  "owner": "member2",
  "title": "Login page crashes on mobile Safari",
  "description": "Users cannot log in via Safari on iOS 17. App crashes on tap of Login button.",
  "tags": ["auth", "mobile"],
  "expected_severity": "P0",
  "expected_assignee_expertise": ["auth"]
}
```

**Rules:**

- `id` — `bug_001`…`bug_020` (monotonic).
- `owner` — one of `member1`, `member2`, `member3`, `member4`. Must appear exactly 5 times across the file.
- `tags` — drawn from the allowed set: `["auth", "payment", "database", "api", "ui", "performance", "security", "mobile"]`.
- `expected_severity` — one of `P0`, `P1`, `P2`, `P3`. Mix severities across the dataset.
- `expected_assignee_expertise` — subset of `tags`; what the Delegator should primarily match on.
- Write at least one **non-bug** (feature request, question) and set `expected_severity: null` so Coordinator-rejection paths can be tested.

### B.4 Recommended severity distribution across 20 entries

| Severity | Count |
|---|---|
| P0 | 4 |
| P1 | 6 |
| P2 | 6 |
| P3 | 3 |
| `null` (non-bug) | 1 |

---

## Acceptance Criteria

1. `python -c "import json; json.load(open('data/developers.json'))"` loads a list of 6 dicts.
2. `python -c "import json; d = json.load(open('data/golden_dataset.json')); assert len(d) == 20"` passes.
3. Every golden entry has all required keys (`id`, `owner`, `title`, `description`, `tags`, `expected_severity`, `expected_assignee_expertise`).
4. `ls data/mock_codebase/*.py` returns ≥ 4 files, each 20–50 lines.
5. A grep for `login` in `data/mock_codebase/` returns at least one match (sanity check for Phase C's search tool).

---

## Reference

- Master plan: `../IMPLEMENTATION_PLAN.md` §11 (Data Fixtures), §13 Phase B.
- Used by: Phase C tools (`codebase_searcher`, `developer_lookup`), Phase F Tier-3 tests.
