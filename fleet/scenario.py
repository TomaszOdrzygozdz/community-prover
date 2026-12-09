"""The demonstration scenario: Euler trails without connectedness.

One source for the starting situation, used both by the offline demo (with
fixture issue numbers) and by ``fleet seed-demo`` (with the real issue numbers
of a sandbox repository). The expected *outcome* is not here: it lives in
``tests/fixtures/demo`` and the walkthrough, so a freshly seeded pilot still has
work to take.
"""

from __future__ import annotations

from typing import Any

PRIMARY = "EULER"
VARIANT = "EULER-NC"
PROOF_TASK = "T-001"
COUNTER_TASK = "T-002"

DEFINITIONS = [
    {"term": "graph", "meaning": "A finite simple undirected graph G = (V, E): no loops, no multiple edges."},
    {"term": "degree", "meaning": "deg(v) is the number of edges of G incident with the vertex v."},
    {"term": "connected", "meaning": "Any two vertices of G are joined by a path in G."},
    {
        "term": "trail",
        "meaning": "A sequence v0, e1, v1, ..., ek, vk where each ei is an edge joining v(i-1) and vi, "
        "and the edges e1, ..., ek are pairwise distinct (vertices may repeat).",
    },
    {
        "term": "Euler trail",
        "meaning": "A trail that uses every edge of G exactly once. It may be closed (vk = v0) or open.",
    },
]

SOURCES = [
    "L. Euler, Solutio problematis ad geometriam situs pertinentis, Commentarii Academiae Scientiarum "
    "Petropolitanae 8 (1741), 128-140 (presented 1735).",
    "C. Hierholzer, Ueber die Moeglichkeit, einen Linienzug ohne Wiederholung und ohne Unterbrechung zu "
    "umfahren, Mathematische Annalen 6 (1873), 30-32. doi:10.1007/BF01442866",
    "R. Diestel, Graph Theory, Graduate Texts in Mathematics 173, Springer, Section 1.8 (Euler tours).",
]


def primary_target() -> dict[str, Any]:
    return {
        "id": PRIMARY,
        "title": "Euler trails in connected graphs",
        "role": "primary",
        "parent": None,
        "proposal": None,
        "current": "v1",
        "revisions": [
            {
                "revision": "v1",
                "previous": None,
                "standing": "known-result",
                "statement": "Every finite connected undirected simple graph with at least one edge and at "
                "most two vertices of odd degree has an Euler trail.",
                "definitions": DEFINITIONS,
                "assumptions": [
                    "G is finite, simple and undirected",
                    "G is connected",
                    "G has at least one edge",
                    "at most two vertices of G have odd degree",
                ],
                "sources": SOURCES,
            }
        ],
    }


def variant_target(proposal_url: str) -> dict[str, Any]:
    return {
        "id": VARIANT,
        "title": "Euler trails without the connectedness assumption",
        "role": "variant",
        "parent": f"{PRIMARY}@v1",
        "proposal": proposal_url,
        "current": "v1",
        "revisions": [
            {
                "revision": "v1",
                "previous": None,
                "standing": "question",
                "statement": "Every finite undirected simple graph with at least one edge and at most two "
                "vertices of odd degree has an Euler trail. (EULER@v1 with 'connected' removed.)",
                "definitions": DEFINITIONS,
                "assumptions": [
                    "G is finite, simple and undirected",
                    "G has at least one edge",
                    "at most two vertices of G have odd degree",
                ],
                "sources": [f"Proposed in {proposal_url}"],
            }
        ],
    }


def tasks(proposal_url: str, proof_issue: int, counter_issue: int) -> dict[str, dict[str, Any]]:
    return {
        PROOF_TASK: {
            "id": PROOF_TASK,
            "title": "Try to prove the variant without connectedness",
            "current": "v1",
            "revisions": [
                {
                    "revision": "v1",
                    "status": "active",
                    "target": f"{VARIANT}@v1",
                    "issue": proof_issue,
                    "proposal": proposal_url,
                    "kind": "proof",
                    "deliverable": "An informal proof that every finite simple graph with at least one edge and "
                    "at most two odd-degree vertices has an Euler trail, or a written failed approach that "
                    "pinpoints the step where connectedness is needed.",
                    "related": [COUNTER_TASK],
                }
            ],
        },
        COUNTER_TASK: {
            "id": COUNTER_TASK,
            "title": "Look for a counterexample to the variant",
            "current": "v1",
            "revisions": [
                {
                    "revision": "v1",
                    "status": "active",
                    "target": f"{VARIANT}@v1",
                    "issue": counter_issue,
                    "proposal": proposal_url,
                    "kind": "counterexample",
                    "deliverable": "An explicit finite simple graph with at least one edge and at most two "
                    "odd-degree vertices, together with an argument that no single trail uses all of its edges.",
                    "related": [PROOF_TASK],
                }
            ],
        },
    }


