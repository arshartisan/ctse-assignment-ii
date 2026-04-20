# Architecture — Bug Triage Multi-Agent System

> Phase G, §G.1 deliverable. This file documents the shipped architecture (not the planned one).
> For setup & run instructions see [`../README.md`](../README.md). For onboarding new teammates see [`PROJECT_GUIDE.md`](PROJECT_GUIDE.md).

---

## 1. Problem statement

Software engineering teams receive hundreds of bug reports every week through GitHub Issues, Jira, and internal channels. Manual triage — reading each report, deciding severity, writing reproduction steps, finding the right developer to assign, and drafting a team notification — consumes hours of senior-engineer time every day.

This system automates the workflow end-to-end: it ingests a raw bug report (or a GitHub issue number) and emits a fully triaged ticket with severity classification, reproduction steps, code-file pointers, a developer assignment, and a Slack-formatted notification message. Everything runs locally against a small open-source LLM via Ollama, with zero cloud cost.

---

## 2. Why multi-agent (not a single agent)

Per Lecture 8's *Limitations of Single Agents*, a single prompt asked to classify severity, write repro steps, find a developer, and draft a notification suffers from:

- **Persona confusion** — it cannot simultaneously be an SRE, a QA Engineer, and a Team Lead.
- **Prompt dilution** — constraints compete, so instruction-following drops.
- **Debuggability collapse** — when output is wrong, you cannot tell *which* sub-task failed.

Four narrow agents, each with a focused `SYSTEM_PROMPT` and one tool, yield higher-quality, more testable output. This is the *Coordinator–Worker–Delegator (CWD)* pattern from Lecture 8.

---

## 3. Architecture diagram

### 3.1 ASCII view (CWD pattern)

```
        ┌───────────────────────────────┐
        │ Raw bug report (CLI input)    │
        └───────────────┬───────────────┘
                        ▼
        ┌───────────────────────────────┐
        │ COORDINATOR (Agent 1)         │   tool: fetch_github_issue
        │ Senior Engineering Manager    │
        │ → is_valid_bug, title, tags   │
        └───────────────┬───────────────┘
                        │
              is_valid_bug && iter<5?
                ┌───────┴───────┐
                │ NO            │ YES — parallel fan-out
                ▼               ▼
              END   ┌──────────────┐     ┌──────────────┐
                    │ CLASSIFIER   │     │ REPRODUCER   │
                    │ Worker       │     │ Worker       │
                    │ (Agent 2)    │     │ (Agent 3)    │
                    │ SRE persona  │     │ QA persona   │
                    │ severity P0-3│     │ repro steps +│
                    │ + confidence │     │ related files│
                    │ tool:        │     │ tool:        │
                    │ severity_    │     │ codebase_    │
                    │ scanner      │     │ searcher     │
                    └──────┬───────┘     └──────┬───────┘
                           └──────────┬─────────┘
                                      ▼
                        ┌──────────────────────────┐
                        │ DELEGATOR (Agent 4)      │  tool: developer_lookup
                        │ Team Lead persona        │  (optional) post_to_slack
                        │ → assignee + Slack msg   │
                        └───────────┬──────────────┘
                                    ▼
                                   END
```

### 3.2 Rendered Mermaid / Graphviz source

The renderable Mermaid `flowchart TD` and Graphviz `DOT` sources are in [`diagrams/workflow.md`](diagrams/workflow.md). Paste the Mermaid block into <https://mermaid.live> to export PNG/SVG for the report and video.

### 3.3 Why this shape
- **Coordinator** is the only entry point — single gate for "is this a bug?" decisions.
- **Classifier and Reproducer run in parallel** because neither depends on the other's output. LangGraph's fan-out halves wall-clock latency.
- **Delegator is the join point** — LangGraph will not run it until both workers have written their state updates.
- **Slack notifier** is a side-effect *tool*, not a fifth agent — it does no reasoning, so making it an agent would be overkill.

---

## 4. Workflow (step-by-step)

Happy path for a P0 payment bug (golden-dataset `bug_004`):

