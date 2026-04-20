# Phase C — Tools

## Phase Summary

Implement the four custom Python tools the agents call during reasoning: GitHub issue fetcher, severity keyword scanner, local codebase searcher, and developer lookup. All tools follow Lecture 9's "Graceful Tool Failure" pattern — they return error dicts instead of raising.

## Goal

Four importable functions in `tools/` that pass a smoke test for both happy-path and error-path inputs.

## Prerequisites

- Phase A complete (repo layout + `pyproject.toml`).
- Phase B helpful (not strictly required — `codebase_searcher` and `developer_lookup` read fixtures at runtime, but you can develop them against temporary test inputs).

## What to Build (Checklist)

- [ ] `tools/__init__.py` (empty)
- [ ] `tools/github_fetcher.py` — `fetch_github_issue(issue_number, repo)`
- [ ] `tools/severity_scanner.py` — `keyword_severity_scanner(text)`
- [ ] `tools/codebase_searcher.py` — `codebase_searcher(keyword, directory)`
- [ ] `tools/developer_lookup.py` — `developer_lookup(tags, severity, db_path)`

## Team Allocation

| Member | Tool | File |
|---|---|---|
| Member 1 | GitHub Issue Fetcher | `tools/github_fetcher.py` |
| Member 2 | Severity Keyword Scanner | `tools/severity_scanner.py` |
| Member 3 | Codebase Searcher | `tools/codebase_searcher.py` |
| Member 4 | Developer Lookup | `tools/developer_lookup.py` |

## Shared Rules (all 4 tools)

- Strict type hints on every argument and return value.
- Google-style docstring with **Args**, **Returns**, **Raises**, **Example**.
- **Graceful error handling** — return an error dict (never raise) when inputs are bad or external calls fail.
- Validate inputs before any network/disk call.

---

## Detailed Specs

### C.1 `tools/github_fetcher.py` (Member 1)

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

### C.2 `tools/severity_scanner.py` (Member 2)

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

### C.3 `tools/codebase_searcher.py` (Member 3)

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

### C.4 `tools/developer_lookup.py` (Member 4)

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

## Acceptance Criteria

1. `python -c "from tools.github_fetcher import fetch_github_issue; print(fetch_github_issue(-1, 'x/y'))"` returns an error dict (no exception).
2. `python -c "from tools.severity_scanner import keyword_severity_scanner; print(keyword_severity_scanner('App crashes on login'))"` returns `suggested_severity == 'P0'`.
3. `python -c "from tools.codebase_searcher import codebase_searcher; print(codebase_searcher('login'))"` returns ≥ 1 match after Phase B is done.
4. `python -c "from tools.developer_lookup import developer_lookup; print(developer_lookup(['auth'], 'P0'))"` returns 3 ranked candidates with Ada or Erandi at top.
5. Every tool's error branch returns a dict whose `error` is a human-readable string ≥ 20 chars.

---

## Reference

- Master plan: `../IMPLEMENTATION_PLAN.md` §7 (Tool Specifications), §13 Phase C.
- Used by: Phase D agents — each agent imports exactly one tool.
- Lecture tie-ins: Custom Tooling & Security (Lec 9), Graceful Tool Failure & Recovery (Lec 9).
