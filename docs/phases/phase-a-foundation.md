# Phase A — Foundation

## Phase Summary

Lay the project skeleton: dependency manifest, shared state schema, Ollama LLM client wrapper, and a JSONL execution logger. Every downstream phase imports from these files, so nothing else can start until Phase A is green.

## Goal

Produce an importable `core/` package plus a working `pyproject.toml` environment, so `python -c "from core.state import TriageState; from core.llm import get_llm; from core.logger import build_log_entry"` succeeds.

## Prerequisites

None — this is the starting phase.

## What to Build (Checklist)

- [ ] `pyproject.toml` with pinned dependencies
- [ ] `.gitignore` (at minimum ignore `logs/`, `.venv/`, `__pycache__/`, `.env`)
- [ ] `.env.example`
- [ ] `README.md` stub (one paragraph — Phase G finalizes it)
- [ ] `core/__init__.py` (empty)
- [ ] `core/state.py` — `TriageState` TypedDict + `LogEntry` + `Severity` literal
- [ ] `core/llm.py` — Ollama client factory `get_llm()`
- [ ] `core/logger.py` — JSONL logger with `build_log_entry` + `persist_run`

## Team Allocation

| Member | Owns |
|---|---|
| Member 1 + Member 2 (pair) | `core/state.py` (also reused in Phase E for `core/graph.py`) |
| Member 3 + Member 4 (pair) | `core/llm.py`, `core/logger.py` |
| Whoever is fastest | `pyproject.toml`, `.gitignore`, `.env.example`, `README.md` stub |

---

## Detailed Specs

### A.1 `pyproject.toml`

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

### A.2 Model Selection

- **Primary model:** `qwen2.5:3b` (~2.0 GB). Chosen because the weakest team machine is a MacBook Air M1 8 GB.
- **Fallbacks:** `qwen2.5:1.5b` (emergency), `phi3:mini` (alternative primary), `llama3.1:8b` (only ≥16 GB RAM).
- **Judge model:** same `qwen2.5:3b`, different system prompt (see Phase F).

### A.3 `core/state.py`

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

### A.4 `core/llm.py` (Ollama client factory)

Minimal wrapper around `langchain-ollama`. Every agent imports `get_llm()` and calls `.invoke(messages)`.

```python
"""Ollama client factory."""
import os
from langchain_ollama import ChatOllama


DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
DEFAULT_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")


def get_llm(model: str | None = None, temperature: float = 0.1) -> ChatOllama:
    """Return a configured Ollama chat client.

    Args:
        model: Override model name. Defaults to env OLLAMA_MODEL or qwen2.5:3b.
        temperature: Sampling temperature; 0.1 keeps JSON outputs stable.

    Returns:
        A ChatOllama instance ready for `.invoke([{'role': ..., 'content': ...}])`.
    """
    return ChatOllama(
        model=model or DEFAULT_MODEL,
        base_url=DEFAULT_BASE_URL,
        temperature=temperature,
    )
```

### A.5 `core/logger.py`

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

### A.6 `.env.example`

```
OLLAMA_MODEL=qwen2.5:3b
OLLAMA_BASE_URL=http://localhost:11434
```

### A.7 `.gitignore` (minimum)

```
__pycache__/
*.pyc
.venv/
.env
logs/
.pytest_cache/
.mypy_cache/
.ruff_cache/
*.egg-info/
```

---

## Acceptance Criteria

1. `pip install -e ".[dev]"` succeeds in a fresh venv.
2. `python -c "from core.state import TriageState, LogEntry, Severity"` exits 0.
3. `python -c "from core.llm import get_llm; print(get_llm())"` prints a `ChatOllama` repr (Ollama server does not need to be running for the import itself).
4. `python -c "from core.logger import build_log_entry, persist_run, new_run_id"` exits 0.
5. `logs/` directory is created on first import of `core.logger`.

---

## Reference

- Master plan: `../IMPLEMENTATION_PLAN.md` §2 (Technical Stack), §5 (State Schema), §9 (Observability), §13 Phase A.
- Lecture tie-ins: State as a Graph (Lec 8), Reducers (Lec 9), Tracing Execution Trees (Lec 9).
