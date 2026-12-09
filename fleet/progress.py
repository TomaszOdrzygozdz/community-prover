"""Generated sections of research/PROGRESS.md.

The exposition agent (or a human) writes the prose of PROGRESS.md. The status
table and the Mermaid research graph between the ``fleet:generated`` markers are
computed from the reviewed catalog, so an exposition PR cannot change a review
decision or redefine a target through a diagram: CI (``fleet check``) fails if
the generated block does not match the catalog.

Graph semantics:
  dotted arrows  = exploratory links: a variant of, a task investigating, an
                   unreviewed or rejected artifact about
  thick arrows   = established by an accepted steward review (refutes / establishes)
Labels contain validated identifiers and a fixed vocabulary only.
"""

from __future__ import annotations

from pathlib import Path

from .catalog import Catalog
from .util import ARTIFACT_ID, REVISION, TARGET_ID, TASK_ID, md_inline, ref, safe_login, split_ref

BEGIN = "<!-- fleet:generated:begin (do not edit by hand; run `python -m fleet render-progress`) -->"
END = "<!-- fleet:generated:end -->"

STATUS_LABEL = {
    "known-result": "known result",
    "conjecture": "open conjecture",
    "question": "open question",
    "refuted": "REFUTED (reviewed)",
    "proved-informal": "PROVED informally (reviewed)",
    "conflict": "CONFLICTING reviews",
    "unknown": "unknown",
}


def _node(record_ref: str) -> str:
    record_id, revision = split_ref(record_ref)
    if not (TARGET_ID.match(record_id) or TASK_ID.match(record_id) or ARTIFACT_ID.match(record_id)):
        raise ValueError(f"refusing to draw unvalidated identifier {record_id!r}")
    if not REVISION.match(revision):
        raise ValueError(f"refusing to draw unvalidated revision {revision!r}")
    return f"{record_id}_{revision}".replace("-", "_")


def mermaid(catalog: Catalog) -> str:
    lines = ["```mermaid", "flowchart LR"]
    reviewed: dict[str, dict] = {}
    for review_id, review in sorted(catalog.reviews.items()):
        reviewed.setdefault(review["artifact"], {})[review_id] = review

    for target_id, target in sorted(catalog.targets.items()):
        for rev in target["revisions"]:
            target_ref = ref(target_id, rev["revision"])
            status = catalog.math_status(target_ref)["status"]
            old = "" if target["current"] == rev["revision"] else "<br/>(older revision)"
            lines.append(f'  {_node(target_ref)}["{target_ref}<br/>{STATUS_LABEL[status]}{old}"]')
            lines.append(f"  class {_node(target_ref)} st_{status.replace('-', '_')}")
            if rev.get("previous"):
                prev_ref = ref(target_id, rev["previous"])
                lines.append(f'  {_node(prev_ref)} -.->|"revised as"| {_node(target_ref)}')
        if target["role"] == "variant" and target.get("parent"):
            first = ref(target_id, target["revisions"][0]["revision"])
            lines.append(f'  {_node(target["parent"])} -.->|"variant asked"| {_node(first)}')

    for task_id, task in sorted(catalog.tasks.items()):
        rev = catalog.revision_of(task, task["current"])
        task_ref = ref(task_id, rev["revision"])
        state = "" if rev["status"] == "active" else "<br/>(retired)"
        lines.append(f'  {_node(task_ref)}(["{task_id} {rev["revision"]}<br/>{rev["kind"]} task{state}"])')
        lines.append(f"  class {_node(task_ref)} task")
        lines.append(f'  {_node(task_ref)} -.->|"investigates"| {_node(rev["target"])}')

    for art_id, artifact in sorted(catalog.artifacts.items()):
        rev = catalog.revision_of(artifact, artifact["current"])
        art_ref = ref(art_id, rev["revision"])
        lines.append(f'  {_node(art_ref)}[/"{art_id} {rev["revision"]}<br/>{rev["kind"]}"/]')
        lines.append(f"  class {_node(art_ref)} artifact")
        if rev.get("task"):
            lines.append(f'  {_node(rev["task"])} -.->|"produced"| {_node(art_ref)}')
        established = [
            (rid, r)
            for rid, r in reviewed.get(art_ref, {}).items()
            if r["decision"] == "accept" and r.get("effect")
        ]
        if established:
            for review_id, review in established:
                lines.append(
                    f'  {_node(art_ref)} ==>|"{review["effect"]} ({review_id})"| {_node(rev["target"])}'
                )
        else:
            word = {"counterexample": "candidate counterexample", "proof": "candidate proof"}.get(
                rev["kind"], "evidence about"
            )
            lines.append(f'  {_node(art_ref)} -.->|"{word} (not established)"| {_node(rev["target"])}')

    lines += [
        "  classDef st_known_result fill:#e8f4ea,stroke:#2e7d32",
        "  classDef st_conjecture fill:#fff8e1,stroke:#b28704",
        "  classDef st_question fill:#fff8e1,stroke:#b28704",
        "  classDef st_refuted fill:#fdecea,stroke:#c62828,stroke-width:2px",
        "  classDef st_proved_informal fill:#e8f4ea,stroke:#2e7d32,stroke-width:2px",
        "  classDef st_conflict fill:#fdecea,stroke:#000,stroke-width:3px",
        "  classDef st_unknown fill:#eeeeee",
        "  classDef task fill:#e3f2fd,stroke:#1565c0",
        "  classDef artifact fill:#f3e5f5,stroke:#6a1b9a",
        "```",
    ]
    return "\n".join(lines)


