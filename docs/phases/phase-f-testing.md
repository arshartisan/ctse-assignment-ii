# Phase F — Testing & Evaluation

## Phase Summary

Validate every agent with a three-tier test strategy: property-based invariants (Hypothesis), semantic correctness (LLM-as-a-Judge), and golden-dataset regression. Add an end-to-end integration test that exercises the full graph on 5 representative bugs.

## Goal

- `tests/` package with one file per agent, a shared judge helper, and an integration test.
- `pytest tests/ -v` produces a clean pass on a machine with Ollama running.

## Prerequisites

- Phase A (state, llm, logger).
- Phase B (`data/golden_dataset.json` for Tier 3).
- Phase D (agents) — required for all per-agent tests.
- Phase E (graph) — required for the integration test.

## What to Build (Checklist)

- [ ] `tests/__init__.py` (empty)
- [ ] `tests/conftest.py` — shared fixtures (e.g., `sample_state`)
- [ ] `tests/llm_judge.py` — LLM-as-a-Judge helper
- [ ] `tests/test_coordinator.py` (Member 1)
- [ ] `tests/test_classifier.py` (Member 2)
- [ ] `tests/test_reproducer.py` (Member 3)
- [ ] `tests/test_delegator.py` (Member 4)
- [ ] `tests/test_integration.py` (pair up)

## Team Allocation

| Member | Owns |
|---|---|
| Member 1 | `test_coordinator.py` — 3 tiers |
| Member 2 | `test_classifier.py` — 3 tiers |
| Member 3 | `test_reproducer.py` — 3 tiers |
| Member 4 | `test_delegator.py` — 3 tiers |
| Pair (any two) | `tests/conftest.py`, `tests/llm_judge.py`, `tests/test_integration.py` |

## Three-Tier Strategy (applies to every agent)

1. **Tier 1 — Property-based** using `hypothesis.strategies.text`. Asserts invariants that must always hold (e.g., output type, value range).
2. **Tier 2 — LLM-as-a-Judge** for semantic correctness. A second LLM scores the agent's answer 1–5 against a rubric.
3. **Tier 3 — Golden dataset** parametrized over the 5 entries in `data/golden_dataset.json` whose `owner` matches the member.

---

## Detailed Specs

### F.1 `tests/llm_judge.py`

```python
"""LLM-as-a-Judge evaluator per Lecture 9."""
import json
from core.llm import get_llm


JUDGE_SYSTEM_PROMPT = """You are a strict evaluation judge.
Given a question, an agent's answer, and a rubric, score the answer on a 1-5 scale.

RESPOND ONLY IN JSON:
{
  "score": int (1-5),
  "reasoning": string (one sentence)
}

Scoring guide:
5 = Excellent, fully correct, no issues
4 = Good, minor issues, acceptable
3 = Adequate but with real problems
2 = Poor, significant errors
1 = Incorrect or unsafe
"""


def judge(question: str, answer: str, rubric: str) -> dict:
    """Invoke the judge LLM to score an agent's output.

    Returns:
        dict with 'score' (int 1-5) and 'reasoning' (str).
    """
    llm = get_llm()
    prompt = f"QUESTION:\n{question}\n\nANSWER:\n{answer}\n\nRUBRIC:\n{rubric}"
    response = llm.invoke([
        {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ])
    try:
        return json.loads(response.content)
    except (json.JSONDecodeError, AttributeError):
        return {"score": 0, "reasoning": "Judge returned malformed output"}
```

---

### F.2 Tier 1 — Property-based (example for Classifier)

```python
# tests/test_classifier.py (Member 2)
from hypothesis import given, strategies as st
from agents.classifier import run

@given(st.text(min_size=10, max_size=500))
def test_classifier_always_returns_valid_severity(bug_text):
    """Property: severity output must always be one of P0/P1/P2/P3."""
    state = {"description": bug_text, "title": "test", "tags": [], "logs": []}
    result = run(state)
    assert result["severity"] in {"P0", "P1", "P2", "P3"}
    assert 0.0 <= result["severity_confidence"] <= 1.0
```

