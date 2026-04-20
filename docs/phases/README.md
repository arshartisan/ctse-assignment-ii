# Phased Implementation Guide

This folder breaks [`../IMPLEMENTATION_PLAN.md`](../IMPLEMENTATION_PLAN.md) into 7 executable phases. Each phase doc is self-contained — you can implement it without re-opening the master plan.

The master plan remains the **canonical reference**. If a phase doc and the master plan ever disagree, the master plan wins.

---

## Phase Index

| # | Phase | Doc | What it delivers |
|---|---|---|---|
| A | Foundation | [phase-a-foundation.md](phase-a-foundation.md) | `pyproject.toml`, `.gitignore`, `.env.example`, `core/state.py`, `core/llm.py`, `core/logger.py`, stub `README.md` |
| B | Data Fixtures | [phase-b-data-fixtures.md](phase-b-data-fixtures.md) | `data/developers.json`, `data/mock_codebase/*.py`, `data/golden_dataset.json` |
| C | Tools | [phase-c-tools.md](phase-c-tools.md) | 4 Python tools: `github_fetcher`, `severity_scanner`, `codebase_searcher`, `developer_lookup` |
| D | Agents | [phase-d-agents.md](phase-d-agents.md) | 4 agents: `coordinator`, `classifier`, `reproducer`, `delegator` |
| E | Orchestration | [phase-e-orchestration.md](phase-e-orchestration.md) | `core/graph.py` (LangGraph wiring), `main.py` (CLI entry) |
| F | Testing | [phase-f-testing.md](phase-f-testing.md) | `tests/llm_judge.py`, per-agent test files, integration test, `conftest.py` |
| G | Documentation | [phase-g-documentation.md](phase-g-documentation.md) | `docs/architecture.md`, `docs/agent_prompts.md`, finalized `README.md` |

---

## Dependency Graph

```
                ┌─── C (Tools) ────┐
A (Foundation) ─┤                  ├─── D (Agents) ─── E (Orchestration) ─── F (Testing) ─── G (Docs)
                └─── B (Fixtures) ─┘
```

**Rules:**
- **A must finish first.** Every downstream file imports from `core/state.py`, `core/llm.py`, or `core/logger.py`.
- **B and C can run in parallel** once A is done. Fixtures are data-only; tools only need A.
- **D depends on both B and C** — agents call tools (C) and many tests rely on fixtures (B).
- **E depends on D** — the graph wires agents together.
- **F can start any time after D** but needs E for the integration test.
- **G is last** — architecture/prompt docs should reflect the final shipped code.

Within a phase, members work in parallel on their owned files (see each phase doc's "Team Allocation").

---

## Suggested Timeline (9 working days)

| Day | Focus |
|---|---|
| Day 1 | Phase A — Foundation (pair up on `core/` files) |
| Day 2 | Phase B in parallel with start of Phase C |
| Day 3 | Finish Phase C (all 4 tools done + unit-smoke tested) |
| Day 4–5 | Phase D (4 agents, each member owns one) |
| Day 6 | Phase E (graph + CLI, pair) |
| Day 7–8 | Phase F (tests per member + integration test) |
| Day 9 | Phase G (architecture doc, prompt doc, README polish, demo video) |

---

## Team at a Glance

| Member | Agent (D) | Tool (C) | Test file (F) |
|---|---|---|---|
| Member 1 | Coordinator | `github_fetcher` | `test_coordinator.py` |
| Member 2 | Classifier | `severity_scanner` | `test_classifier.py` |
| Member 3 | Reproducer | `codebase_searcher` | `test_reproducer.py` |
| Member 4 | Delegator | `developer_lookup` | `test_delegator.py` |

**Shared work:**
- Members 1 + 2 → `core/state.py`, `core/graph.py`
- Members 3 + 4 → `core/llm.py`, `core/logger.py`
- All four → architecture diagram, golden dataset (5 cases each), demo video

---

## How to Use a Phase Doc

1. Open the phase's `.md` file.
2. Skim the **What to build** checklist at the top.
3. Read your **Team Allocation** row.
4. Copy the code template from **Detailed Specs** into the correct file path.
5. Run the **Acceptance Criteria** checks before moving on.
6. If anything is ambiguous, consult the master plan section listed under **Reference**.
