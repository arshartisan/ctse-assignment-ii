# Bug Triage Multi-Agent System

A LangGraph-based multi-agent system that triages incoming bug reports end-to-end — validating issues, classifying severity, generating reproduction steps, finding the right developer, and drafting a Slack notification — all running **locally** against a small open-source LLM via Ollama.

Built for **CTSE Assignment II (SE4010)** at SLIIT. Four agents, four tools, one shared state, zero cloud cost.

```
Raw bug report ─▶ Coordinator ─▶ [Classifier ∥ Reproducer] ─▶ Delegator ─▶ Slack-formatted ticket
```

Full architecture: [`docs/architecture.md`](docs/architecture.md). Onboarding for new teammates: [`docs/PROJECT_GUIDE.md`](docs/PROJECT_GUIDE.md).

---

## Quick start

Prerequisites: **Python 3.10+**, **Ollama**, ~3 GB free disk for the model.

```bash
# 1. Install Ollama
#    macOS/Linux:
curl -fsSL https://ollama.com/install.sh | sh
#    Windows: download from https://ollama.com/download

# 2. Pull the model (~2 GB)
ollama pull qwen2.5:3b

# 3. Clone + install
git clone <repo-url> bug-triage-mas
cd bug-triage-mas
python -m venv .venv
source .venv/bin/activate          # Windows: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 4. Configure environment
cp .env.example .env                # defaults are fine

# 5. Run a triage
python main.py --bug "All checkout attempts return 'card declined' even on valid cards"
```

Expected first-run output (truncated):

```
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

Summary: Since this morning every checkout returns 'card declined' ...

Repro steps:
1. Open the checkout page with a valid test card.
2. Submit the order.
3. Observe the 'card declined' error returned by the gateway.
```

First cold run takes 15–30 s on an M1 (Ollama needs to load the model). Subsequent runs are 8–15 s.

---

## Running the MAS

`main.py` accepts three flag combinations:

```bash
# Raw bug description (most common)
python main.py --bug "Users report login button does nothing on Safari iOS 17"

# GitHub issue — pulls body from the public GitHub API
python main.py --issue 123 --repo octocat/Hello-World

# Also post the final notification to Slack (requires SLACK_WEBHOOK_URL in .env)
python main.py --bug "..." --post-to-slack
```

Every run writes a JSONL execution trace to `logs/run_<timestamp>.jsonl`. Inspect the latest:

```bash
cat logs/$(ls logs/ | tail -1) | jq .
```

You will see 4 JSON objects, one per agent, each with the prompt, raw LLM output, tool call, tool output, and latency in ms.

---

## Running the tests

There are two tiers. The LLM tier auto-skips if Ollama is unreachable.

```bash
# Deterministic tier — fast, no Ollama required
pytest -m "not llm and not integration" -v

# Full suite — requires Ollama running with qwen2.5:3b pulled
pytest -v

# Only the LLM-as-a-Judge tests
pytest -m llm -v

# Only the end-to-end integration tests (runs the full graph)
pytest -m integration -v
```

Test sources: [`tests/`](tests/). Fixtures: [`tests/conftest.py`](tests/conftest.py). LLM judge: [`tests/llm_judge.py`](tests/llm_judge.py). Golden dataset: [`data/golden_dataset.json`](data/golden_dataset.json) (20 labelled bugs, 5 per team member).

---

## Model comparison

| Model | Size | M1 8GB | Intel 16GB+ | Tool-call quality | Verdict |
|---|---|---|---|---|---|
| `qwen2.5:3b` | 2.0 GB | 15–20 tok/s | 25+ tok/s | Excellent | **Chosen** |
| `phi3:mini` | 2.3 GB | Usable | Good | Very good | Fallback |
| `llama3.2:3b` | 2.0 GB | Usable | Good | Good | Alternative |
| `llama3.1:8b` | 4.7 GB | Swaps heavily | Slow but works | Better reasoning | Too heavy for the team's weakest laptop |
| `qwen2.5:1.5b` | 1.0 GB | Fast | Fast | Adequate | Emergency low-RAM fallback |

