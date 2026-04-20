# Phase D — Agents

## Phase Summary

Build the four specialized LLM agents that make up the Coordinator-Worker-Delegator (CWD) pattern: **Coordinator** (triage lead), **Classifier** (severity worker), **Reproducer** (QA worker), and **Delegator** (assignment + notifier). Each agent is a Python module exporting a single `run(state: TriageState) -> dict` function that returns a partial state update.

## Goal

Four importable `agents/<name>.py` modules. Each agent: receives state, calls its system prompt + LLM, optionally invokes its assigned tool, returns a typed partial state dict including a log entry.

## Prerequisites

- Phase A complete (`core/state.py`, `core/llm.py`, `core/logger.py`).
- Phase C complete (each agent imports exactly one tool).
- Phase B recommended (`developers.json` required for the Delegator's tool to work at runtime).

## What to Build (Checklist)

- [ ] `agents/__init__.py` (empty)
- [ ] `agents/coordinator.py` — uses `fetch_github_issue`
- [ ] `agents/classifier.py` — uses `keyword_severity_scanner`
- [ ] `agents/reproducer.py` — uses `codebase_searcher`
- [ ] `agents/delegator.py` — uses `developer_lookup`

## Team Allocation

| Member | Agent | File | Tool imported |
|---|---|---|---|
| Member 1 | Coordinator | `agents/coordinator.py` | `tools/github_fetcher.py` |
| Member 2 | Classifier | `agents/classifier.py` | `tools/severity_scanner.py` |
| Member 3 | Reproducer | `agents/reproducer.py` | `tools/codebase_searcher.py` |
| Member 4 | Delegator | `agents/delegator.py` | `tools/developer_lookup.py` |

## Shared Template (all 4 agents)

Every agent file exports a `run(state: TriageState) -> dict`. Structure:

```python
import time
import json
from core.llm import get_llm
from core.logger import build_log_entry
from core.state import TriageState

SYSTEM_PROMPT = """..."""   # see per-agent specs below


def run(state: TriageState) -> dict:
    start = time.time()
    # 1. (Optional) call the agent's tool for grounding
    # 2. Build prompt messages
    # 3. llm.invoke(...)
    # 4. Parse JSON from the LLM response
    # 5. Build a log entry via build_log_entry(...)
    # 6. Return a partial state dict + logs=[log]
    ...
```

**JSON parsing:** be tolerant — strip code fences, retry once if the first parse fails. On total failure, append to `errors` and return safe defaults so the graph can continue.

---

## Detailed Specs

### D.1 Agent 1 — Coordinator (Member 1)

- **File:** `agents/coordinator.py`
- **Persona:** Senior engineering manager
- **Tool:** `fetch_github_issue`
- **Output fields:** `is_valid_bug`, `title`, `description`, `tags`

**System Prompt:**

```
You are a Senior Engineering Manager running triage for a software team.
Your job is to read incoming bug reports and determine:
1. Is this actually a bug (not a feature request, question, or duplicate)?
2. What is the concise title (max 80 chars)?
3. What is the core description (2-4 sentences)?
4. What tags apply? Choose from: ["auth", "payment", "database", "api", "ui", "performance", "security", "mobile"]

CONSTRAINTS:
- Respond ONLY in valid JSON matching this schema:
{
  "is_valid_bug": boolean,
  "title": string,
  "description": string,
  "tags": string[]
}
- Do not add explanations outside the JSON.
- If the report is too vague to classify, set is_valid_bug=false and explain in description.

You MUST call the fetch_github_issue tool if the input contains an issue number
reference (e.g., "#123" or "issue 456"). Otherwise work with the raw text provided.
```

**Pseudocode:**

```python
def run(state: TriageState) -> dict:
    start = time.time()
    raw = state["raw_issue"]

    # Optional: fetch from GitHub if issue number referenced
    if state.get("issue_number") and state.get("repo"):
        fetched = fetch_github_issue(state["issue_number"], state["repo"])
        if "error" not in fetched:
            raw = f"{fetched['title']}\n\n{fetched['body']}"

    # Call LLM with system prompt + raw issue
    response = llm.invoke(SYSTEM_PROMPT, raw)
    parsed = parse_json_response(response)

    # Build log entry
    log = build_log("coordinator", SYSTEM_PROMPT, response, ...)

    return {
        "is_valid_bug": parsed["is_valid_bug"],
        "title": parsed["title"],
        "description": parsed["description"],
        "tags": parsed["tags"],
        "logs": [log],
    }
```

---

### D.2 Agent 2 — Classifier (Member 2)

- **File:** `agents/classifier.py`
- **Persona:** Security-focused Site Reliability Engineer
- **Tool:** `keyword_severity_scanner`
- **Output fields:** `severity`, `severity_evidence`, `severity_confidence`

**System Prompt:**

```
You are a Site Reliability Engineer specializing in incident severity.
Classify bugs on this strict scale:

- P0 (Critical): Production down, data loss, security breach, payment failures.
- P1 (High): Major feature broken for most users, no workaround.
- P2 (Medium): Feature broken for some users OR workaround exists.
- P3 (Low): Cosmetic, minor UX issues, edge cases.

PROCESS:
1. Call the severity_scanner tool with the bug description to get keyword evidence.
2. Use the tool's evidence PLUS your reasoning to finalize severity.
3. Your final severity may differ from the tool's suggestion if context warrants it.

OUTPUT (JSON only):
{
  "severity": "P0" | "P1" | "P2" | "P3",
  "severity_evidence": [string],  // keywords + your reasoning
  "severity_confidence": float (0.0-1.0)
}

Do NOT output anything outside this JSON.
```

**Behavior:** always call `keyword_severity_scanner(state["description"])` first, include the returned `matched_keywords` in the LLM prompt so the agent can reason over evidence, then parse the LLM's final JSON as its answer.

---

### D.3 Agent 3 — Reproducer (Member 3)

- **File:** `agents/reproducer.py`
- **Persona:** QA engineer who writes clear reproduction steps
- **Tool:** `codebase_searcher`
- **Output fields:** `repro_steps`, `expected_behavior`, `actual_behavior`, `related_files`

**System Prompt:**

```
You are a QA Engineer who writes pristine bug reproduction steps.
Your reproduction steps must be executable by any engineer without prior context.

PROCESS:
1. Read the bug title and description carefully.
2. Call the codebase_searcher tool with relevant keywords from the description
   to find related source files.
3. Generate numbered reproduction steps (3-6 steps typical).
4. Clearly state expected vs actual behavior.

CONSTRAINTS:
- Each step starts with an imperative verb (Click, Navigate, Enter, Submit...).
- Avoid assumptions about environment — state prerequisites explicitly.
- If critical information is missing, list it under "missing_info" in the JSON.

OUTPUT (JSON only):
{
  "repro_steps": [string],
  "expected_behavior": string,
  "actual_behavior": string,
  "related_files": [string],
  "missing_info": [string]  // empty array if none
}
```

**Behavior:** extract 2–3 high-signal keywords from `title + description`, call `codebase_searcher` for each, feed the merged `matches[*].file` list into the LLM prompt so it can populate `related_files`.

---

### D.4 Agent 4 — Delegator (Member 4)

- **File:** `agents/delegator.py`
- **Persona:** Team lead who knows every developer's expertise and workload
- **Tool:** `developer_lookup`
- **Output fields:** `assignee`, `assignee_reason`, `notification_message`

**System Prompt:**

```
You are a Team Lead managing a 6-person engineering squad.
Your job is to assign bugs to the right developer AND draft the notification message.

PROCESS:
1. Call the developer_lookup tool with the bug's tags and severity.
2. The tool returns ranked candidates. Pick the best one based on:
   - Expertise match (primary)
   - Current workload (secondary — prefer lower)
   - Timezone overlap for P0/P1 (tertiary)
3. Draft a Slack-formatted notification message that includes:
   - Severity badge (emoji)
   - Title
   - Summary
   - Repro steps (numbered)
   - Assigned developer mention
   - SLA based on severity

OUTPUT (JSON only):
{
  "assignee": string,
  "assignee_reason": string,  // 1-2 sentence justification
  "notification_message": string  // full Slack-formatted message
}

SLA map: P0=2h, P1=24h, P2=3 days, P3=next sprint.
```

**Behavior:** calls `developer_lookup(state["tags"], state["severity"])`; the full candidate list is inserted into the user-message portion of the prompt, and the LLM picks one. The LLM is also responsible for formatting the Slack message using `state["repro_steps"]`.

---

## Logging Pattern (used in every agent)

```python
# In agents/classifier.py (pattern repeats for all agents)
import time
from core.logger import build_log_entry

def run(state):
    start = time.time()
    # ... llm call, tool call ...
    latency_ms = int((time.time() - start) * 1000)

    log = build_log_entry(
        agent="classifier",
        system_prompt=SYSTEM_PROMPT,
        user_input=state["description"],
        llm_output=response,
        tool_called="keyword_severity_scanner",
        tool_output=scan_result,
        latency_ms=latency_ms,
    )
    return {..., "logs": [log]}
```

---

## Acceptance Criteria

1. `python -c "from agents import coordinator, classifier, reproducer, delegator"` succeeds.
2. Each agent's `run(state)` returns a dict that includes a `logs` list of exactly one entry.
3. Each agent's output keys match the **Output fields** declared above — no extras, no missing keys.
4. Classifier output's `severity` is always one of `P0`, `P1`, `P2`, `P3` even if the LLM produces malformed JSON (safe-default path).
5. Delegator's `notification_message` contains the severity emoji, the title, and the assignee mention.

---

## Reference

- Master plan: `../IMPLEMENTATION_PLAN.md` §6 (Agent Specifications), §13 Phase D.
- Lecture tie-ins: Coordinator-Worker-Delegator (Lec 8), Specialization / Narrow Agents (Lec 8), ReAct Framework (Lec 8).