1. **Input.** CLI: `python main.py --bug "All checkout attempts fail with 'card declined'..."` → `main.py:_initial_state` builds a zeroed `TriageState` dict and calls `build_graph().invoke(state)`.
2. **Coordinator.** Reads `raw_issue`. If `issue_number` + `repo` are present, calls `fetch_github_issue` to pull the issue body. Invokes the LLM with the Senior-Engineering-Manager prompt. Parses the JSON reply and writes `is_valid_bug=True`, `title`, `description`, `tags=["payment","api"]`.
3. **Router.** `core/graph.py:route_after_coordinator` inspects `iteration_count < 5` and `is_valid_bug`. Returns the list `["classifier", "reproducer"]` — LangGraph interprets a list return as a **parallel fan-out**.
4. **Classifier (parallel).** Calls `keyword_severity_scanner(description)` — deterministic regex engine returns `suggested_severity="P0"` and the matched keyword list. LLM sees this evidence and confirms or overrides. Writes `severity="P0"`, `severity_evidence`, `severity_confidence`.
5. **Reproducer (parallel).** Extracts three 4+ character keywords from `title + description` (stopwords filtered), runs `codebase_searcher(keyword)` for each against `data/mock_codebase/`, de-duplicates file matches. Invokes LLM with the QA-Engineer prompt, parses JSON, writes `repro_steps`, `expected_behavior`, `actual_behavior`, `related_files`.
6. **Join.** LangGraph blocks the graph until both workers emit state updates. Their `logs: [LogEntry]` lists are merged by the **reducer** (`Annotated[list, add]`) — without this, one write would overwrite the other.
7. **Delegator.** Calls `developer_lookup(tags, severity)` which scores each developer: `score = 0.7·tag_overlap − 0.2·workload% + 0.1·tz_bonus`. Top 3 are returned. LLM picks one and drafts a Slack-formatted message; deterministic fallback (`_build_fallback_message`) fires if the LLM output is missing the severity emoji, title, or assignee handle. Writes `assignee`, `assignee_reason`, `notification_message`.
8. **Output.** `main.py` prints a summary block, writes all `logs` to `logs/run_<timestamp>.jsonl`, and optionally posts the notification to Slack via `post_to_slack` if `--post-to-slack` was passed.

Sad path: Coordinator sets `is_valid_bug=False` → router returns `"end_invalid"` → graph terminates → `main.py` exits with code 1 and prints *"(no notification — bug was rejected by Coordinator)"*.

Failsafe path: if `iteration_count >= 5` (never happens in normal runs because each agent increments at most once), router returns `"end_failed"`. This is the *Infinite Loops & Token Exhaustion* guard from Lecture 8.

---

## 5. Communication pattern — Message Passing via state

Agents **never** call each other directly. They communicate exclusively through the shared `TriageState` dict:

```
Coordinator.run(state) ── returns ──▶ partial {is_valid_bug, title, tags, logs:[...]}
                                         │
                                 LangGraph merges into state
                                         │
Classifier.run(state) ── reads tags, description ──▶ partial {severity, logs:[...]}
Reproducer.run(state) ── reads title, description ──▶ partial {repro_steps, logs:[...]}
                                         │
                              Reducer concatenates both logs lists
                                         │
Delegator.run(state) ── reads severity, tags, repro_steps ──▶ partial {assignee, notification_message}
```

This is **Message Passing Communication (MPC)** from Lecture 8. The state dict *is* the message bus.

### Why reducers matter

Classifier and Reproducer are launched concurrently. Both want to append a `LogEntry` to `state.logs`. A naive merge would drop one of the writes (last-write-wins). Instead we declare:

```python
# core/state.py
logs: Annotated[list[LogEntry], add]
```

`operator.add` is the reducer LangGraph uses to merge conflicting writes: lists get concatenated. Same pattern is used for `errors`. This is *Reducers and State Conflict Management* from Lecture 9 — one of the most load-bearing design decisions in the repo.

---

## 6. State schema

Full schema lives in [`../core/state.py`](../core/state.py). Summary:

| Field | Type | Written by | Notes |
|---|---|---|---|
| `raw_issue` | `str` | CLI | Input. |
| `issue_number`, `repo` | `int \| None`, `str \| None` | CLI | Optional GitHub source. |
| `is_valid_bug`, `title`, `description`, `tags` | `bool`, `str`, `str`, `list[str]` | Coordinator | Allowed tags: `auth`, `payment`, `database`, `api`, `ui`, `performance`, `security`, `mobile`. |
| `severity`, `severity_evidence`, `severity_confidence` | `Literal["P0","P1","P2","P3"]`, `list[str]`, `float` | Classifier | Confidence clamped to [0, 1]. |
| `repro_steps`, `expected_behavior`, `actual_behavior`, `related_files` | `list[str]`, `str`, `str`, `list[str]` | Reproducer | Files are relative paths under `data/mock_codebase/`. |
| `assignee`, `assignee_reason`, `notification_message` | `str`, `str`, `str` | Delegator | `notification_message` is Slack-flavoured markdown. |
| `logs` | `Annotated[list[LogEntry], add]` | All | **Reducer-appended**. |
| `iteration_count` | `int` | Coordinator (increments) | Failsafe. |
| `errors` | `Annotated[list[str], add]` | Any agent | **Reducer-appended**. |

