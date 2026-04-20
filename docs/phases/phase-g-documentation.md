# Phase G — Documentation & Demo

## Phase Summary

Capture the final deliverables required by the assignment rubric: an architecture write-up, a consolidated prompt doc, a polished top-level `README.md`, the lecture-concept mapping table, the model-selection rationale, and the demo video script.

## Goal

A reviewer opening the repo root should find a `README.md` that tells them exactly how to install, run, and test the system, plus a `docs/` folder that documents architecture and prompts clearly enough for the technical report.

## Prerequisites

- Phases A–F complete. Docs should reflect the **shipped** system, not the planned one.

## What to Build (Checklist)

- [ ] `docs/architecture.md` — detailed architecture with ASCII diagrams and CWD walkthrough
- [ ] `docs/agent_prompts.md` — full system prompts for all 4 agents, consolidated
- [ ] `docs/diagrams/workflow.png` — one workflow diagram image (draw in draw.io or similar)
- [ ] `README.md` — finalized (setup, run, test, model table, contributions)
- [ ] Demo video (4–5 min, MP4) per section F.4 below
- [ ] Technical report (4–8 pages, PDF)

## Team Allocation

All four members collaborate. Suggested split:

| Member | Owns |
|---|---|
| Member 1 | `docs/architecture.md` + workflow diagram |
| Member 2 | `docs/agent_prompts.md` |
| Member 3 | `README.md` final pass + run-instructions block |
| Member 4 | Technical report template + demo video script |

---

## Detailed Specs

### G.1 `docs/architecture.md`

Sections to include:

1. **Problem statement** (copied from master plan §1).
2. **Why Multi-Agent** — one paragraph referencing Lecture 8's "Limitations of Single Agents".
3. **Architecture diagram** — the CWD ASCII diagram from master plan §3, plus the embedded PNG.
4. **Workflow** — numbered walkthrough of the 4-step flow from master plan §3.
5. **Communication pattern** — Message Passing via LangGraph state + reducers.
6. **State schema** — link to `phase-a-foundation.md` §A.3.
7. **Observability** — how JSONL logs are produced and where.
8. **Lecture-to-Implementation mapping** — reproduce the table from Appendix A of the master plan (see G.5 below).

### G.2 `docs/agent_prompts.md`

A single file containing the verbatim system prompts for all four agents. Structure:

- Section per agent (Coordinator / Classifier / Reproducer / Delegator).
- Each section: persona, tool access, output fields, **the exact system prompt text** (fenced code block).
- A closing section listing the constraints every agent shares (JSON-only output, graceful tool failure handling, etc.).

Source: master plan §6 and phase-d-agents.md.

### G.3 `README.md` (final)

Must contain, in order:

1. Project name + 1-paragraph description.
2. Architecture diagram (link or embed).
3. **Setup**: `pip install`, `ollama pull qwen2.5:3b`.
4. **Run**: `python main.py --bug "..."` example + expected output.
5. **Tests**: `pytest tests/ -v`.
6. **Model comparison table** (reproduce from Appendix B below).
7. **Team contributions** — one sentence per member.
8. Link to the technical report PDF and demo video.

### G.4 Demo video script (4–5 min)

| Time | Segment |
|---|---|
| 0:00–0:30 | Problem statement (who triages bugs, why it's painful) |
| 0:30–1:00 | Architecture diagram walkthrough (show the CWD diagram on screen) |
| 1:00–3:00 | Live run on a sample bug report — show the terminal, then the generated `logs/run_*.jsonl` |
| 3:00–4:00 | Show one pytest run (`pytest tests/ -v -k classifier`) plus one LLM-as-a-Judge pass |
| 4:00–4:30 | Individual contribution montage — 5 seconds per member |

### G.5 Appendix A — Lecture-to-Implementation Mapping (for technical report)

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

### G.6 Appendix B — Model Selection Rationale (for technical report)

**Hardware constraint:** Team's weakest machine is a MacBook Air M1 with 8 GB unified memory and a 7-core GPU. Other machines: 2× Intel i5/i7 laptops with 16–32 GB RAM (Intel Iris Xe and NVIDIA MX330 — neither accelerated well by Ollama on Windows).

**Selection:** `qwen2.5:3b` (~2.0 GB model size).

**Comparison table:**

| Model | Size | M1 8GB | Intel 16GB+ | Tool Use | Verdict |
|---|---|---|---|---|---|
| qwen2.5:3b | 2.0 GB | ✅ 15-20 tok/s | ✅ 25+ tok/s | Excellent | **Chosen** |
| phi3:mini | 2.3 GB | ✅ Usable | ✅ Good | Very good | Fallback |
| llama3.2:3b | 2.0 GB | ✅ Usable | ✅ Good | Good | Alternative |
| llama3.1:8b | 4.7 GB | ⚠️ Swaps | ✅ Slow | Better reasoning | Too heavy for team |
| qwen2.5:1.5b | 1.0 GB | ✅ Fast | ✅ Fast | Adequate | Emergency fallback |

### G.7 Appendix C — Run Instructions (for README)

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

### G.8 Technical Report (4–8 pages, PDF)

Required sections (from master plan §14):

1. Problem domain
2. System architecture (with workflow diagram)
3. Agent design — prompts, constraints, reasoning logic
4. Custom tools — APIs, file interactions, examples
5. State management — context passing, global state structure
6. Evaluation methodology — test results, reliability analysis
7. Individual contributions (per member)
8. GitHub repo link

---

## Deliverables Checklist (copied from master plan §14)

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

### Demo Video (4–5 min)

- [ ] Problem statement (30s)
- [ ] Architecture diagram walkthrough (30s)
- [ ] Live run on a sample bug report (2 min)
- [ ] Show JSONL logs + one test run (1 min)
- [ ] Individual contribution montage (30s)

### Technical Report (4–8 pages)

- [ ] Section 1: Problem domain
- [ ] Section 2: System architecture
- [ ] Section 3: Agent design
- [ ] Section 4: Custom tools
- [ ] Section 5: State management
- [ ] Section 6: Evaluation methodology
- [ ] Section 7: Individual contributions
- [ ] GitHub repo link

---

## Acceptance Criteria

1. `README.md` lets a fresh reviewer install and run the system in under 5 minutes.
2. `docs/architecture.md` contains the CWD diagram and at least one mention of every lecture concept in Appendix A.
3. `docs/agent_prompts.md` reproduces every agent's system prompt **verbatim** from the shipped `agents/*.py` files (not just from the master plan — they must match reality).
4. Demo video is ≤ 5 minutes and shows a real run producing a real JSONL log.
5. Technical report is 4–8 pages, contains all 7 required sections, and cites the repo URL.

---

## Reference

- Master plan: `../IMPLEMENTATION_PLAN.md` §13 Phase G, §14, Appendix A, Appendix B, Appendix C.
- Lecture tie-ins: all mapped explicitly in Appendix A above.
