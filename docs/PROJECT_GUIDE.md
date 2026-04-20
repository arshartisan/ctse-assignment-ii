# Bug Triage Multi-Agent System — Team Project Guide

> **Audience:** all four teammates, including anyone opening the repo for the first time.
> **Scope:** what the system is, how it works, how to set it up on a fresh laptop, how to run it, how to test it, how each implementation detail maps back to the CTSE lecture notes, and what you need to prepare for the VIVA.
>
> Course: **SE4010 — Current Trends in Software Engineering**, SLIIT.
> Assignment: **Assignment II — Machine Learning (Multi-Agent System)**.
> Team size: **4 members.**

---

## Table of Contents

1. [What this project is](#1-what-this-project-is)
2. [Lecture-to-implementation mapping](#2-lecture-to-implementation-mapping)
3. [Architecture — how the MAS works](#3-architecture--how-the-mas-works)
4. [Prerequisites](#4-prerequisites)
5. [First-time setup on a cloned repo](#5-first-time-setup-on-a-cloned-repo)
6. [Running the MAS](#6-running-the-mas)
7. [Testing the MAS](#7-testing-the-mas)
8. [Development journey — the steps we followed](#8-development-journey--the-steps-we-followed)
9. [VIVA preparation](#9-viva-preparation)
10. [Troubleshooting](#10-troubleshooting)
11. [Glossary](#11-glossary)

---

## 1. What this project is

### 1.1 The problem
Software teams receive hundreds of bug reports every week through GitHub Issues, Jira, email, Slack, etc. A senior engineer has to read each one, decide whether it is a real bug, assign a severity (P0…P3), write reproduction steps, find the right developer to own it, and write a team notification. This is slow, repetitive, and pulls senior engineers away from real work.

### 1.2 The solution
A **Multi-Agent System (MAS)** that does all four of those jobs end-to-end, locally, for free. You feed it a raw bug description (or a GitHub issue number), and it emits a fully-triaged ticket with severity, reproduction steps, code-file pointers, assignee, and a Slack-formatted notification message.

### 1.3 The constraint
Per the assignment brief we **must** use local SLMs via **Ollama** (no paid APIs). So the entire pipeline runs offline using one small open-source model (`qwen2.5:3b`, ~2 GB).

### 1.4 What you get when you run it
```text
$ python main.py --bug "All checkout attempts return 'card declined' even on valid cards."

============================================================
Title:     All checkout attempts fail with 'card declined'
Valid bug: True
Severity:  P0
Assignee:  Ben Silva
Log file:  logs/run_20260420_184233.jsonl
============================================================
🚨 *[P0] All checkout attempts fail with 'card declined'*
Assigned to: @Ben Silva
SLA: 2h

Summary: Since this morning every checkout returns 'card declined' from the gateway...

Repro steps:
1. Open the checkout page with a valid test card.
2. Submit the order.
3. Observe the 'card declined' error returned by the gateway.
```

That output is produced by four agents cooperating over a shared state object.

---

## 2. Lecture-to-implementation mapping

This is the single most important table for the VIVA. Every design choice we made has a lecture concept behind it — examiners will ask you to justify decisions, and "because the lecture said so" is the right answer (with specifics).

| Lecture concept | Lecture | Where in our code | Why |
|---|---|---|---|
| **Coordinator–Worker–Delegator (CWD) architecture** | Agent II | `core/graph.py` + 4 files in `agents/` | Matches the lecture's recommended pattern for a multi-agent pipeline. |
| **Specialization / narrow agents** | Agent II | Each agent has a focused `SYSTEM_PROMPT` (e.g. `agents/classifier.py:16-36`) | Avoids the "generalist trap" — each prompt is short and single-purpose. |
| **Why multi-agent over single-agent** | Agent II | whole repo | Single agent = persona confusion + prompt dilution. |
| **ReAct framework** (Thought → Action → Observation) | Agent I | Each agent: LLM reasons → calls tool → reads tool output → emits final JSON | Visible in `agents/classifier.py:run` (call `keyword_severity_scanner`, then re-invoke LLM with the result). |
| **State as a graph** | Agent II | `core/state.py` `TriageState` TypedDict | LangGraph `StateGraph` is wired over this TypedDict. |
| **Message-passing communication (MPC)** | Agent II | Every `run()` returns a partial `dict` update | Agents never call each other directly — they only mutate state. |
| **Reducers / state-conflict management** | Agent II | `logs: Annotated[list[LogEntry], add]` in `core/state.py:61` | Classifier + Reproducer run in parallel; without the reducer one of their log writes would overwrite the other. |
| **Tracing execution trees** | Agent II | `core/logger.py` → `logs/run_*.jsonl` | Every agent call is recorded with prompt, LLM output, tool call, tool output, and latency. |
| **Graceful tool failure & recovery** | Agent II | Every tool in `tools/` returns an `error` key, never raises | Lets the LLM decide how to recover without the whole graph crashing. |
| **Custom tooling & security** | Agent II | Strict type hints + docstrings with Args/Returns/Example; input validation before any I/O | All five tool modules follow the same template. |
| **LLM-as-a-Judge** | Agent II | `tests/llm_judge.py` + `@pytest.mark.llm` tests | Uses the same local model as an evaluator with a stricter prompt. |
| **Unit-testing dilemma / property-based tests** | Agent II | `tests/test_classifier.py` uses `hypothesis` | String-equality tests don't work for LLM output; we test *invariants* instead. |
| **Golden datasets** | Agent II | `data/golden_dataset.json` (20 labelled bugs, 5 per member) | Ground truth for both per-agent and end-to-end evaluation. |
| **Infinite-loop / token-exhaustion failsafe** | Agent II | `MAX_ITERATIONS = 5` in `core/graph.py:20` and used by `route_after_coordinator` | Hard cap on loops. |
| **Parallel fan-out** | Agent II | `route_after_coordinator` returns `["classifier", "reproducer"]` | LangGraph interprets the list as a fan-out; both workers run concurrently. |
| **Conditional routing** | Agent II | `graph.add_conditional_edges("coordinator", route_after_coordinator, {...})` | Short-circuits to `END` when `is_valid_bug=false` or the iteration cap is hit. |

**Bonus (ML Lecture 01):** the Classifier blends a deterministic rule-based regex scanner with an LLM. That hybrid "symbolic + statistical" design is a textbook ML pattern and is defensible under the ML lecture's theme of *when to use learned models vs. hand-coded rules*.

---

## 3. Architecture — how the MAS works

### 3.1 High-level picture

```
        ┌───────────────────────────────┐
        │ Raw bug report (CLI input)    │
        └───────────────┬───────────────┘
                        ▼
        ┌───────────────────────────────┐
        │ Coordinator  (Senior Eng. Mgr)│   tool: fetch_github_issue
        │ → is_valid_bug, title, tags   │
        └───────────────┬───────────────┘
                        │
              is_valid_bug && iter<5?
                ┌───────┴───────┐
                │ NO            │ YES (parallel fan-out)
                ▼               ▼
              END   ┌──────────────┐     ┌──────────────┐
                    │ Classifier   │     │ Reproducer   │
                    │ (SRE)        │     │ (QA Eng)     │
                    │ severity P0-3│     │ repro steps +│
                    │ +confidence  │     │ related files│
                    │ tool:        │     │ tool:        │
                    │ severity_    │     │ codebase_    │
                    │ scanner      │     │ searcher     │
                    └──────┬───────┘     └──────┬───────┘
                           └──────────┬─────────┘
                                      ▼
                        ┌──────────────────────────┐
                        │ Delegator (Team Lead)    │  tool: developer_lookup
                        │ → assignee + Slack msg   │  (optional) post_to_slack
                        └───────────┬──────────────┘
                                    ▼
                                   END
```

See `docs/diagrams/workflow.md` for the Mermaid + Graphviz sources that render the same diagram as an image for the report/video.

### 3.2 Shared state (`core/state.py`)
Everything flows through a single `TriageState` TypedDict. Each agent reads fields it needs and returns a *partial* dict that LangGraph merges back in.

Key field: `logs: Annotated[list[LogEntry], add]`. The `add` reducer is what makes the parallel fan-out safe — see §2.

### 3.3 The four agents

| # | File | Persona | Reads | Writes | Tool it calls |
|---|---|---|---|---|---|
| 1 | `agents/coordinator.py` | Senior Engineering Manager | `raw_issue`, `issue_number`, `repo` | `is_valid_bug`, `title`, `description`, `tags` | `fetch_github_issue` (only if `issue_number` provided) |
| 2 | `agents/classifier.py` | Site Reliability Engineer | `description` | `severity`, `severity_evidence`, `severity_confidence` | `keyword_severity_scanner` (deterministic regex) |
| 3 | `agents/reproducer.py` | QA Engineer | `title`, `description` | `repro_steps`, `expected_behavior`, `actual_behavior`, `related_files` | `codebase_searcher` (grep over `data/mock_codebase/`) |
| 4 | `agents/delegator.py` | Team Lead | `tags`, `severity`, `title`, `description`, `repro_steps` | `assignee`, `assignee_reason`, `notification_message` | `developer_lookup` (JSON DB of 6 engineers) |

All four follow the exact same template:
1. build a system prompt,
2. call the tool(s),
3. call `get_llm()` with `[system, user]` messages,
4. parse the JSON response via `agents/_parsing.py` (tolerates code fences),
5. on parse failure, re-prompt once with *"Return ONLY valid JSON"*,
6. fall back to deterministic defaults (scanner suggestion, top candidate, etc.),
7. record a `LogEntry`,
8. return a partial state update.

### 3.4 The five tools

| File | Input | Output | Defensive behaviour |
|---|---|---|---|
| `tools/github_fetcher.py` | `issue_number`, `repo` | `{title, body, labels, state, created_at, error}` | 10 s timeout; handles 404/403/timeouts as error dicts. |
| `tools/severity_scanner.py` | `text` | `{suggested_severity, matched_keywords, confidence, error}` | Priority-ordered regex rules (P0 > P1 > P2 > P3); confidence from match density. |
| `tools/codebase_searcher.py` | `keyword`, `directory` | `{matches[], total_files_scanned, error}` | Rejects keywords < 3 chars; whitelists `.py/.js/.ts/.java/.go/.rs`; caps at 10 matches. |
| `tools/developer_lookup.py` | `tags`, `severity` | `{candidates[], error}` | Score = `0.7·tag_overlap − 0.2·workload% + 0.1·tz_bonus`; top 3 returned. |
| `tools/slack_notifier.py` | `message` | `{posted, status_code, error}` | Requires `SLACK_WEBHOOK_URL`; 10 s timeout. Only used when `--post-to-slack` is passed. |

Every tool obeys the *Graceful Tool Failure* pattern: never `raise`, always return an `error` key. This is one of the strongest lecture-mapped design choices in the repo.

### 3.5 The orchestrator (`core/graph.py`)
Tiny, readable. 65 lines. Wires nodes, registers one conditional edge, relies on the reducer for parallel log merging.

### 3.6 Observability (`core/logger.py` + `logs/run_*.jsonl`)
Every agent call appends one JSON line to `logs/run_<timestamp>.jsonl` containing:
- timestamp
- agent name
- system prompt (truncated to 500 chars)
- user input (1000 chars)
- raw LLM output (2000 chars)
- tool called + tool output (1000 chars)
- latency in milliseconds

This file **is the VIVA evidence**. Show it in the demo.

---

## 4. Prerequisites

What each teammate needs installed on their laptop before cloning the repo.

### 4.1 Baseline
| Software | Version | Why |
|---|---|---|
| **Python** | 3.10+ (3.11 recommended) | Runtime. |
| **pip** | latest | Installing dependencies. |
| **Git** | any | Cloning. |
| **Ollama** | latest | Local LLM runtime — **mandatory**, non-negotiable. |
| **Ollama model** | `qwen2.5:3b` (~2 GB) | The brain. |
| (optional) **VS Code** or **PyCharm** | — | IDE. |
| (optional) **jq** | any | Pretty-printing `logs/run_*.jsonl` during demos. |

### 4.2 Hardware
- **Minimum:** 8 GB RAM machine (e.g. MacBook Air M1) — the 3 B model runs at 15–20 tok/s there. Anything smaller and the model will swap heavily.
- **Recommended:** 16 GB+ RAM — 25+ tok/s, much snappier demos.
- **Disk:** ~3 GB free (model + venv + repo).

### 4.3 Platforms
Works on macOS, Linux, and Windows 10/11. The project targets bash-style shells; on Windows use **Git Bash**, **WSL**, or **PowerShell** (commands shown below use bash syntax — on PowerShell replace `source .venv/bin/activate` with `.\.venv\Scripts\activate`).

---

## 5. First-time setup on a cloned repo

This section is the one to send to the other three teammates verbatim.

### 5.1 Install Ollama

**macOS / Linux:**
```bash
curl -fsSL https://ollama.com/install.sh | sh
```

**Windows:**
Download the installer from <https://ollama.com/download> and run it. After install, Ollama starts automatically as a background service and listens on `http://localhost:11434`.

Verify it is running:
```bash
curl http://localhost:11434/api/tags
# Expect a JSON response like {"models":[...]}
```

### 5.2 Pull the model
```bash
ollama pull qwen2.5:3b
```

This downloads about 2 GB. Do this on a good connection. Verify:
```bash
ollama list
# qwen2.5:3b should appear in the output
```

If your machine struggles (≤ 4 GB free RAM), fall back to `qwen2.5:1.5b` — see §10 *Troubleshooting*.

### 5.3 Clone and enter the repo
```bash
git clone <repo-url> bug-triage-mas
cd bug-triage-mas
```

### 5.4 Create a virtual environment
```bash
python -m venv .venv
source .venv/bin/activate           # macOS / Linux
# OR on Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# OR on Windows Git Bash:
source .venv/Scripts/activate
```

Your shell prompt should now be prefixed with `(.venv)`.

### 5.5 Install Python dependencies
```bash
pip install --upgrade pip
pip install -e ".[dev]"
```

This installs:
- **runtime**: `langgraph`, `langchain-ollama`, `langchain-core`, `pydantic`, `requests`, `python-dotenv`
- **dev**: `pytest`, `pytest-asyncio`, `hypothesis`, `ruff`, `mypy`

### 5.6 Configure environment variables
```bash
cp .env.example .env
```

Defaults in `.env` are fine. The important lines:
```
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_BASE_URL=http://localhost:11434
SLACK_WEBHOOK_URL=
```

Leave `SLACK_WEBHOOK_URL` blank unless you want the demo to actually post into a Slack channel — not required for the VIVA.

### 5.7 Smoke test the install
```bash
python main.py --bug "Login page crashes on mobile Safari iOS 17"
```

You should see the 4-agent pipeline run, then a severity badge and assignee printed. First run can take 10–30 s on the M1; subsequent runs are faster (model stays warm in Ollama).

If this works you are fully set up.

---

## 6. Running the MAS

### 6.1 The CLI
`main.py` is the entry point and accepts three flag combinations:

```bash
# A) Raw bug description (most common — use this for the demo)
python main.py --bug "Users report login button does nothing on Safari iOS 17"

# B) GitHub issue number (pulls body from the public GitHub API)
python main.py --issue 123 --repo octocat/Hello-World

# C) Same as A or B, plus post the final notification into Slack
python main.py --bug "..." --post-to-slack
```

The CLI prints a summary block then the full Slack-formatted message. Every run also writes a JSONL trace to `logs/run_<timestamp>.jsonl`.

Exit code: `0` on success, `1` if the Coordinator rejected the input or the iteration cap fired.

### 6.2 Example flow (happy path, bug_004 from the golden dataset)
1. Coordinator receives the raw text, emits `is_valid_bug=true`, `tags=["payment","api"]`.
2. Router returns `["classifier","reproducer"]` → parallel fan-out.
3. Classifier sees the word "fail" + payment context → severity `P0`.
4. Reproducer extracts keywords `["checkout", "attempts", "card"]` → searches `data/mock_codebase/` → finds `payment.service.ts`, writes 4-step repro.
5. Both workers finish; LangGraph joins the state.
6. Delegator calls `developer_lookup(tags=["payment","api"], severity="P0")`, picks Ben Silva (expertise match + in business hours = P0/P1 tz bonus), drafts the Slack message.
7. `main.py` prints the summary + message, writes the JSONL trace.

### 6.3 Inspecting a run
```bash
# List all runs
ls logs/

# Pretty-print the latest
cat logs/$(ls logs/ | tail -1) | jq .
```

You will see four entries (one per agent) with prompts, LLM outputs, tool calls, tool outputs, and latencies. **This is your VIVA evidence.**

### 6.4 The mock codebase
`data/mock_codebase/` contains five NestJS-flavoured TypeScript files (`auth.service.ts`, `payment.service.ts`, `api.controller.ts`, `database.service.ts`, `search.controller.ts`) that are used only by the Reproducer's `codebase_searcher` tool. They are not compiled — they are text files seeded with keywords and `@Injectable()`-decorator structure so the grep matches look realistic when we demo.

The four Python golden-dataset files used to live here (`auth.py`, `payment.py`, `database.py`, `api_handler.py`); we swapped them for `.ts` equivalents so the Reproducer's `related_files` output matches our team's real NestJS stack. Test fixtures build their own throwaway `.py` tree under `tmp_path`, so this swap does not break any tests.

---

## 7. Testing the MAS

We have two tiers of tests because of the *Unit-testing dilemma* from Lecture 9 — deterministic vs. LLM-driven.

### 7.1 Deterministic tier (fast, always runs)
- Property-based tests on tools using `hypothesis`.
- Shape-based assertions on agent outputs (severity ∈ {P0..P3}, 0 ≤ confidence ≤ 1, etc.).
- No Ollama required.

```bash
pytest -m "not llm and not integration" -q
```

This runs in under 5 seconds and is what a CI without a GPU would run.

### 7.2 Semantic tier (LLM + integration)
- `@pytest.mark.llm` tests use `tests/llm_judge.py` to score agent outputs on a 1–5 scale.
- `@pytest.mark.integration` tests run the full graph over `data/golden_dataset.json`.
- These tests **auto-skip** if Ollama is unreachable (`tests/conftest.py:46` does a socket check on `OLLAMA_BASE_URL`). So CI on a GPU-less runner still goes green; locally with Ollama running, they actually execute.

```bash
# Full suite — assumes ollama serve is up and the model is pulled
pytest -q

# Only the LLM tier
pytest -m llm -q

# Only the end-to-end integration tests
pytest -m integration -q
```

### 7.3 The golden dataset (`data/golden_dataset.json`)
20 labelled bug reports, 5 per member. Each entry:
```json
{
  "id": "bug_004",
  "owner": "member1",
  "title": "All checkout attempts fail with 'card declined' even on valid cards",
  "description": "...",
  "tags": ["payment", "api"],
  "expected_severity": "P0",
  "expected_assignee_expertise": ["payment"]
}
```
`expected_severity: null` means "this is not a valid bug report" (feature request or question) — the Coordinator must reject it.

### 7.4 What to run before submitting
```bash
# 1. Deterministic tier (must be 100% green)
pytest -m "not llm and not integration" -v

# 2. Integration tier (must be green with Ollama running)
pytest -m integration -v

# 3. One manual smoke run, captured for the video
python main.py --bug "All checkout attempts fail with 'card declined' even on valid cards"
cat logs/run_<timestamp>.jsonl | jq .
```

---

## 8. Development journey — the steps we followed

The repo was built in seven phases (see `docs/phases/`). Knowing this order helps in the VIVA when the examiner asks *"how did you decide the build sequence?"*.

| Phase | Deliverable | Why before the next |
|---|---|---|
| **A. Foundation** | `pyproject.toml`, `core/state.py`, `core/llm.py`, `core/logger.py`, `.env.example` | Nothing else compiles without these. |
| **B. Data fixtures** | `data/developers.json`, `data/golden_dataset.json`, `data/mock_codebase/` | Tools & tests are useless without realistic data. |
| **C. Tools (×4 + Slack)** | `tools/github_fetcher.py`, `tools/severity_scanner.py`, `tools/codebase_searcher.py`, `tools/developer_lookup.py`, `tools/slack_notifier.py` | Each agent depends on exactly one tool. Built in parallel, one per member. |
| **D. Agents (×4)** | `agents/coordinator.py`, `agents/classifier.py`, `agents/reproducer.py`, `agents/delegator.py` | Each imports its tool; all follow one template. |
| **E. Orchestration** | `core/graph.py` (65 lines), `main.py` | Can only wire the graph once the 4 agents compile. |
| **F. Testing** | `tests/conftest.py`, `tests/llm_judge.py`, `tests/test_*.py`, `tests/test_integration.py` | Validates the wiring works. |
| **G. Documentation** | `docs/IMPLEMENTATION_PLAN.md`, `docs/diagrams/workflow.md`, this file | For the report, video, and VIVA. |

One late-phase change we made: swapped `data/mock_codebase/*.py` → `*.ts` (NestJS-flavoured) to match the team's real stack and make the `related_files` output more realistic for the demo. Zero test changes needed because the pytest `mock_codebase` fixture creates its own isolated `.py` tree under `tmp_path`.

---

## 9. VIVA preparation

This is the part the whole team should rehearse together.

### 9.1 Deliverables you must have ready
- [ ] **Source repo** pushed to GitHub, cleanly cloneable.
- [ ] **Technical report** (4–8 pages). Outline is in `docs/IMPLEMENTATION_PLAN.md` §14.
- [ ] **Demo video** (4–5 min). Script in §9.4 below.
- [ ] **Architecture diagram** (render the Mermaid in `docs/diagrams/workflow.md` to PNG/SVG).
- [ ] **At least one live-runnable machine** with Ollama + the model pulled on the VIVA day.

### 9.2 Likely VIVA questions (and the one-line answer each member should memorize)

**Architecture**
1. *Why did you choose multi-agent instead of a single agent?* → Generalist-trap / persona-confusion / prompt-dilution (Agent II Lecture). One prompt trying to classify, repro, and assign all at once is worse than four focused prompts.
2. *Why the CWD pattern specifically?* → The lecture presents it as the standard pattern for a pipeline where one entry-point decides whether to dispatch, workers do narrow specialised work in parallel, and a final agent joins + communicates the result. Our workflow maps 1-to-1.
3. *Why LangGraph and not pure LangChain chains?* → Explicit `StateGraph`, conditional edges, native parallel fan-out, and built-in reducer support for state merging. Chains are linear; a graph is the right primitive here.
4. *Walk me through a single request.* → See §6.2. Rehearse it with the bug_004 example.

**State & parallelism**
5. *Why does `logs` have an `Annotated[list, add]` reducer?* → Classifier and Reproducer run in parallel; without the reducer one's log write would overwrite the other's. `operator.add` concatenates the two lists into one.
6. *How does the fan-out actually happen in code?* → `route_after_coordinator` returns a list `["classifier", "reproducer"]`; LangGraph interprets a list return as a fan-out and schedules both nodes. See `core/graph.py:34`.
7. *What happens if one worker fails?* → It writes an `errors` list into state (also reducer-appended). The Delegator still runs with whatever fields are populated; fallback logic kicks in.

**Tools**
8. *Why do your tools return an `error` key instead of raising?* → *Graceful tool failure* (Agent II Lecture). Lets the LLM/agent code decide how to recover; avoids crashing the whole graph on a transient network error.
9. *Show me the input validation in a tool.* → `tools/github_fetcher.py:37-45` — checks `issue_number` is a positive int and `repo` is `owner/name` before any HTTP call.
10. *Why does the Classifier use a regex scanner AND an LLM?* → Belt-and-braces. The scanner gives us a deterministic suggestion + high-signal keyword evidence; the LLM sees the evidence and can override with context. If the LLM's answer is malformed we fall back to the scanner's suggestion (`agents/classifier.py:82-89`).

**Observability & testing**
11. *Show me where a single LLM call is traced.* → `core/logger.py:17-43` `build_log_entry(...)`; every agent appends one via `build_log("<agent>", ...)`.
12. *What makes a test "LLM-aware"?* → `@pytest.mark.llm` + auto-skip in `tests/conftest.py:58-65` if the socket to Ollama fails. Keeps CI green on machines without the model.
13. *What is "LLM-as-a-Judge" and where is it?* → `tests/llm_judge.py` — same local model with a stricter judge prompt that scores an answer 1-5 against a rubric. Used in semantic tests where string equality is meaningless.
14. *How do you handle the unit-testing dilemma?* → Property-based assertions (severity must be one of 4, confidence in [0,1], no exceptions on arbitrary input) + semantic-correctness via the judge + golden-dataset regression.

**Model & infrastructure**
15. *Why `qwen2.5:3b`?* → Team's weakest machine is 8 GB M1. This model is ~2 GB, runs at 15-20 tok/s there, and is specifically tuned for tool-calling + structured JSON — exactly what our agents require.
16. *How long does one run take?* → ~15-25 s on an M1, ~8-12 s on a 16 GB Intel laptop. Cold-start is slower because Ollama has to load the model.

**Failsafes**
17. *What stops the system looping forever?* → `MAX_ITERATIONS = 5` in `core/graph.py:20`, checked in `route_after_coordinator` before fanning out. (Lecture 8: *Infinite Loops and Token Exhaustion*.)
18. *What if the LLM returns invalid JSON?* → Each agent re-prompts once with "Return ONLY valid JSON" and, if still bad, uses safe defaults (e.g. scanner's severity suggestion, top-ranked developer).

### 9.3 Per-member talking points
Each member should be ready to explain **their agent** and **their tool**, and hand-wave confidently about the other three.

| Member | Agent | Tool | Test file |
|---|---|---|---|
| 1 | `coordinator.py` | `github_fetcher.py` | `test_coordinator.py` |
| 2 | `classifier.py` | `severity_scanner.py` | `test_classifier.py` |
| 3 | `reproducer.py` | `codebase_searcher.py` | `test_reproducer.py` |
| 4 | `delegator.py` | `developer_lookup.py` | `test_delegator.py` |

Shared sections (be ready to answer as a pair):
- Members 1 + 2: `core/state.py` and `core/graph.py`.
- Members 3 + 4: `core/llm.py` and `core/logger.py`.

### 9.4 Demo video script (4-5 min)
1. **0:00–0:30** — Problem statement slide. "Software teams spend X hours/week manually triaging bugs."
2. **0:30–1:00** — Architecture diagram walkthrough (render `docs/diagrams/workflow.md` Mermaid source to PNG and talk over it for 30 s).
3. **1:00–3:00** — Live run. Terminal shows `python main.py --bug "..."` on a golden-dataset P0 bug. Show the 4 agents activating, then the Slack message output.
4. **3:00–4:00** — Open `logs/run_<ts>.jsonl` in an editor, point at each agent's entry, highlight the tool call + latency fields. Run `pytest -m "not llm and not integration"` and show green.
5. **4:00–4:30** — Individual contribution montage (one slide per member listing *their agent + tool + test file + one interesting defensive choice they made*).

### 9.5 Day-of-VIVA checklist
- [ ] `ollama serve` is running.
- [ ] `ollama list` shows `qwen2.5:3b`.
- [ ] Repo is on `main`, no uncommitted garbage.
- [ ] `.venv` activated, `python main.py --bug "login crashes"` has been dry-run once to warm the model.
- [ ] One fresh `logs/run_*.jsonl` open in an editor ready to scroll.
- [ ] Mermaid diagram exported to PNG on desktop.
- [ ] Internet on (the Coordinator's `fetch_github_issue` tool uses the public GitHub API — optional to demo).
- [ ] Each member has read §2, §3, and the system prompt of their own agent end-to-end.

---

## 10. Troubleshooting

### 10.1 `ConnectionError: ... localhost:11434`
Ollama is not running. Fix:
```bash
# macOS/Linux — run in a separate terminal
ollama serve
# Windows — open the Ollama app (it runs as a tray service)
```
Then retry. The pytest suite will auto-skip LLM tests instead of failing when Ollama is down.

### 10.2 `model 'qwen2.5:3b' not found`
You did not run `ollama pull qwen2.5:3b`. Do it now.

### 10.3 Model is too slow on my laptop
Edit `.env`:
```
OLLAMA_MODEL=qwen2.5:1.5b
```
Then `ollama pull qwen2.5:1.5b`. This halves memory use at some cost to JSON quality; acceptable for the demo on low-RAM machines.

### 10.4 `pip install -e ".[dev]"` fails
Almost always a Python version mismatch. The project requires **≥ 3.10**. Verify with `python --version`.

### 10.5 Classifier returns gibberish / invalid JSON on some bugs
Expected on a 3 B model occasionally. The agents handle it: one re-prompt, then fall back to deterministic defaults. Check `errors` in the final state and the `llm_raw_output` field in the JSONL trace.

### 10.6 `tests/test_integration.py` fails intermittently
The 3 B model is non-deterministic. If you need stable tests, lower temperature in `core/llm.py:23` (it is already 0.1; could drop to 0.0). Accept some flake — document it in the report.

### 10.7 Slack webhook returns 400 / 404
`SLACK_WEBHOOK_URL` is wrong or the webhook was revoked. The `--post-to-slack` flag is optional — for the VIVA, you do not need to post to a real channel.

### 10.8 "I broke the repo, how do I reset?"
```bash
git status
git stash
git pull --rebase origin main
```
Do **not** `git reset --hard` without checking `git status` first — you may have uncommitted work.

---

## 11. Glossary

- **Agent** — a Python function (`run(state) -> dict`) that wraps a system prompt + one tool + some parsing.
- **CWD** — Coordinator-Worker-Delegator, the 4-agent pattern from the Agent II lecture.
- **Fan-out** — LangGraph running two nodes in parallel from one source.
- **Golden dataset** — a labelled set of bug reports used as ground truth for evaluation.
- **Graceful tool failure** — the convention that tools return an `error` key instead of raising.
- **LangGraph** — the orchestration library we use; a state graph of agent nodes.
- **LLM-as-a-Judge** — using the LLM itself as an evaluator for semantic-correctness tests.
- **MAS** — Multi-Agent System.
- **Ollama** — a local runtime for running open-source LLMs (`qwen2.5:3b` in our case).
- **P0/P1/P2/P3** — severity scale: critical / high / medium / low.
- **Property-based testing** — testing invariants (e.g. "severity is always one of four values") rather than exact outputs, using `hypothesis`.
- **ReAct** — the Thought → Action → Observation loop each agent runs (LLM decides → tool runs → LLM re-reads → emits JSON).
- **Reducer** — a function (here `operator.add`) used by LangGraph to merge parallel writes to the same state field.
- **SLM** — Small Language Model (≤ ~7 B params). `qwen2.5:3b` is one.
- **TriageState** — the TypedDict in `core/state.py` that every agent reads from and writes into.
- **Tool** — a plain Python function with strict types and an `error` field; called by one agent.

---

**End of guide.** If anything here is wrong or out of date, update *this file* — do not maintain a separate copy.