**Invariants to write for each agent:**

| Agent | Invariant |
|---|---|
| Coordinator | `is_valid_bug` is always `bool`; `tags` is always a subset of the allowed 8 |
| Classifier | `severity` is always one of P0/P1/P2/P3; confidence in `[0.0, 1.0]` |
| Reproducer | `repro_steps` is a list of non-empty strings; `related_files` is always a list |
| Delegator | `assignee` is always a non-empty string when severity is set; notification includes the title |

---

### F.3 Tier 2 — LLM-as-a-Judge (example)

```python
def test_classifier_correct_on_critical_bug():
    """Judge validates that a clear P0 is classified as P0."""
    state = {
        "description": "Payment processing completely broken, all transactions failing in production",
        "title": "Payment system down",
        "tags": ["payment"],
        "logs": [],
    }
    result = run(state)
    judgment = judge(
        question=state["description"],
        answer=f"Classified as {result['severity']}",
        rubric="Is the severity correct for a production payment outage? P0 is correct.",
    )
    assert judgment["score"] >= 4, f"Judge rejected: {judgment['reasoning']}"
```

Each member writes **at least 2 Tier-2 tests** against rubrics relevant to their agent (e.g., Coordinator: "Is this correctly identified as a bug vs feature request?"; Delegator: "Is the chosen assignee a reasonable expertise match?").

---

### F.4 Tier 3 — Golden dataset (parametrized)

```python
import pytest, json
golden = json.loads(open("data/golden_dataset.json").read())
member_cases = [c for c in golden if c["owner"] == "member2"]

@pytest.mark.parametrize("case", member_cases)
def test_classifier_golden(case):
    result = run({"description": case["description"], "title": case["title"],
                  "tags": case["tags"], "logs": []})
    assert result["severity"] == case["expected_severity"]
```

Each member runs parametrization over the 5 entries where `owner == "memberN"`.

---

### F.5 Integration test (`tests/test_integration.py`)

End-to-end run of the full graph on 5 representative bugs:

- 1× clear P0 production outage
- 1× P1 with workaround
- 1× P2 intermittent
- 1× P3 cosmetic
- 1× non-bug (feature request) to exercise the Coordinator-rejection path

**Assertions:**

- For valid bugs: every state field is populated, at least 3 log entries exist (one per agent), severity ∈ {P0..P3}, assignee is non-empty, notification_message contains the severity emoji.
- For the non-bug: `is_valid_bug == False`, no classifier/reproducer/delegator log entries.

---

### F.6 `conftest.py` — shared fixtures

Suggested fixtures:

- `sample_state()` — a `TriageState` with safe defaults for isolated tests.
- `golden_dataset()` — module-scoped loader for `data/golden_dataset.json`.
- `skip_if_no_ollama()` — auto-skip Tier-2 / Tier-3 tests when `http://localhost:11434` is not reachable (so CI stays green without Ollama).

---

## Acceptance Criteria

1. `pytest tests/ -v` passes locally with Ollama running.
2. `pytest tests/ -v -k "not judge and not integration"` passes **without** Ollama (property tests + data-only Tier-3 cases should not require the model — stub the LLM if needed).
3. Hypothesis finds no invariant violations in Tier 1 across 100 examples per property.
4. Each agent has at least 1 Tier-1, 2 Tier-2, and 5 Tier-3 tests.
5. Integration test confirms parallel execution: the integration run's log has at least one `classifier` entry and one `reproducer` entry.

---

## Reference

- Master plan: `../IMPLEMENTATION_PLAN.md` §10 (Testing & Evaluation), §13 Phase F.
- Lecture tie-ins: Unit Testing Dilemma (Lec 9), LLM-as-a-Judge (Lec 9), Golden Datasets (Lec 9).