---

## 7. Observability — JSONL execution traces

`core/logger.py` captures exactly what Lecture 9's *Tracing Execution Trees* requires: the prompt, the raw LLM output, the tool call, the tool output, and the latency.

Each agent builds a `LogEntry` at the end of its `run()`:

```python
log = build_log_entry(
    agent="classifier",
    system_prompt=SYSTEM_PROMPT,
    user_input=description,
    llm_output=response.content,
    tool_called="keyword_severity_scanner",
    tool_output=scan_result,
    latency_ms=int((time.time() - start) * 1000),
)
return {..., "logs": [log]}  # single-element list — reducer appends
```

After `graph.invoke(state)` returns, `main.py` calls `persist_run(run_id, state["logs"])` which writes all entries to `logs/run_<timestamp>.jsonl` — one JSON object per line. Pretty-print with:

```bash
cat logs/run_20260420_184233.jsonl | jq .
```

A fresh run produces **4 entries** (one per agent), each under ~3 KB. This file is the VIVA evidence — it proves every LLM call and every tool call that happened during the run.

---

## 8. Lecture-to-Implementation mapping (Appendix A)

| Lecture concept | Lecture | Where in the code |
|---|---|---|
| Coordinator-Worker-Delegator | Agent II | `core/graph.py` + four files in `agents/` |
| Specialization / Narrow agents | Agent II | Each `SYSTEM_PROMPT` in `agents/*.py` |
| Generalist trap | Agent II | Conscious choice of 4 agents over 1 monolith |
| ReAct framework | Agent I | Each agent: LLM → tool → re-invoke LLM with tool output |
| State as a graph | Agent II | `TriageState` TypedDict + `StateGraph(TriageState)` in `core/graph.py` |
| Message-passing communication | Agent II | Agents only mutate state; never call each other |
| Reducers / state-conflict management | Agent II | `Annotated[list[LogEntry], add]` in `core/state.py:61` |
| Graceful tool failure & recovery | Agent II | Every `tools/*.py` returns an `error` key, never raises |
| Custom tooling & security | Agent II | Type hints + docstrings + input validation on every tool |
| Tracing execution trees | Agent II | `core/logger.py` → `logs/run_*.jsonl` |
| LLM-as-a-Judge | Agent II | `tests/llm_judge.py` + `@pytest.mark.llm` tests |
| Unit-testing dilemma | Agent II | Property-based tests via `hypothesis` in `tests/test_*.py` |
| Golden datasets | Agent II | 20-bug labelled set in `data/golden_dataset.json` |
| Infinite-loop / token-exhaustion failsafe | Agent II | `MAX_ITERATIONS = 5` in `core/graph.py:20` |
| Hybrid symbolic + statistical ML | ML Lecture 01 | Classifier = regex scanner (symbolic) + LLM (statistical) |

---

## 9. What's deliberately *not* in this architecture

| Not done | Reason |
|---|---|
| No vector DB / RAG | The *Reproducer*'s keyword search over `data/mock_codebase/` is deterministic and sufficient for the demo. Adding embeddings would blow out the memory budget on the M1. |
| No agent-to-agent messaging protocol | MPC via state is simpler and matches the lecture pattern exactly. |
| No retry loop between Coordinator and workers | Coordinator emits once; downstream agents accept whatever it produced. A retry loop would need a judge + reward signal, which is out of scope. |
| Slack notifier is a tool, not an agent | It does no reasoning. Making it an agent would inflate the system without adding lecture-mapped value. |
| No production deployment (Docker, CI/CD) | Assignment scope is local demo + report. `main.py` is the full product. |

---

## 10. Related documents

- [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) — the full master plan (design-time spec).
- [`PROJECT_GUIDE.md`](PROJECT_GUIDE.md) — onboarding guide for teammates (setup, VIVA prep, troubleshooting).
- [`agent_prompts.md`](agent_prompts.md) — verbatim system prompts for all 4 agents.
- [`diagrams/workflow.md`](diagrams/workflow.md) — Mermaid + Graphviz sources for the workflow diagram.
- [`phases/`](phases/) — per-phase implementation guides.
- [`../README.md`](../README.md) — top-level quick-start.
