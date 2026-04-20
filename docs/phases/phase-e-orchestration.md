# Phase E — Orchestration

## Phase Summary

Wire the four agents together with LangGraph, including conditional routing (skip workers if the Coordinator rejects the report), parallel execution of Classifier + Reproducer, and a max-iteration failsafe. Add a `main.py` CLI so the system is runnable with one command.

## Goal

- `core/graph.py` exposes `build_graph()` returning a compiled LangGraph app.
- `main.py` accepts a bug description on the CLI, runs the graph, and pretty-prints the final state plus the JSONL log path.

## Prerequisites

- Phase A, C, D all complete.

## What to Build (Checklist)

- [ ] `core/graph.py` — `build_graph()` + `route_after_coordinator()`
- [ ] `main.py` — CLI entry point using `argparse`

## Team Allocation

Member 1 + Member 2 pair on this phase (they already co-own `core/state.py`).

---

## Detailed Specs

### E.1 `core/graph.py`

```python
"""LangGraph wiring for the 4-agent CWD workflow."""
from langgraph.graph import StateGraph, END
from core.state import TriageState
from agents import coordinator, classifier, reproducer, delegator


MAX_ITERATIONS = 5  # Failsafe per Lecture 8 'Infinite Loops and Token Exhaustion'


def route_after_coordinator(state: TriageState) -> str:
    """Conditional routing: skip downstream if Coordinator rejects input."""
    if state.get("iteration_count", 0) >= MAX_ITERATIONS:
        return "end_failed"
    if not state.get("is_valid_bug", False):
        return "end_invalid"
    return "classifier"


def build_graph():
    """Construct the triage graph.

    Flow:
        START → coordinator → [classifier, reproducer] (parallel)
                           → delegator → END
    """
    graph = StateGraph(TriageState)

    # Nodes
    graph.add_node("coordinator", coordinator.run)
    graph.add_node("classifier", classifier.run)
    graph.add_node("reproducer", reproducer.run)
    graph.add_node("delegator", delegator.run)

    # Edges
    graph.set_entry_point("coordinator")
    graph.add_conditional_edges(
        "coordinator",
        route_after_coordinator,
        {
            "classifier": "classifier",
            "end_invalid": END,
            "end_failed": END,
        },
    )
    # Parallel fan-out: classifier and reproducer both run after coordinator
    graph.add_edge("coordinator", "reproducer")
    # Both must complete before delegator
    graph.add_edge("classifier", "delegator")
    graph.add_edge("reproducer", "delegator")
    graph.add_edge("delegator", END)

    return graph.compile()
```

**Parallel execution note:** LangGraph runs `classifier` and `reproducer` concurrently because both edges fan out from `coordinator`. The `logs` field's reducer (`Annotated[list, add]`) is why their log entries merge instead of colliding — this is the **Reducers and State Conflict Management** pattern (Lecture 9).

---

### E.2 `main.py` (CLI entry point)

Expected interface: `python main.py --bug "App crashes on login for all iOS users"` or `python main.py --issue 123 --repo owner/name`.

**Contract:**

- Accept either `--bug "<text>"` or `--issue <n> --repo <owner/name>` (not both).
- Initialize `TriageState` with `raw_issue`, `issue_number`, `repo`, empty lists for log/error fields, and `iteration_count=0`.
- Call `build_graph().invoke(initial_state)`.
- On completion:
  - Print a human-readable summary (severity, assignee, notification message).
  - Call `core.logger.new_run_id()` + `persist_run(run_id, final_state["logs"])`.
  - Print the JSONL log path.
- Exit 1 if `is_valid_bug is False` or `iteration_count >= MAX_ITERATIONS`.

**Skeleton:**

```python
"""CLI entry point for the bug triage MAS."""
import argparse
import sys
from core.graph import build_graph
from core.logger import new_run_id, persist_run


def parse_args():
    ap = argparse.ArgumentParser(description="Bug Triage Multi-Agent System")
    ap.add_argument("--bug", help="Raw bug description text")
    ap.add_argument("--issue", type=int, help="GitHub issue number")
    ap.add_argument("--repo", help="GitHub repo in owner/name format")
    return ap.parse_args()


def main():
    args = parse_args()
    if not args.bug and not (args.issue and args.repo):
        print("error: provide --bug OR (--issue AND --repo)", file=sys.stderr)
        sys.exit(2)

    initial_state = {
        "raw_issue": args.bug or "",
        "issue_number": args.issue,
        "repo": args.repo,
        "is_valid_bug": False,
        "title": "", "description": "", "tags": [],
        "severity": None, "severity_evidence": [], "severity_confidence": 0.0,
        "repro_steps": [], "expected_behavior": "", "actual_behavior": "",
        "related_files": [],
        "assignee": "", "assignee_reason": "", "notification_message": "",
        "logs": [], "iteration_count": 0, "errors": [],
    }

    app = build_graph()
    final = app.invoke(initial_state)

    run_id = new_run_id()
    log_path = persist_run(run_id, final.get("logs", []))

    # Human-readable summary
    print("=" * 60)
    print(f"Title:     {final.get('title')}")
    print(f"Severity:  {final.get('severity')}")
    print(f"Assignee:  {final.get('assignee')}")
    print(f"Log file:  {log_path}")
    print("=" * 60)
    print(final.get("notification_message", ""))

    if not final.get("is_valid_bug"):
        sys.exit(1)


if __name__ == "__main__":
    main()
```

---

## Acceptance Criteria

1. `python -c "from core.graph import build_graph; build_graph()"` succeeds without hitting the LLM.
2. `python main.py --bug "Login button does nothing on Safari iOS"` completes end-to-end on a running Ollama instance and prints severity + assignee.
3. `python main.py --bug "I have a feature request"` causes the Coordinator to set `is_valid_bug=false`, the graph short-circuits, and the program exits 1.
4. A JSONL log appears in `logs/run_*.jsonl` with at least one entry per agent that actually ran.
5. For a valid bug, the log file contains entries from both `classifier` and `reproducer` (proof that parallel execution happened and reducers merged logs correctly).

---

## Reference

- Master plan: `../IMPLEMENTATION_PLAN.md` §3 (System Architecture), §8 (Orchestration), §13 Phase E.
- Lecture tie-ins: State as a Graph (Lec 8), Reducers (Lec 9), Infinite Loop Failsafe (Lec 8).
