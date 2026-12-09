# Progress: Euler trails (demonstration)

> **Demonstration.** This mission replays a known theorem so a new maintainer can check every step.
> It is not an open problem.
>
> _FIXTURE exposition output: written for the offline demo and CI, not produced by a model during the run._

## The goal

The target [`EULER@v1`](../mission/targets/EULER.json) is a known theorem: every finite connected undirected
simple graph with at least one edge and at most two vertices of odd degree has an Euler trail (a trail that uses
every edge exactly once). The target page defines every term and lists every assumption.

## What changed

**The variant without connectedness is refuted.** Two vertex-disjoint triangles have only even degrees, yet no
single trail traverses all their edges, because the edges of a trail always lie in one connected component
([A-0001](artifacts/A-0001.json) by `bob-fixture`, accepted in [R-0001](reviews/R-0001.json)). So
[`EULER-NC@v1`](../mission/targets/EULER-NC.json) is false, while the original `EULER@v1` stands unchanged:
connectedness is a necessary hypothesis, not a decorative one.

![Two vertex-disjoint triangles: every degree is 2, but no trail covers both triangles](figures/two-triangles.svg)

The proof attempt in T-001 ended as a recorded failed approach ([A-0002](artifacts/A-0002.json) by
`alice-fixture`, awaiting review): Hierholzer's splice step is exactly where connectedness is used.

## What remains uncertain

Nothing about `EULER-NC@v1`. A-0002 is candidate evidence only until a steward reviews it.

## What to try next

A repaired variant would allow isolated vertices but require all *edges* to lie in one component. That is a
new target revision and needs a steward-reviewed proposal; it is not decided here.

<!-- fleet:generated:begin (do not edit by hand; run `python -m fleet render-progress`) -->
<!-- fleet:generated:end -->