Swap models by editing `OLLAMA_MODEL` in `.env` and running `ollama pull <model>`.

---

## Repository layout

```
bug-triage-mas/
├── agents/              # 4 agents: coordinator, classifier, reproducer, delegator
├── core/                # state.py, llm.py, graph.py, logger.py
├── tools/               # 5 tools: github_fetcher, severity_scanner,
│                        #          codebase_searcher, developer_lookup, slack_notifier
├── tests/               # per-agent + integration + llm_judge
├── data/
│   ├── developers.json      # 6-person mock developer DB
│   ├── golden_dataset.json  # 20 labelled bug reports
│   └── mock_codebase/       # NestJS-flavoured .ts files for codebase_searcher
├── docs/
│   ├── architecture.md      # the system, in detail
│   ├── agent_prompts.md     # verbatim system prompts
│   ├── PROJECT_GUIDE.md     # teammate onboarding + VIVA prep
│   ├── IMPLEMENTATION_PLAN.md
│   ├── diagrams/workflow.md # Mermaid + Graphviz sources
│   └── phases/              # per-phase implementation guides
├── logs/                # runtime execution traces (gitignored)
├── main.py              # CLI entry point
├── pyproject.toml
├── .env.example
└── README.md
```

---

## Team contributions

Each member owns one agent, one tool, and one test file. Shared `core/` work is paired.

| Member | Agent | Tool | Test file |
|---|---|---|---|
| Member 1 | `agents/coordinator.py` | `tools/github_fetcher.py` | `tests/test_coordinator.py` |
| Member 2 | `agents/classifier.py` | `tools/severity_scanner.py` | `tests/test_classifier.py` |
| Member 3 | `agents/reproducer.py` | `tools/codebase_searcher.py` | `tests/test_reproducer.py` |
| Member 4 | `agents/delegator.py` | `tools/developer_lookup.py` | `tests/test_delegator.py` |

**Shared:** `core/state.py`, `core/graph.py`, `core/llm.py`, `core/logger.py`, golden dataset, architecture diagram, demo video, technical report.

---

## Documentation index

| Doc | What it's for |
|---|---|
| [`docs/PROJECT_GUIDE.md`](docs/PROJECT_GUIDE.md) | **Start here** if you're new to the repo. Setup, run, test, VIVA prep, troubleshooting. |
| [`docs/architecture.md`](docs/architecture.md) | How the system is designed — CWD pattern, state, reducers, lecture mapping. |
| [`docs/agent_prompts.md`](docs/agent_prompts.md) | Verbatim system prompts for all 4 agents. |
| [`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) | The master plan that drove implementation. |
| [`docs/diagrams/workflow.md`](docs/diagrams/workflow.md) | Mermaid + Graphviz sources for the workflow diagram. |
| [`docs/phases/`](docs/phases/) | Per-phase (A–G) build guides. |

---

## Troubleshooting (top 3)

1. **`ConnectionError: localhost:11434`** — Ollama is not running. On macOS/Linux run `ollama serve` in another terminal; on Windows open the Ollama tray app.
2. **`model 'qwen2.5:3b' not found`** — you skipped `ollama pull qwen2.5:3b`. Run it.
3. **Model too slow** — edit `.env` → `OLLAMA_MODEL=qwen2.5:1.5b`, then `ollama pull qwen2.5:1.5b`.

Full troubleshooting list: [`docs/PROJECT_GUIDE.md`](docs/PROJECT_GUIDE.md) §10.

---

## Deliverables

- Source code: this repository.
- Technical report (4–8 pages, PDF): *TBD — add link here once written.*
- Demo video (4–5 min, MP4): *TBD — add link here once recorded.*

---

**License:** academic coursework — SLIIT SE4010, 2026.