def status_table(catalog: Catalog) -> str:
    rows = ["| Statement | Status | Exact statement | Assumptions | Evidence |", "|---|---|---|---|---|"]
    for target_id, target in sorted(catalog.targets.items()):
        for rev in target["revisions"]:
            target_ref = ref(target_id, rev["revision"])
            status = catalog.math_status(target_ref)
            evidence = []
            for e in status["evidence"]:
                art_id = split_ref(e["artifact"])[0]
                evidence.append(
                    f"[{e['artifact']}](artifacts/{art_id}.json) {e['effect']}, "
                    f"[{e['review']}](reviews/{e['review']}.json)"
                )
            current = "" if target["current"] == rev["revision"] else " (older)"
            rows.append(
                f"| [`{target_ref}`](../mission/targets/{target_id}.json){current} "
                f"| {STATUS_LABEL[status['status']]} "
                f"| {md_inline(rev['statement'], 400)} "
                f"| {md_inline('; '.join(rev['assumptions']), 300)} "
                f"| {'; '.join(evidence) or 'none yet'} |"
            )
    return "\n".join(rows)


def contributions(catalog: Catalog) -> str:
    if not catalog.artifacts:
        return "_No research artifacts have been incorporated yet._"
    rows = [
        "| Artifact | Kind | About | Contributor | Agent/client (declared) | Review |",
        "|---|---|---|---|---|---|",
    ]
    for art_id, artifact in sorted(catalog.artifacts.items()):
        rev = catalog.revision_of(artifact, artifact["current"])
        art_ref = ref(art_id, rev["revision"])
        decisions = [
            f"[{rid}](reviews/{rid}.json): {r['decision']}"
            for rid, r in sorted(catalog.reviews.items())
            if r["artifact"] == art_ref
        ]
        rows.append(
            f"| [`{art_ref}`](artifacts/{art_id}.json) | {rev['kind']} | `{rev['target']}` "
            f"| {safe_login(rev['contributor']['login'])} | {md_inline(rev.get('agent') or 'none declared', 80)} "
            f"| {'; '.join(decisions) or '**awaiting review**'} |"
        )
    return "\n".join(rows)


def generated_block(catalog: Catalog) -> str:
    return "\n".join(
        [
            BEGIN,
            "",
            "### Status of every statement",
            "",
            status_table(catalog),
            "",
            "### Research graph",
            "",
            "Dotted arrows are exploratory links (a variant someone asked about, a task investigating a "
            "statement, a result not yet accepted). Thick arrows are established by an accepted steward review.",
            "",
            mermaid(catalog),
            "",
            "### Contributions",
            "",
            contributions(catalog),
            "",
            END,
        ]
    )


def splice(text: str, block: str) -> str:
    if BEGIN not in text or END not in text:
        raise ValueError("PROGRESS.md lacks the fleet:generated markers")
    head, rest = text.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    return head + block + tail


def render_file(catalog: Catalog, path: Path) -> tuple[str, str]:
    """Return ``(current_text, regenerated_text)`` for PROGRESS.md."""
    current = path.read_text(encoding="utf-8")
    return current, splice(current, generated_block(catalog))
