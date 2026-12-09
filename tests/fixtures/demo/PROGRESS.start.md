# Progress: Euler trails (demonstration)

> **Demonstration.** This mission replays a known theorem so a new maintainer can check every step.
> It is not an open problem.

## The goal

The target [`EULER@v1`](../mission/targets/EULER.json) is a known theorem: every finite connected undirected
simple graph with at least one edge and at most two vertices of odd degree has an Euler trail (a trail that uses
every edge exactly once). The target page defines every term and lists every assumption.

## Where we are

Someone asked whether the connectedness assumption can be dropped. Two competing tasks investigate that
variant, [`EULER-NC@v1`](../mission/targets/EULER-NC.json): one tries to prove it, the other looks for a
counterexample. Neither changes `EULER@v1`.

## What to try next

See the [work board](../../../blob/fleet-state/BOARD.md) for open tasks and the
[digests](digests/) for the coordinator's recommendations.

<!-- fleet:generated:begin (do not edit by hand; run `python -m fleet render-progress`) -->
<!-- fleet:generated:end -->
