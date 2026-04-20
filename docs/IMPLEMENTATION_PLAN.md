# Bug Triage Multi-Agent System — Implementation Plan

**Course:** SE4010 – CTSE (Current Trends in Software Engineering)
**Institution:** Sri Lanka Institute of Information Technology
**Assignment:** Assignment 2 – Machine Learning (Multi-Agent System)
**Team Size:** 4 members
**Domain:** Software Engineering / DevOps — Automated Bug Triage

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Technical Stack](#2-technical-stack)
3. [System Architecture](#3-system-architecture)
4. [Repository Structure](#4-repository-structure)
5. [State Schema](#5-state-schema)
6. [Agent Specifications](#6-agent-specifications)
7. [Tool Specifications](#7-tool-specifications)
8. [Orchestration (LangGraph)](#8-orchestration-langgraph)
9. [Observability & Logging](#9-observability--logging)
10. [Testing & Evaluation](#10-testing--evaluation)
11. [Data Fixtures](#11-data-fixtures)
12. [Team Allocation](#12-team-allocation)
13. [Build Order for Claude Code](#13-build-order-for-claude-code)
14. [Deliverables Checklist](#14-deliverables-checklist)

---

## 1. Project Overview

### Problem Statement

Software engineering teams receive hundreds of bug reports weekly through GitHub Issues, Jira, and internal channels. Manual triage — reading each report, deciding severity, writing reproduction steps, finding the right developer to assign, and drafting notifications — consumes hours of senior engineer time daily.

This Multi-Agent System automates the entire bug triage workflow: ingesting a raw bug report and producing a fully-triaged ticket with severity classification, reproduction steps, developer assignment, and a formatted team notification — all running locally with zero cloud costs.

### Goals

- Automate bug triage end-to-end with 4 specialized agents
- Run entirely locally using Ollama + open-source frameworks (zero paid APIs)
- Demonstrate Agentic AI principles: specialization, ReAct reasoning, tool use, state management
- Provide full observability via execution tracing
- Validate correctness via property-based tests + LLM-as-a-Judge

### Why Multi-Agent (not single agent)

Per Lecture 8 ("Limitations of Single Agents"), a single agent handling classification, reproduction, assignment, and notification would suffer from **persona confusion** and **prompt dilution**. Four narrow agents each with focused system prompts yield higher-quality, more testable output.

---

## 2. Technical Stack

### Core Requirements (from Assignment)

- **LLM Engine:** Ollama with local SLMs (no paid APIs)
- **Orchestrator:** LangGraph (chosen for explicit state management and graph-based execution tracing)
- **Language:** Python 3.11+

### Chosen Model: `qwen2.5:3b`

**Rationale:**
- Team's weakest hardware: MacBook Air M1 with 8 GB RAM, 7-core GPU
- Model size ~2.0 GB — leaves headroom for macOS + orchestrator state
- Qwen 2.5 is specifically tuned for tool-calling and structured JSON output
- Runs at 15-20 tokens/sec on M1 8GB; faster on Intel i5/i7 16-32GB machines

**Fallback models:**
- `qwen2.5:1.5b` — if M1 machine struggles
- `phi3:mini` — alternative primary
- `llama3.1:8b` — only for machines with ≥16GB RAM

### Judge Model: `qwen2.5:3b` (same model, different prompt)

Running the same model as the judge keeps the footprint small. A stricter system prompt makes it behave as an evaluator.

### Dependencies (`pyproject.toml`)

```toml
[project]
name = "bug-triage-mas"
version = "0.1.0"
requires-python = ">=3.11"
dependencies = [
    "langgraph>=0.2.0",
    "langchain-ollama>=0.2.0",
    "langchain-core>=0.3.0",
    "pydantic>=2.0",
    "requests>=2.31",
    "python-dotenv>=1.0",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.0",
    "pytest-asyncio>=0.23",
    "hypothesis>=6.100",
    "ruff>=0.5",
    "mypy>=1.10",
]
```

---

## 3. System Architecture

### Pattern: Coordinator-Worker-Delegator (CWD)

Per Lecture 8's "Architectures: The CWD Model":

```
                    ┌─────────────────────┐
                    │   COORDINATOR       │
                    │   (Triage Lead)     │
                    │   Agent 1           │
                    └──────────┬──────────┘
                               │
                   ┌───────────┼───────────┐
                   ▼                       ▼
          ┌──────────────┐        ┌──────────────┐
          │  WORKER 1    │        │  WORKER 2    │
          │  Classifier  │        │  Reproducer  │
          │  Agent 2     │        │  Agent 3     │
          └──────┬───────┘        └──────┬───────┘
                 └──────────┬────────────┘
                            ▼
                    ┌─────────────────────┐
                    │   DELEGATOR         │
                    │   (Assignment +     │
                    │    Notifier)        │
                    │   Agent 4           │
                    └─────────────────────┘
```

### Workflow

1. **Coordinator** receives the raw bug report, validates it is a bug (not a feature request or question), extracts title/description/tags, and routes to workers.
2. **Classifier Worker** assigns severity (P0/P1/P2/P3) using a keyword-based evidence tool.
3. **Reproducer Worker** generates reproduction steps and searches the local codebase for related files.
4. **Delegator** picks the best developer based on tags + severity + workload, then drafts a Slack-formatted notification.

### Communication Pattern

**Message Passing Communication (MPC)** via LangGraph state — agents pass structured JSON through the shared state object. The `logs` field uses a **reducer** to append entries from parallel agents without overwriting.

---

## 4. Repository Structure

```
bug-triage-mas/
├── agents/
│   ├── __init__.py
│   ├── coordinator.py          # Agent 1 — Member 1
│   ├── classifier.py           # Agent 2 — Member 2
│   ├── reproducer.py           # Agent 3 — Member 3
│   └── delegator.py            # Agent 4 — Member 4
├── tools/
│   ├── __init__.py
│   ├── github_fetcher.py       # Tool 1 — Member 1
│   ├── severity_scanner.py     # Tool 2 — Member 2
│   ├── codebase_searcher.py    # Tool 3 — Member 3
│   └── developer_lookup.py     # Tool 4 — Member 4
├── core/
│   ├── __init__.py
│   ├── state.py                # TypedDict state schema
│   ├── llm.py                  # Ollama client wrapper
│   ├── graph.py                # LangGraph wiring
│   └── logger.py               # JSONL trace logger
├── tests/
│   ├── __init__.py
│   ├── conftest.py             # Shared fixtures
│   ├── llm_judge.py            # LLM-as-a-Judge helper
│   ├── test_coordinator.py     # Member 1 tests
│   ├── test_classifier.py      # Member 2 tests
│   ├── test_reproducer.py      # Member 3 tests
│   ├── test_delegator.py       # Member 4 tests
│   └── test_integration.py     # End-to-end golden dataset
├── data/
│   ├── developers.json         # Mock developer database
│   ├── mock_codebase/          # Sample source files for search tool
│   │   ├── auth.py
│   │   ├── payment.py
│   │   ├── database.py
│   │   └── api_handler.py
│   └── golden_dataset.json     # 20 labeled bug reports
├── logs/                        # Runtime execution traces (gitignored)
├── docs/
│   ├── architecture.md
│   ├── agent_prompts.md
│   └── diagrams/
│       └── workflow.png
├── main.py                      # CLI entry point
├── pyproject.toml
├── .gitignore
├── .env.example
└── README.md
```

---

## 5. State Schema

**File:** `core/state.py`

```python
"""Shared state schema for the bug triage multi-agent system.

This implements the 'State as a Graph' concept (Lecture 8) using
a LangGraph-compatible TypedDict with a reducer for parallel-safe
log appending (Lecture 9).
"""
from typing import TypedDict, Annotated, Literal
from operator import add


Severity = Literal["P0", "P1", "P2", "P3"]


class LogEntry(TypedDict):
    """Single execution trace entry per 'Tracing Execution Trees' (Lecture 9)."""
    timestamp: str
    agent: str
    input_prompt: str
    llm_raw_output: str
    tool_called: str | None
    tool_output: str | None
    latency_ms: int


class TriageState(TypedDict):
    """Global state passed between agents.

    The 'logs' field uses a reducer (operator.add) so concurrent agent
    updates append rather than overwrite — this is the Reducer pattern
    from Lecture 9.
    """
    # === Input ===
    raw_issue: str
    issue_number: int | None
    repo: str | None

    # === Coordinator output ===
    is_valid_bug: bool
    title: str
    description: str
    tags: list[str]

    # === Classifier output ===
    severity: Severity | None
    severity_evidence: list[str]
    severity_confidence: float

    # === Reproducer output ===
    repro_steps: list[str]
    expected_behavior: str
    actual_behavior: str
    related_files: list[str]

    # === Delegator output ===
    assignee: str
    assignee_reason: str
    notification_message: str

    # === Observability (reducer-appended) ===
    logs: Annotated[list[LogEntry], add]

    # === Failsafe ===
    iteration_count: int
    errors: Annotated[list[str], add]
```

---

## 6. Agent Specifications

Every agent follows the same template. Each agent file exports a single function `run(state: TriageState) -> dict` that returns a partial state update.

### Agent 1 — Coordinator (Triage Lead)

**File:** `agents/coordinator.py`
**Owner:** Member 1
**Persona:** Senior engineering manager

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

**Tool Access:** `fetch_github_issue`
**Output Fields:** `is_valid_bug`, `title`, `description`, `tags`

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

### Agent 2 — Classifier Worker

**File:** `agents/classifier.py`
**Owner:** Member 2
**Persona:** Security-focused Site Reliability Engineer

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

**Tool Access:** `keyword_severity_scanner`
**Output Fields:** `severity`, `severity_evidence`, `severity_confidence`

---

### Agent 3 — Reproducer Worker

**File:** `agents/reproducer.py`
**Owner:** Member 3
**Persona:** QA engineer who writes clear reproduction steps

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

**Tool Access:** `codebase_searcher`
**Output Fields:** `repro_steps`, `expected_behavior`, `actual_behavior`, `related_files`

---

### Agent 4 — Delegator (Assignment + Notifier)

**File:** `agents/delegator.py`
**Owner:** Member 4
**Persona:** Team lead who knows every developer's expertise and workload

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

**Tool Access:** `developer_lookup`
**Output Fields:** `assignee`, `assignee_reason`, `notification_message`

---

## 7. Tool Specifications

All tools follow these rules per Lecture 9 ("Custom Tooling & Security"):
- Strict type hints on every argument and return value
- Descriptive docstrings (Google style) with Args, Returns, Raises, Example
- **Graceful error handling** — return error dicts, do NOT raise exceptions (Lecture 9: "Graceful Tool Failure & Recovery")
- Input validation before any external call

### Tool 1 — GitHub Issue Fetcher

**File:** `tools/github_fetcher.py`
**Owner:** Member 1

```python
"""GitHub public issue fetcher tool."""
import requests
from typing import TypedDict


class IssueResult(TypedDict):
    title: str
    body: str
    labels: list[str]
    state: str
    created_at: str
    error: str | None


def fetch_github_issue(issue_number: int, repo: str) -> IssueResult:
    """Fetch a public GitHub issue without authentication.

    Uses the public GitHub REST API (rate-limited to 60 req/hour unauthenticated,
    which is sufficient for our use case).

    Args:
        issue_number: The issue number to fetch (must be positive).
        repo: Repository in 'owner/name' format (e.g., 'microsoft/vscode').

    Returns:
        IssueResult dict with title, body, labels, state, created_at.
        On failure, returns dict with 'error' key containing a natural-language
        error string (per Lecture 9 'Graceful Tool Failure' pattern).

    Example:
        >>> fetch_github_issue(1, "octocat/Hello-World")
        {'title': '...', 'body': '...', 'labels': [...], ...}
    """
    # Input validation
    if not isinstance(issue_number, int) or issue_number <= 0:
        return {"error": "issue_number must be a positive integer. "
                         "Please provide a valid GitHub issue number.",
                "title": "", "body": "", "labels": [], "state": "", "created_at": ""}

    if "/" not in repo or repo.count("/") != 1:
        return {"error": "repo must be in 'owner/name' format. "
                         "Example: 'microsoft/vscode'",
                "title": "", "body": "", "labels": [], "state": "", "created_at": ""}

    url = f"https://api.github.com/repos/{repo}/issues/{issue_number}"
    try:
        resp = requests.get(url, timeout=10,
                            headers={"Accept": "application/vnd.github.v3+json"})
        if resp.status_code == 404:
            return {"error": f"Issue #{issue_number} not found in {repo}. "
                             "Verify the repo name and issue number.",
                    "title": "", "body": "", "labels": [], "state": "", "created_at": ""}
        if resp.status_code == 403:
            return {"error": "GitHub API rate limit exceeded. "
                             "Try again in an hour or use fallback data.",
                    "title": "", "body": "", "labels": [], "state": "", "created_at": ""}
        resp.raise_for_status()
        data = resp.json()
        return {
            "title": data["title"],
            "body": data.get("body") or "",
            "labels": [lbl["name"] for lbl in data.get("labels", [])],
            "state": data["state"],
            "created_at": data["created_at"],
            "error": None,
        }
    except requests.Timeout:
        return {"error": "GitHub API request timed out after 10s. "
                         "Network may be slow — try again.",
                "title": "", "body": "", "labels": [], "state": "", "created_at": ""}
    except requests.RequestException as e:
        return {"error": f"Network error fetching issue: {str(e)[:200]}",
                "title": "", "body": "", "labels": [], "state": "", "created_at": ""}
```

---

### Tool 2 — Keyword Severity Scanner

**File:** `tools/severity_scanner.py`
**Owner:** Member 2

```python
"""Rule-based severity keyword scanner."""
import re
from typing import TypedDict


class ScanResult(TypedDict):
    suggested_severity: str
    matched_keywords: dict[str, list[str]]
    confidence: float
    error: str | None


# Severity keyword rules — ordered by priority
SEVERITY_RULES: dict[str, list[str]] = {
    "P0": [
        r"\bcrash(es|ed|ing)?\b",
        r"\bdata\s+loss\b",
        r"\bsecurity\s+(breach|vulnerability|leak)\b",
        r"\bpayment\s+(fail|broken|error)",
        r"\bproduction\s+down\b",
        r"\bcannot\s+log\s*in\b",
        r"\bauthentication\s+fail",
        r"\bdatabase\s+corrupt",
    ],
    "P1": [
        r"\bbroken\b",
        r"\bfailure\b",
        r"\bnot\s+working\b",
        r"\berror\s+500\b",
        r"\btimeout\b",
        r"\bno\s+workaround\b",
    ],
    "P2": [
        r"\bslow\b",
        r"\blag(gy|ging)?\b",
        r"\bsometimes\b",
        r"\bintermittent\b",
        r"\bworkaround\b",
    ],
    "P3": [
        r"\btypo\b",
        r"\bcosmetic\b",
        r"\bmisaligned\b",
        r"\bcolor\b",
        r"\bpadding\b",
        r"\bnit\b",
    ],
}


def keyword_severity_scanner(text: str) -> ScanResult:
    """Scan bug description for severity-indicating keywords.

    Uses a priority-ordered rule engine (P0 checked first). The highest-priority
    match wins for the suggested severity. Confidence is computed from match density
    (number of matches / text length in words).

    Args:
        text: The bug description to scan. Must be a non-empty string.

    Returns:
        ScanResult dict with:
            suggested_severity: One of 'P0', 'P1', 'P2', 'P3'
            matched_keywords: Dict mapping severity level to matched regex patterns
            confidence: Float 0.0-1.0
            error: None on success, error string on failure

    Example:
        >>> keyword_severity_scanner("App crashes on login for all users")
        {'suggested_severity': 'P0', 'matched_keywords': {'P0': ['crash...']}, ...}
    """
    if not isinstance(text, str) or not text.strip():
        return {
            "suggested_severity": "P3",
            "matched_keywords": {},
            "confidence": 0.0,
            "error": "Input text is empty or not a string. "
                     "Provide a bug description as plain text.",
        }

    text_lower = text.lower()
    matched: dict[str, list[str]] = {}
    for level, patterns in SEVERITY_RULES.items():
        hits = [p for p in patterns if re.search(p, text_lower)]
        if hits:
            matched[level] = hits

    # Priority: P0 > P1 > P2 > P3; default P3 if no matches
    for level in ("P0", "P1", "P2", "P3"):
        if level in matched:
            suggested = level
            break
    else:
        suggested = "P3"

    total_hits = sum(len(v) for v in matched.values())
    word_count = max(len(text.split()), 1)
    confidence = min(1.0, total_hits / max(word_count / 20, 1))

    return {
        "suggested_severity": suggested,
        "matched_keywords": matched,
        "confidence": round(confidence, 2),
        "error": None,
    }
```

---

### Tool 3 — Codebase Searcher

**File:** `tools/codebase_searcher.py`
**Owner:** Member 3

```python
"""Local codebase keyword search tool."""
import os
from pathlib import Path
from typing import TypedDict


class SearchResult(TypedDict):
    matches: list[dict]
    total_files_scanned: int
    error: str | None


def codebase_searcher(keyword: str, directory: str = "data/mock_codebase") -> SearchResult:
    """Search a local codebase directory for files containing a keyword.

    Walks the directory tree, reads each .py/.js/.ts/.java file, and returns
    the file path plus the first matching line for each match.

    Args:
        keyword: Keyword to search for (case-insensitive, min 3 chars).
        directory: Root directory to search. Defaults to 'data/mock_codebase'.

    Returns:
        SearchResult with:
            matches: List of {file, line_number, line_content} dicts
            total_files_scanned: int
            error: None on success, error string on failure

    Example:
        >>> codebase_searcher("login")
        {'matches': [{'file': 'auth.py', 'line_number': 12, ...}], ...}
    """
    if not isinstance(keyword, str) or len(keyword.strip()) < 3:
        return {"matches": [], "total_files_scanned": 0,
                "error": "keyword must be at least 3 characters. "
                         "Provide a meaningful search term."}

    root = Path(directory)
    if not root.exists() or not root.is_dir():
        return {"matches": [], "total_files_scanned": 0,
                "error": f"Directory '{directory}' does not exist. "
                         f"Ensure the mock codebase is at data/mock_codebase/."}

    allowed_exts = {".py", ".js", ".ts", ".java", ".go", ".rs"}
    matches: list[dict] = []
    scanned = 0
    keyword_lower = keyword.lower()

    for path in root.rglob("*"):
        if not path.is_file() or path.suffix not in allowed_exts:
            continue
        scanned += 1
        try:
            with path.open("r", encoding="utf-8", errors="ignore") as f:
                for lineno, line in enumerate(f, 1):
                    if keyword_lower in line.lower():
                        matches.append({
                            "file": str(path.relative_to(root)),
                            "line_number": lineno,
                            "line_content": line.strip()[:200],
                        })
                        break  # only first match per file
        except OSError as e:
            # Don't crash whole search for one bad file — graceful degradation
            continue

    return {"matches": matches[:10], "total_files_scanned": scanned, "error": None}
```

---

### Tool 4 — Developer Lookup

**File:** `tools/developer_lookup.py`
**Owner:** Member 4

```python
"""Developer database query tool."""
import json
from pathlib import Path
from typing import TypedDict


class DeveloperMatch(TypedDict):
    name: str
    expertise: list[str]
    current_workload: int
    timezone: str
    match_score: float


class LookupResult(TypedDict):
    candidates: list[DeveloperMatch]
    error: str | None


def developer_lookup(
    tags: list[str],
    severity: str,
    db_path: str = "data/developers.json"
) -> LookupResult:
    """Rank developers by expertise match, workload, and timezone.

    Scoring:
        match_score = (tag_overlap * 0.7) - (workload_pct * 0.2) + (tz_bonus * 0.1)
    Where:
        tag_overlap = |dev.expertise ∩ tags| / |tags|
        workload_pct = dev.current_workload / 10  (cap at 1.0)
        tz_bonus = 1.0 if severity in ['P0','P1'] and dev in business hours else 0

    Args:
        tags: Bug tags (e.g., ['auth', 'security']).
        severity: 'P0' | 'P1' | 'P2' | 'P3'.
        db_path: Path to JSON developer database.

    Returns:
        LookupResult with ranked candidates (best first).
        On failure, candidates=[] and error is set.

    Example:
        >>> developer_lookup(['auth'], 'P0')
        {'candidates': [{'name': 'Ada', 'match_score': 0.85, ...}], ...}
    """
    if not isinstance(tags, list) or not tags:
        return {"candidates": [],
                "error": "tags must be a non-empty list of strings."}

    if severity not in {"P0", "P1", "P2", "P3"}:
        return {"candidates": [],
                "error": f"severity must be P0/P1/P2/P3, got '{severity}'."}

    path = Path(db_path)
    if not path.exists():
        return {"candidates": [],
                "error": f"Developer database not found at {db_path}."}

    try:
        devs = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        return {"candidates": [],
                "error": f"Developer DB is not valid JSON: {e}"}

    tags_set = {t.lower() for t in tags}
    ranked: list[DeveloperMatch] = []
    for dev in devs:
        expertise = {e.lower() for e in dev.get("expertise", [])}
        overlap = len(expertise & tags_set) / max(len(tags_set), 1)
        workload_pct = min(dev.get("current_workload", 0) / 10, 1.0)
        tz_bonus = 0.0
        if severity in {"P0", "P1"} and dev.get("in_business_hours", False):
            tz_bonus = 1.0
        score = (overlap * 0.7) - (workload_pct * 0.2) + (tz_bonus * 0.1)

        ranked.append({
            "name": dev["name"],
            "expertise": dev.get("expertise", []),
            "current_workload": dev.get("current_workload", 0),
            "timezone": dev.get("timezone", "UTC"),
            "match_score": round(score, 3),
        })

    ranked.sort(key=lambda d: d["match_score"], reverse=True)
    return {"candidates": ranked[:3], "error": None}
```

---

## 8. Orchestration (LangGraph)

**File:** `core/graph.py`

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

**Note on parallel execution:** LangGraph supports parallel node execution when multiple edges fan out from the same source. The `logs` field's reducer (`Annotated[list, add]`) ensures both workers' logs are merged safely — this is the **Reducers and State Conflict Management** pattern from Lecture 9.

---

## 9. Observability & Logging

**File:** `core/logger.py`

```python
"""JSONL execution tracer per Lecture 9 'Tracing Execution Trees'."""
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any


LOG_DIR = Path("logs")
LOG_DIR.mkdir(exist_ok=True)


def new_run_id() -> str:
    """Generate a unique run identifier based on timestamp."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def build_log_entry(
    agent: str,
    system_prompt: str,
    user_input: str,
    llm_output: str,
    tool_called: str | None = None,
    tool_output: Any = None,
    latency_ms: int = 0,
) -> dict:
    """Construct a single structured log entry.

    Captures the four things Lecture 9 requires:
        1. Exact system prompt and user input
        2. Raw LLM output
        3. Tool call output
        4. Latency in ms
    """
    return {
        "timestamp": datetime.now().isoformat(),
        "agent": agent,
        "input_prompt": system_prompt[:500],
        "user_input": user_input[:1000],
        "llm_raw_output": str(llm_output)[:2000],
        "tool_called": tool_called,
        "tool_output": str(tool_output)[:1000] if tool_output else None,
        "latency_ms": latency_ms,
    }


def persist_run(run_id: str, logs: list[dict]) -> Path:
    """Write all log entries for a run to a JSONL file."""
    path = LOG_DIR / f"run_{run_id}.jsonl"
    with path.open("w", encoding="utf-8") as f:
        for entry in logs:
            f.write(json.dumps(entry) + "\n")
    return path
```

**Usage in each agent:**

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

## 10. Testing & Evaluation

### 10.1 LLM-as-a-Judge Helper

**File:** `tests/llm_judge.py`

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

### 10.2 Per-Agent Tests (one file per member)

Each member writes tests with three tiers:

**Tier 1 — Property-based** (invariants that must always hold):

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

**Tier 2 — LLM-as-a-Judge** (semantic correctness):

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

**Tier 3 — Golden dataset**:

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

### 10.3 Integration Test

**File:** `tests/test_integration.py`

Runs the full graph end-to-end on 5 representative bugs and asserts all state fields are populated and all logs are present.

---

## 11. Data Fixtures

### 11.1 `data/developers.json`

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

### 11.2 `data/mock_codebase/`

Create small realistic Python files (20-50 lines each) with function names that match bug keywords:
- `auth.py` — login, logout, session management
- `payment.py` — process_payment, refund, charge_card
- `database.py` — connect_db, query, transaction
- `api_handler.py` — route handlers, middleware

### 11.3 `data/golden_dataset.json`

20 labeled bug reports (5 per member). Each entry:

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

---

## 12. Team Allocation

| Member | Agent | Tool | Test File |
|---|---|---|---|
| **Member 1** | Coordinator | `github_fetcher` | `test_coordinator.py` |
| **Member 2** | Classifier | `severity_scanner` | `test_classifier.py` |
| **Member 3** | Reproducer | `codebase_searcher` | `test_reproducer.py` |
| **Member 4** | Delegator | `developer_lookup` | `test_delegator.py` |

**Shared responsibilities (pair up):**
- Member 1 + 2: `core/state.py`, `core/graph.py`
- Member 3 + 4: `core/llm.py`, `core/logger.py`
- All: architecture diagram, golden dataset (5 cases each), demo video script

---

## 13. Build Order for Claude Code

Claude Code should implement files in this exact sequence to minimize blocking:

### Phase A — Foundation (Priority 1)

1. `pyproject.toml` with all dependencies
2. `.gitignore`, `.env.example`, `README.md` stub
3. `core/state.py` — TypedDict schema
4. `core/llm.py` — Ollama client factory
5. `core/logger.py` — JSONL logger

### Phase B — Data Fixtures (Priority 2)

6. `data/developers.json`
7. `data/mock_codebase/` (create 4-6 small .py files)
8. `data/golden_dataset.json` (20 bug reports)

### Phase C — Tools (Priority 3, parallelizable)

9. `tools/github_fetcher.py`
10. `tools/severity_scanner.py`
11. `tools/codebase_searcher.py`
12. `tools/developer_lookup.py`

### Phase D — Agents (Priority 4, depends on tools)

13. `agents/coordinator.py`
14. `agents/classifier.py`
15. `agents/reproducer.py`
16. `agents/delegator.py`

### Phase E — Orchestration (Priority 5)

17. `core/graph.py` — LangGraph wiring
18. `main.py` — CLI entry point (`python main.py --issue "bug text"`)

### Phase F — Testing (Priority 6)

19. `tests/conftest.py` — shared fixtures
20. `tests/llm_judge.py`
21. `tests/test_coordinator.py`
22. `tests/test_classifier.py`
23. `tests/test_reproducer.py`
24. `tests/test_delegator.py`
25. `tests/test_integration.py`

### Phase G — Documentation (Priority 7)

26. `docs/architecture.md` — detailed architecture with ASCII diagrams
27. `docs/agent_prompts.md` — full system prompts
28. Update `README.md` with setup, run instructions, and model comparison table

---

## 14. Deliverables Checklist

### Source Code Repository
- [ ] 4 agents implemented with unique personas
- [ ] 4 custom Python tools with type hints + docstrings + graceful error handling
- [ ] LangGraph orchestration with conditional routing and parallel execution
- [ ] TypedDict state schema with reducer on `logs` field
- [ ] JSONL execution trace logger
- [ ] Unified pytest harness with per-agent test files
- [ ] LLM-as-a-Judge evaluator
- [ ] 20-entry golden dataset
- [ ] Mock codebase + developer database
- [ ] `main.py` CLI entry point
- [ ] `README.md` with clear setup + run instructions

### Demo Video (4-5 min, max)
- [ ] Problem statement (30s)
- [ ] Architecture diagram walkthrough (30s)
- [ ] Live run on a sample bug report (2 min)
- [ ] Show JSONL logs + one test run (1 min)
- [ ] Individual contribution montage (30s)

### Technical Report (4-8 pages)
- [ ] Section 1: Problem domain
- [ ] Section 2: System architecture (with workflow diagram)
- [ ] Section 3: Agent design — prompts, constraints, reasoning logic
- [ ] Section 4: Custom tools — APIs, file interactions, examples
- [ ] Section 5: State management — context passing, global state structure
- [ ] Section 6: Evaluation methodology — test results, reliability analysis
- [ ] Section 7: Individual contributions (per member)
- [ ] GitHub repo link

---

## Appendix A — Lecture-to-Implementation Mapping

Use this table in your technical report to explicitly tie design choices to lecture concepts:

| Lecture Concept | Lecture | Our Implementation |
|---|---|---|
| Coordinator-Worker-Delegator | Lec 8 | 4 agents: 1 coordinator, 2 workers, 1 delegator |
| Specialization / Narrow Agents | Lec 8 | Each agent has a focused system prompt + limited tools |
| Generalist Trap | Lec 8 | We explicitly chose MAS over monolithic agent |
| ReAct Framework | Lec 8 | Each agent: Thought → Tool → Observation cycle |
| State as a Graph | Lec 8 | LangGraph `StateGraph` with typed state |
| Message Passing Communication | Lec 8 | JSON state objects passed between nodes |
| Reducers (parallel-safe updates) | Lec 9 | `Annotated[list, add]` on logs field |
| Graceful Tool Failure | Lec 9 | All tools return error strings, never raise |
| Tracing Execution Trees | Lec 9 | JSONL logger capturing prompt/output/latency |
| LLM-as-a-Judge | Lec 9 | Dedicated judge LLM for test scoring |
| Unit Testing Dilemma | Lec 9 | Property-based + semantic tests, not string equality |
| Golden Datasets | Lec 9 | 20-entry labeled dataset in `data/golden_dataset.json` |
| Infinite Loop Failsafe | Lec 8 | `MAX_ITERATIONS = 5` guard in graph routing |

---

## Appendix B — Model Selection Rationale (for Report)

**Hardware constraint:** Team's weakest machine is a MacBook Air M1 with 8 GB unified memory and a 7-core GPU. Other machines: 2× Intel i5/i7 laptops with 16-32 GB RAM (Intel Iris Xe and NVIDIA MX330 — neither accelerated well by Ollama on Windows).

**Selection:** `qwen2.5:3b` (~2.0 GB model size).

**Comparison table:**

| Model | Size | M1 8GB | Intel 16GB+ | Tool Use | Verdict |
|---|---|---|---|---|---|
| qwen2.5:3b | 2.0 GB | ✅ 15-20 tok/s | ✅ 25+ tok/s | Excellent | **Chosen** |
| phi3:mini | 2.3 GB | ✅ Usable | ✅ Good | Very good | Fallback |
| llama3.2:3b | 2.0 GB | ✅ Usable | ✅ Good | Good | Alternative |
| llama3.1:8b | 4.7 GB | ⚠️ Swaps | ✅ Slow | Better reasoning | Too heavy for team |
| qwen2.5:1.5b | 1.0 GB | ✅ Fast | ✅ Fast | Adequate | Emergency fallback |

---

## Appendix C — Run Instructions (for README)

```bash
# 1. Install Ollama (all team members)
curl -fsSL https://ollama.com/install.sh | sh   # Linux/macOS
# Windows: download from https://ollama.com/download

# 2. Pull the model
ollama pull qwen2.5:3b

# 3. Clone repo and install
git clone https://github.com/<team>/bug-triage-mas.git
cd bug-triage-mas
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 4. Run a triage
python main.py --bug "App crashes on login for all iOS users"

# 5. Run tests
pytest tests/ -v

# 6. Check execution logs
cat logs/run_<latest>.jsonl | jq .
```

---

**End of Implementation Plan**
