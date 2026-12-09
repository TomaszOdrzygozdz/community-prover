# Records, revisions and the claim protocol

## Two kinds of status, kept apart

| | Work status | Mathematical status |
|---|---|---|
| Values | available, claimed, retired | known result, conjecture, open question, **refuted**, **proved (informal)**, conflict |
| Lives in | `fleet-state` branch (`state.json`) | derived from the reviewed catalog on the default branch |
| Changed by | the `reconcile` workflow, from `/claim` and `/release` comments | a steward merging an **accepted review** of the current revision of an artifact |

A claimed task can concern a conjecture; a submitted write-up opens review; a failed proof attempt,
a vote, or the completion of all tasks never establishes a theorem. Formal ("verified") status does not
exist in v1; it needs the independent verifier described in the assignment's milestone 5.

## Records (default branch, reviewed)

All records are JSON, one file per record ID, with every revision kept inside the file.
`python -m fleet check` validates field types and references in CI.

| Record | File | Key fields |
|---|---|---|
| Mission | `mission/mission.json` | id, title, kind (`demonstration`/`research`), stewards (`login` + numeric `id`), config overrides |
| Target | `mission/targets/<ID>.json` | role (`primary`/`variant`), parent (for variants), proposal link, `current`, revisions: statement, definitions, assumptions, sources, previous, standing |
| Task | `mission/tasks/T-NNN.json` | `current`, revisions: status (`active`/`retired`), target revision, discussion issue, proposal link, kind, deliverable, related tasks, optional activated_at |
| Artifact | `research/artifacts/A-NNNN.json` | revisions: target and task revisions, contributor (login + id), declared agent, kind, claim, assumptions, evidence links, gaps, source link, body file |
| Review | `research/reviews/R-NNNN.json` | reviewed artifact revision, reviewer (login + id), decision, effect (`refutes`/`establishes`/null), rationale, date |
| Digest | `research/digests/D-NNNN.md` | per entry: link, why, next experiment, what would change the recommendation |

Revisions are named `v1`, `v2`, ... and referenced as `ID@vN` (for example `T-002@v1`, `EULER-NC@v1`).

**Changing a statement or deliverable.** Never edit a published revision. Add a new revision (with
`previous`), point `current` at it, and in the same pull request retire task revisions that pinned the
old one (`status: retired`, `retired_reason`). CI refuses an active task pinned to a non-current target
revision. On the next pass the reconciler revokes leases on retired task revisions; dependent artifacts are
listed as *flagged for re-review* on the board. Old results keep their original meaning and links.

**Review authority.** CI accepts a review only from a steward or listed reviewer. A review with an effect
must `accept` an artifact of the matching kind (`refutes` needs a counterexample, `establishes` a proof)
and must come from someone other than the contributor. A review applies to one artifact revision: when an
artifact changes, its new revision needs a new review before it counts.

## Claims: the comment protocol

Commands are read only from the issues of **active curated tasks**. A command is an entire comment of
exactly one line:

```text
/claim T-002 v1
/release T-002 v1 583910
```

The last argument of `/release` is the receipt: the comment ID of the granted claim.

Not commands, ever: quoted or fenced text, a command with other text, a command on another issue or a
pull request, an **edited** comment (GitHub's `lastEditedAt` is set), a comment hidden by a moderator, a
comment by a deleted account. Unknown slash commands (`/accept`, `/steward ...`) are recorded as ignored.
Identity, role and time are never read from a comment body.

## Arbitration (the `reconcile` pass)

1. Read the previous snapshot from `fleet-state`. Record the first time each active task revision is seen:
   its **activation time**. Commands posted earlier are ignored.
2. Revoke leases on task revisions that are no longer current, then expire leases whose time has passed.
3. Read new comments from each task thread, oldest first, resuming at the stored cursor (bounded per
   thread and per pass; the starting thread rotates so a busy thread cannot starve others). A page that
   fails is not consumed.
4. Decide every new command once, in GitHub creation order across all threads, comment ID breaking ties:
   - `claim`: ignored if older than the freshness window (default 24 h); `denied` if the task revision is
     held, or the account already holds its maximum (default 1) of active leases; `redundant` if the
     account already holds it; otherwise `granted`, with the lease starting **now** (reconciliation time)
     and lasting the lease time (default 120 minutes).
   - `release`: `released` only if the receipt is the current lease and the author is its holder;
     otherwise `rejected`. A delayed release for an old receipt cannot remove a newer lease.
   - A command whose edit status could not be verified is **deferred**: neither it nor any later comment
     in its thread is consumed, so no later rival can overtake it.
5. Write `state.json` and `BOARD.md` in one commit on top of the head read in step 1, advancing
   `fleet-state` by fast-forward only. If another pass moved the branch, start again from the new head.

Each decision is stored with its comment ID, so rerunning a pass, a crash after a successful write, or a
lost response never decides a request twice. A denied request never re-enters a queue. The confirmed
snapshot is the receipt: `python -m fleet status --comment ID` or a search for the ID in `state.json`.
The bot posts no replies in v1.

## Results awaiting review

Structured result comments in task threads (the `### Research result` template) are listed on the board
with author, kind and link until a steward incorporates them with `fleet incorporate`. Only metadata is
stored on the state branch, never the text.
