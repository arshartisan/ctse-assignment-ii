# Workflow Diagram Sources

Two renderable sources are provided below. Either can be exported to PNG/SVG
and dropped into the Technical Report.

1. **Mermaid** — paste into <https://mermaid.live> → *Actions → Download PNG*.
2. **Graphviz / DOT** — render with `dot -Tpng workflow.dot -o workflow.png` or
   any online Graphviz renderer.

---

## 1. Mermaid source (`flowchart TD`)

```mermaid
flowchart TD
    Input([Raw bug report<br/>CLI: --bug or --issue])
    Coord["**Coordinator** (Agent 1)<br/>_Senior Engineering Manager_<br/>validate · extract title · tag<br/>tool: fetch_github_issue"]
    Router{{"is_valid_bug?<br/>iteration_count &lt; 5?"}}
    Classifier["**Classifier** (Agent 2)<br/>_Site Reliability Engineer_<br/>assign P0-P3 severity<br/>tool: keyword_severity_scanner"]
    Reproducer["**Reproducer** (Agent 3)<br/>_QA Engineer_<br/>write repro steps · find related files<br/>tool: codebase_searcher"]
    Delegator["**Delegator** (Agent 4)<br/>_Team Lead_<br/>pick assignee · draft Slack message<br/>tool: developer_lookup"]
    Slack[("Optional:<br/>post_to_slack")]
    Logs[("logs/run_*.jsonl<br/>JSONL execution trace")]
    EndOK([END · triaged ticket])
    EndFail([END · rejected / failsafe])

    Input --> Coord
    Coord --> Router
    Router -- "no → reject" --> EndFail
    Router -- "yes · fan-out" --> Classifier
    Router -- "yes · fan-out" --> Reproducer
    Classifier --> Delegator
    Reproducer --> Delegator
    Delegator --> EndOK
    Delegator -. optional .-> Slack

    Coord -.log.-> Logs
    Classifier -.log.-> Logs
    Reproducer -.log.-> Logs
    Delegator -.log.-> Logs

    classDef agent fill:#e6f0ff,stroke:#336,stroke-width:1.5px
    classDef router fill:#fff4d6,stroke:#b58900
    classDef sink fill:#f3f3f3,stroke:#666,stroke-dasharray:4 3
    class Coord,Classifier,Reproducer,Delegator agent
    class Router router
    class Logs,Slack sink
```

### Reading the diagram

- **Dark-blue boxes** are agents. Each is owned by one team member and has a
  distinct persona and one dedicated tool.
- **The diamond** is the conditional router in `core/graph.py` —
  `route_after_coordinator` returns a **list of two node names** to trigger
  LangGraph's parallel fan-out.
- **Classifier and Reproducer run concurrently.** Their `logs` state-field
  updates are merged safely by the `Annotated[list, operator.add]` reducer
  on `TriageState.logs` (Lecture 9 — *Reducers and State Conflict Management*).
- **Delegator is the join point.** LangGraph will not run it until both
  workers have completed.
- **Dotted log edges** show the observability side-channel: every agent
  appends a `LogEntry` with prompt, LLM output, tool call, and latency.
- **Failsafe:** `MAX_ITERATIONS = 5` guards against infinite loops
  (Lecture 8 — *Infinite Loops and Token Exhaustion*).

---

## 2. Graphviz / DOT source

```dot
digraph TriageWorkflow {
    rankdir=TB;
    node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=10];

    input   [label="Raw bug report\n(CLI: --bug / --issue)", shape=oval, fillcolor="#eeeeee"];
    coord   [label="Coordinator (Agent 1)\nSenior Engineering Manager\ntool: fetch_github_issue", fillcolor="#dde9ff"];
    router  [label="is_valid_bug?\niteration_count < 5?", shape=diamond, fillcolor="#fff2c0"];
    classifier [label="Classifier (Agent 2)\nSRE\ntool: keyword_severity_scanner", fillcolor="#dde9ff"];
    reproducer [label="Reproducer (Agent 3)\nQA Engineer\ntool: codebase_searcher", fillcolor="#dde9ff"];
    delegator  [label="Delegator (Agent 4)\nTeam Lead\ntool: developer_lookup", fillcolor="#dde9ff"];
    slack   [label="post_to_slack\n(optional webhook)", shape=cylinder, fillcolor="#f5f5f5"];
    logs    [label="logs/run_*.jsonl\nJSONL trace", shape=cylinder, fillcolor="#f5f5f5"];
    ok      [label="END · triaged ticket", shape=oval, fillcolor="#dff5df"];
    fail    [label="END · rejected / failsafe", shape=oval, fillcolor="#ffdede"];

    input   -> coord;
    coord   -> router;
    router  -> fail        [label="no"];
    router  -> classifier  [label="yes (fan-out)"];
    router  -> reproducer  [label="yes (fan-out)"];
    classifier -> delegator;
    reproducer -> delegator;
    delegator -> ok;
    delegator -> slack     [style=dotted, label="optional"];

    coord      -> logs [style=dotted];
    classifier -> logs [style=dotted];
    reproducer -> logs [style=dotted];
    delegator  -> logs [style=dotted];

    { rank=same; classifier; reproducer; }
}
```

Save to `workflow.dot` and run:

```bash
dot -Tpng workflow.dot -o workflow.png
dot -Tsvg workflow.dot -o workflow.svg
```
