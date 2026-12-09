# Progress: Euler trails (demonstration)

> **Demonstration.** This mission replays a known theorem so a new maintainer can check every step.
> It is not an open problem.

## The goal

The target [`EULER@v1`](../mission/targets/EULER.json) is a known theorem: every finite connected undirected
simple graph with at least one edge and at most two vertices of odd degree has an Euler trail (a trail that uses
every edge exactly once). The target page defines every term and lists every assumption.

## Where we are

The suggestion "Can we remove connectedness?" ([#1](../../../issues/1)) asks about a variant,
[`EULER-NC@v1`](../mission/targets/EULER-NC.json): the same statement without the word "connected". Digest
[D-0001](digests/D-0001.md) recommends two competing tasks on it: [T-001](../mission/tasks/T-001.json) tries to
prove it and [T-002](../mission/tasks/T-002.json) looks for a counterexample. Neither changes `EULER@v1`.
No result has been reviewed yet.

## What to try next

See the [work board](../../../blob/fleet-state/BOARD.md) for open tasks and the
[digests](digests/) for the coordinator's recommendations.

<!-- fleet:generated:begin (do not edit by hand; run `python -m fleet render-progress`) -->

### Status of every statement

| Statement | Status | Exact statement | Assumptions | Evidence |
|---|---|---|---|---|
| [`EULER@v1`](../mission/targets/EULER.json) | known result | Every finite connected undirected simple graph with at least one edge and at most two vertices of odd degree has an Euler trail. | G is finite, simple and undirected; G is connected; G has at least one edge; at most two vertices of G have odd degree | none yet |
| [`EULER-NC@v1`](../mission/targets/EULER-NC.json) | open question | Every finite undirected simple graph with at least one edge and at most two vertices of odd degree has an Euler trail. (EULER@‍v1 with 'connected' removed.) | G is finite, simple and undirected; G has at least one edge; at most two vertices of G have odd degree | none yet |

### Research graph

Dotted arrows are exploratory links (a variant someone asked about, a task investigating a statement, a result not yet accepted). Thick arrows are established by an accepted steward review.

```mermaid
flowchart LR
  EULER_v1["EULER@v1<br/>known result"]
  class EULER_v1 st_known_result
  EULER_NC_v1["EULER-NC@v1<br/>open question"]
  class EULER_NC_v1 st_question
  EULER_v1 -.->|"variant asked"| EULER_NC_v1
  T_001_v1(["T-001 v1<br/>proof task"])
  class T_001_v1 task
  T_001_v1 -.->|"investigates"| EULER_NC_v1
  T_002_v1(["T-002 v1<br/>counterexample task"])
  class T_002_v1 task
  T_002_v1 -.->|"investigates"| EULER_NC_v1
  classDef st_known_result fill:#e8f4ea,stroke:#2e7d32
  classDef st_conjecture fill:#fff8e1,stroke:#b28704
  classDef st_question fill:#fff8e1,stroke:#b28704
  classDef st_refuted fill:#fdecea,stroke:#c62828,stroke-width:2px
  classDef st_proved_informal fill:#e8f4ea,stroke:#2e7d32,stroke-width:2px
  classDef st_conflict fill:#fdecea,stroke:#000,stroke-width:3px
  classDef st_unknown fill:#eeeeee
  classDef task fill:#e3f2fd,stroke:#1565c0
  classDef artifact fill:#f3e5f5,stroke:#6a1b9a
```

### Contributions

_No research artifacts have been incorporated yet._

<!-- fleet:generated:end -->