PROPOSAL_TITLE = "[demonstration] Can we remove connectedness?"


def proposal_body(seeded_by: str | None) -> str:
    banner = (
        f"<!-- fleet-seed: demo-proposal -->\n> **Demonstration.** Seeded by `{seeded_by}` with "
        "`python -m fleet seed-demo` to start the Euler-trail\n> walkthrough. It is a known theorem, "
        "not an open problem.\n"
        if seeded_by
        else ""
    )
    return f"""{banner}
### Idea
Can we remove connectedness? The target `EULER@v1` assumes the graph is connected. Does the conclusion still hold
for every finite simple graph with at least one edge and at most two vertices of odd degree?

### Which target or thread does it concern?
`EULER@v1` (mission/targets/EULER.json)

### References (optional)
Hierholzer 1873, doi:10.1007/BF01442866

### Suggested test (optional)
Look at small disconnected graphs whose degrees are all even.
"""


def task_title(task_id: str, task: dict[str, Any]) -> str:
    return f"[task] {task_id} v1: {task['title']}"


RESULT_TEMPLATE = """### Research result
**Task:** {task} {revision}
**Kind:** counterexample | proof | partial-result | failed-approach | citation | exposition | figure
**Claim or finding:** one or two sentences
**Assumptions:** the exact assumptions you used, separated by ;
**Evidence:** links (gist, notebook, paper, PR) separated by ;
**Remaining gaps:** what is not yet checked, or "none known"
**Agent/client:** optional, e.g. "Claude Code, declared by the account owner"

Then the argument itself, in Markdown."""


def task_issue_body(task_id: str, task: dict[str, Any], repo: str, branch: str, seeded_by: str) -> str:
    rev = task["revisions"][0]
    blob = f"https://github.com/{repo}/blob/{branch}"
    template = RESULT_TEMPLATE.format(task=task_id, revision=rev["revision"])
    return f"""<!-- fleet-seed: {task_id} -->
> **Demonstration task.** Seeded by `{seeded_by}` with `python -m fleet seed-demo`.

This issue is the discussion thread of **{task_id} {rev["revision"]}** ({rev["kind"]}).
The pinned record is [mission/tasks/{task_id}.json]({blob}/mission/tasks/{task_id}.json);
it investigates [`{rev["target"]}`]({blob}/mission/targets/{rev["target"].split("@")[0]}.json)
and was proposed in {rev["proposal"]}.

**Deliverable.** {rev["deliverable"]}

**Claim it** by commenting exactly this, as a comment of its own (it is pending until the
[board](https://github.com/{repo}/blob/fleet-state/BOARD.md) shows it):

    /claim {task_id} {rev["revision"]}

**Release it** with `/release {task_id} {rev["revision"]} <receipt>`, where the receipt is the ID of your
granting comment, shown on the board.

**Post a result** (no lease needed) as a comment in this format:

```markdown
{template}
```
"""


def digest(proposal_url: str, proof_issue: int, counter_issue: int, author: str, date: str) -> str:
    return f"""# Digest D-0001

_Drafted by `{author}` on {date} with `python -m fleet seed-demo` (demonstration bootstrap, not a model
output). Suggestions read: 1. Tasks recommended: 2 (limit 3)._

## Can we remove connectedness? ({proposal_url})

**Why:** The proposal asks whether the main hypothesis of `EULER@v1` is necessary. Either answer teaches us
something, and the question is small enough for a newcomer to settle quickly.
**Next experiment:** Run two competing tasks on the same variant `EULER-NC@v1`: T-001 tries to prove it
(issue #{proof_issue}) and T-002 searches for a counterexample (issue #{counter_issue}). Neither task changes
`EULER@v1`.
**Would change our mind:** A reviewed counterexample settles the variant negatively, and T-001 should then
record where its argument used connectedness. A proof that survives review would make connectedness redundant.

## Not promoted

_None._
"""


def triage_state(last_issue: int, digest_id: str) -> dict[str, Any]:
    return {"schema": 1, "last_issue_seen": last_issue, "considered": {str(last_issue): digest_id}}
