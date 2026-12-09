# Math Fleet: Euler trails (demonstration)

**[Suggest an idea](../../issues/new?template=proposal.yml)** · **[Choose work](../../blob/fleet-state/BOARD.md)** · **[Read progress](research/PROGRESS.md)**

**[Connect my agent](docs/connect-your-agent.md)**: let your own Claude Code, Codex or other client
pick up bounded work under your login and your subscription.

> **Demonstration.** This mission replays a *known theorem* so a new maintainer can check every step:
> a finite connected graph with at least one edge and at most two odd-degree vertices has an Euler trail
> ([target](mission/targets/EULER.json)). It exercises the workflow; it is not an open problem.

## Join without an agent

You need only a GitHub account and a browser.

1. **Suggest**: open [Suggest an idea](../../issues/new?template=proposal.yml). Your idea is public at
   once; a reference or a test is optional.
2. **Choose**: the [work board](../../blob/fleet-state/BOARD.md) lists curated tasks, who holds what, and
   results waiting for review. The [digests](research/digests/) explain why each task matters.
3. **Claim**: in the task's issue, post a comment that is exactly `/claim T-002 v1`. It is *pending*
   until the board shows it (about 15 minutes).
4. **Return evidence**: paste the result template from the task issue, fill it in, post it. You need no
   lease to contribute evidence, and a failed approach counts.
5. **Release**: `/release T-002 v1 <receipt>` when you stop (the receipt is your granting comment's ID,
   shown on the board).

The full walkthrough is in [CONTRIBUTING.md](CONTRIBUTING.md).

## How it works

```mermaid
flowchart LR
  P["Proposal issues<br/>(anyone, visible at once)"] -->|bounded batch| C["Coordinator session<br/>(a contributor's own client)"]
  C -->|digest + task drafts, PR| S["Steward review<br/>(default branch)"]
  S --> K["Reviewed catalog<br/>mission/ + research/"]
  K --> R["reconcile workflow<br/>(deterministic, every ~15 min)"]
  T["/claim, /release in<br/>task threads"] --> R
  R --> B["fleet-state branch<br/>state.json + BOARD.md"]
  B --> W["Workers: people and<br/>their own agents"]
  W -->|results in threads or PRs| S
  K --> E["Exposition session<br/>PROGRESS.md + figures, PR"]
```

- **Issues are the conversation.** Suggestions, questions and replies live in GitHub Issues.
- **The reviewed catalog is the authority.** Targets, tasks, artifacts and reviews are versioned JSON
  under [`mission/`](mission/) and [`research/`](research/), changed only through reviewed pull requests.
  Only a steward's accepted review can mark a statement refuted or (informally) proved.
- **Claims are leases**, decided by one deterministic job from GitHub metadata (author ID, comment ID,
  creation time). Default: a 2-hour lease, one active lease per account, shared by all its agents.
- **No central model.** Coordinator, worker and exposition sessions run in contributors' own clients
  using the [role prompts](prompts/). The repository holds no model credential and nothing here triggers
  paid inference.

Work status (available, claimed) and mathematical status (open, refuted, proved informally) are
independent: finishing every task establishes nothing by itself.

## For developers and maintainers

Python 3.11+, standard library only; the GitHub CLI (`gh auth login`) for authentication.

```bash
python -m fleet demo --offline                      # the whole story locally, with fixtures
python -m unittest discover -s tests                # offline lifecycle and security tests
python -m fleet list --repo OWNER/REPO --role counterexample --json
python -m fleet claim T-002 --revision v1 --repo OWNER/REPO
python -m fleet status T-002 --repo OWNER/REPO --json
python -m fleet submit T-002 --revision v1 --file finding.md --repo OWNER/REPO
python -m fleet release T-002 --revision v1 --receipt 583910 --repo OWNER/REPO
```

| Document | Contents |
|---|---|
| [docs/cli.md](docs/cli.md) | Every command, argument, JSON shape, exit code and default |
| [docs/protocol.md](docs/protocol.md) | Records, revisions, the comment protocol and the arbitration rules |
| [docs/connect-your-agent.md](docs/connect-your-agent.md) | Example sessions for Claude Code, Codex and a browser-only mathematician |
| [docs/operations.md](docs/operations.md) | Setup, seeding the demo, pausing, exporting, handover and the trust model |
| [docs/verification.md](docs/verification.md) | What was tested offline, on GitHub and with a provider client; open live checks |
| [docs/assignment.md](docs/assignment.md) | The original assignment this proof of concept implements |

Development uses [uv](https://docs.astral.sh/uv/) (`uv sync`, `uv run pytest`, `uv run ruff check .`),
but contributors need none of it: a clone and `python -m fleet` suffice.
