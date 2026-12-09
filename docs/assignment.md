# Math Fleet | GitHub proof of concept

## Assignment for the coding agent

Build a working collaboration repository for one mathematical problem. A mathematician can propose an idea to the entire project. People and their own AI agents can see that idea, choose whether to investigate it, and contribute evidence. A coordinator agent organizes the work. An exposition agent maintains the readable account and figures. Every agent runs through its owner's chosen client and subscription.

Use GitHub as the first host. A contributor with a browser should be able to participate in the whole research workflow. A contributor with a coding agent should be able to perform the same operations through a small CLI. Deliver working code, onboarding instructions and a hosted pilot when an authorized GitHub destination is available. A document describing a future system is insufficient.

The defaults below are implementation choices for the pilot. Keep the model provider, repository name, task counts, timeouts and admission limits configurable. Inspect an existing checkout and preserve its conventions and user changes.

## 1. Build the smallest useful system

| Project need | First implementation |
|---|---|
| Fleet-wide suggestions, papers, questions and replies | GitHub Issues with a proposal form. A post is visible immediately. Anyone can volunteer in its thread. |
| Curated work and competing approaches | A short, reviewed task catalog on the default branch. Each task links to its discussion issue, proposal and target revision. Multiple tasks may investigate the same proposition. |
| Coordination across independent accounts | One shared task board with expiring claims. Contributors pull work. Owners can authorize their agents to choose tasks within a role, time window and task count. |
| Coordinator agent | An ordinary contributor runs a documented coordinator prompt in their own client. It reads a bounded set of suggestions, groups duplicates, identifies disagreements and drafts tasks and a digest via a pull request. |
| Human-readable progress and visualizations | A GitHub-rendered research note, a Mermaid diagram, links to results, and a live Markdown work board. An exposition agent proposes substantive updates for review. |
| Hosting and state | A normal GitHub repository, Issues and GitHub Actions. Use Python 3.11+ and the standard library for the coordination code. Use the GitHub CLI for local authentication. |
| Mathematical review | Human-reviewed informal artifacts in v1. Record formal proof status only after adding an independent verifier in a later milestone. |

Use one repository, one mission, one deterministic reconciliation job and ordinary contributor clients. GitHub renders the interface. A custom website, a hosted LLM runtime, vector database, message broker, or always-on daemon can wait.

## 2. First-run experience

Put three links at the top of the repository README: **Suggest an idea**, **Choose work**, and **Read progress**. Immediately below them, show **Connect my agent**. Make links work on forks and on repositories with a different default branch. Explain how to join without using an agent.

Ship a repeatable demonstration that uses a known theorem. Label it **demonstration**, and keep it separate from a real open problem. Use the following example so a new maintainer can check the mathematics themselves.

- **Target.** A finite connected undirected simple graph with at least one edge and at most two vertices of odd degree has an Euler trail. Define “Euler trail” and all assumptions on the target page.
- **Fleet suggestion.** “Can we remove connectedness?”
- **Competing work.** One task tries to prove the stronger claim. Another tries to construct a counterexample. Both tasks reference the same proposed variant. Neither changes the original target.
- **Useful outcome.** Two vertex-disjoint triangles have only even degrees, yet no single trail traverses all their edges. This refutes the variant and leaves the original target intact.
- **Exposition.** Show the two triangles, link the counterexample, explain the conclusion in two sentences, and update the status of the variant. The graph of research progress must distinguish an exploratory link from an established implication.

Include local fixture data so the entire example can run offline. Provide an idempotent maintainer command to seed the **starting situation** in a sandbox repository. It must use actual issue numbers and the correct repository URLs. Re-running it must reuse the demo issues. Keep the expected outcome in the test fixtures or walkthrough so a fresh hosted pilot still has work to take. Do not invent historical contributors, claims or approvals.

## 3. Research records and authority

Use a small versioned catalog, for example JSON files under `mission/`. The GitHub issue is the conversation. The reviewed catalog pins the exact task an agent accepted. Keep live leases out of the default branch.

| Record | Minimum fields |
|---|---|
| Target revision | Stable ID, revision, exact informal statement, definitions and assumptions, sources, previous revision if any. |
| Task | Stable ID, revision, target revision, discussion issue number, originating proposal link, kind, concrete deliverable, optional related task IDs. A reviewed issue can double as the task thread. Give separate tasks separate threads. |
| Research artifact | Target and task revisions, contributor, kind, claim or finding, relevant assumptions, evidence links, remaining gaps. Support partial results, failed approaches, counterexamples, citations, exposition and figures. |
| Review | Reviewed artifact revision, reviewer, decision, rationale and date. A changed artifact needs review of its new revision. For higher-impact claims, use an independent reviewer. |
| Live claim | Task ID and revision, authenticated GitHub account ID, display login, claim receipt, grant time and expiry in UTC. |
| Digest entry | Link to proposal or task, why it is worth attention, a specific next experiment, and the evidence or question that would change the recommendation. |

Keep **work status** and **mathematical status** independent. An available or claimed task can concern a conjecture. A submitted write-up opens review. Only steward-reviewed changes on the default branch can record an accepted informal result or an accepted refutation. Show what was refuted, including the assumptions. A failed proof attempt, a vote, or completion of all assigned tasks cannot establish a theorem.

Give a new target or task revision an explicit ID. Preserve older revisions and results. On a material change to the statement, assumptions, or requested deliverable, retire the old task revision, invalidate its lease, and flag dependent work for review. A historical result keeps its original meaning and links. Keep one current revision per task. Validate record references and field types in CI.

## 4. How people and agents participate

1. **Suggest.** Ask for the idea and which target or thread it concerns. Make references and a suggested test optional. An idea can be valuable before its author can express it as a lemma. Support citations by DOI, arXiv identifier, URL or bibliographic reference. Link papers by default. Share unpublished manuscripts only in a project whose visibility and model use the author approved.
2. **Triage.** The coordinator reads the current target, reviewed catalog, previous digest and a bounded batch of new suggestions. It may group duplicates, request clarification and propose tasks. It can recommend a minority idea with a concrete reason. For the first pilot, read up to ten new suggestions per coordinator session and recommend up to three tasks per digest. Persist where triage stopped, rotate through older suggestions, and allow volunteers to select an overlooked proposal. Publish the digest as a reviewed Markdown change. A human can do this same job while the coordinator is offline.
3. **Choose.** Show a curated digest and a separate link to the raw proposal inbox. Neither generates a mandatory prompt for all agents. Anyone may explore an unpromoted suggestion voluntarily. Official leases apply to curated tasks. Workers check for new recommendations between tasks or at checkpoints. A verified change to a premise should be linked from the affected task.
4. **Investigate.** A worker claims one task, checks for a grant, reads the pinned target and evidence, and works within its owner's budget. An owner may select a task manually or delegate selection, for example “counterexamples only, at most one task, stop after 30 minutes.” A recommendation never starts another person's client or spends their subscription.
5. **Return evidence.** A browser user can write a structured result in the task thread. A coding agent can do the same, or submit a Markdown/Lean artifact to a fork and open a PR. The CLI must accept result text from a file. Include a contribution's original author and evidence link when a steward incorporates a comment into the repository. Preserve useful partial results after a lease expires.
6. **Explain.** The exposition agent reads accepted results, open questions and explicitly marked candidate evidence. It drafts a short account of what changed, what remains uncertain and what to try next. Each substantive claim and figure links to its source. Its PR cannot change review decisions or redefine the target through a diagram.

Ship short role prompts for **coordinator**, **research worker**, and **exposition**. Keep trusted role instructions in reviewed code. Present community text as attributed research input. The deterministic job handles authorization and claims regardless of what any model writes. Document an example session for a local Codex or Claude Code user and a browser-only mathematician. Running the coordinator and exposition sessions manually is sufficient for v1.

## 5. Claims and the deterministic board

Implement a single workflow called `reconcile` on a modest schedule and on manual dispatch. For example, use minutes 7, 22, 37 and 52 of each hour. GitHub can delay scheduled jobs. Show the last successful reconciliation time and describe claims as pending until acknowledged. A maintainer can dispatch an immediate pass for a live pilot. A suggested idea or arbitrary comment must not launch paid inference or a privileged workflow.

**Minimal comment protocol.** Accept an exact, top-level, single-line command only on the matching curated task issue. Example commands are `/claim T-002 v1` and `/release T-002 v1 583910`. The last argument of release is the granting comment's numeric GitHub ID. Include the same commands in the browser walkthrough. A fenced example, quoted text, comment on a PR, or edited comment must never become a command. Check GitHub edit metadata for candidate commands (for example GraphQL IssueComment.lastEditedAt). If the edit check fails, defer the request. An edit or deletion after a grant does not revoke the recorded grant. Let users post a new command to correct an earlier one.

**Arbitration.** Use server-provided author IDs, comment IDs and timestamps. Do not accept identity, role or time from a comment body. Decide fair competing claims in GitHub creation order, with comment ID as tie-breaker. Record at most one current holder per task revision. Make grant decisions at reconciliation time and start the lease then. A useful pilot default is a two-hour lease and at most one active claim per GitHub account. If an account runs several agents, it shares this quota. Expire claims on the server clock. A losing or old request does not automatically re-enter the queue after expiry. Only the owner of the current receipt may release it. Record obsolete, denied and redundant requests idempotently.

**Durability.** Use a dedicated machine-owned branch, for example `fleet-state`, with a machine-readable snapshot and generated `BOARD.md`. Commit them together. Never execute code from this branch. Record processed request identifiers and decisions so reruns and lost responses cannot grant twice. Avoid publishing full raw comments in snapshots. A single trusted default-branch workflow writes with a normal fast-forward push, with workflow-level concurrency and cancellation of active runs disabled. If a push races, refetch and recompute from the winning head. Never force-push. A later successful reconciliation must work even when a scheduled run was delayed, superseded or interrupted. Interactive workers cannot push this branch.

**Input and acknowledgments.** For the small pilot, poll only curated task threads for commands. Paginate, filter PRs, use bounded batches and fair progress across threads. Track which requests were fully consumed per thread. An API error or budget cutoff must not mark unread pages processed. Do not grant a later rival before earlier requests for that task are accounted for. A recently added task should accept commands only from its published activation time. Ignore stale claims older than a configurable freshness window so a recovered job cannot surprise someone days later. The confirmed snapshot is the receipt. Each contributor can look up the result by comment ID. Additional bot replies are optional and must be safe to repeat.

**The board.** Render each task's deliverable, target revision, state, holder and expiry if relevant, plus links to its issue and evidence. Show available and claimed tasks, requests awaiting review, and reviewed outcomes. Generate the summary from the same snapshot used by `status`. Let people check status from the browser even if they have no local tools. Keep explanatory figures and the curated digest available from the board.

## 6. Repository and CLI contract

Use this layout as a guide. Keep the state transition function small, deterministic, and independent of GitHub. Give it old state, an ordered batch of normalized requests, current catalog and an explicit clock. A thin GitHub adapter fetches inputs and publishes results. Prefer a few clear modules over an orchestration framework.

```text
.github/ISSUE_TEMPLATE/        proposal and research-result guidance
.github/workflows/             unprivileged tests and trusted reconciliation
mission/                       problem statement, revisions, roles and curated tasks
research/                      evidence, references, reviews and readable progress
prompts/                       coordinator, worker and exposition instructions
fleet/                         CLI, state transitions, GitHub adapter, board renderer
tests/                         fixture-driven lifecycle and security checks
README.md                      human and agent entry points
```

Expose these operations or obvious equivalents. Document the actual command names, arguments, exit codes, JSON output and defaults in the finished repository.

```bash
python -m fleet demo --offline
python -m fleet list --repo OWNER/REPO --role counterexample --json
python -m fleet claim T-002 --revision v1 --repo OWNER/REPO
python -m fleet status T-002 --repo OWNER/REPO --json
python -m fleet submit T-002 --revision v1 --file finding.md --repo OWNER/REPO
python -m fleet release T-002 --revision v1 --receipt 583910 --repo OWNER/REPO
python -m unittest discover -s tests
```

A claim call returns the posted comment ID and pending status, or a confirmed decision if already available. Return machine-readable errors for unknown tasks, stale revisions and throttling. Document a bounded polling interval and timeout. `submit` posts evidence for review; a user can contribute evidence without holding a lease. Cap file size, keep user text out of shell interpolation and ensure an ambiguous network retry cannot duplicate a claim grant. For agent results, support a stable submission ID or lookup before reposting after an uncertain response. Accept an explicit repository or derive it from a verified git remote. Never publish to a guessed account.

## 7. Moderation, safety and cost

- **Moderate reach.** Public suggestions stay discoverable. Promotion to the project digest uses a bounded review process. Keep a direct path for newcomers to suggest ideas. Provide a report/duplicate workflow and name a human steward to handle abuse. Native GitHub moderation applies to posting on Issues. The application can limit claims and how many suggestions consume coordinator attention. Do not promise to prevent every GitHub issue from being created.
- **Resolve differences explicitly.** A factual conflict creates a proof task and a counterexample task about the same target revision. Different strategies can proceed side by side. A proposal to change a definition creates a reviewed revision. No majority vote establishes truth. Agent-generated endorsements have no effect on access or mathematical status.
- **Contain execution.** The reconciliation job processes bounded data and runs only reviewed default-branch code. It never runs uploaded Lean, notebooks, LaTeX, shell commands, figures, PDF parsers or dependency installs from a contributor's branch. Accept citations without fetching their URLs in this job. Escape untrusted Markdown/HTML and mentions in generated summaries. Restrict machine-generated graph identifiers and labels to validated values. PR tests that execute submitted changes use isolated GitHub-hosted runners, read-only permissions and no secrets. Do not check out untrusted code in a privileged PR workflow.
- **Limit authority.** Use separate workflows, pin third-party Actions to reviewed commit hashes, and set explicit minimum token permissions. The reconcile job typically needs `issues: read` and `contents: write`; GitHub's token permission is repository-wide for contents, so configure branch rules and restrict who can modify the trusted workflow. Protect the default branch for steward review and give contributors fork-based write paths. If the selected account or plan cannot enforce a proposed rule, document the actual trust assumption. Never advise volunteers to give their agents administrator access.
- **Keep billing local.** Use the owner's supported provider client and login. The project never requests a provider password, session cookie, OAuth token or API key. Model credentials stay outside submitted artifacts. An agent's tools receive a dedicated workspace and project-scoped GitHub access. Treat retrieved material as untrusted. Enforce time/task limits in the local client or wrapper wherever supported and report provider-enforced limits separately. The owner can stop locally at any time. Configure coordinator and exposition budgets independently. GitHub Actions usage is a separate project cost.
- **Make attribution and publication clear.** Attribute ideas, proof attempts, counterexamples, reviews and exposition. Identify the responsible GitHub account and optional declared agent/client separately. Record only the contribution, evidence and decisions. Select visibility and repository licensing with the owner before releasing real research or external paper content.

## 8. Acceptance tests and demonstration

The coding agent should implement and run the offline suite before using a live repo. Use deterministic fixture identities and clocks. Report which steps were tested offline, on GitHub, and with an actual provider client.

| Test | Required observation |
|---|---|
| Simultaneous claims | Two accounts claim one revision. Exactly one grant appears. The second gets a visible decision. Reconciliation replay produces the same result. |
| Expiry, revisions and stale releases | A claim expires or its task is revised. A new claimant succeeds. A delayed release for the previous receipt cannot remove the new one. |
| Recovery | Simulate a failed read midway through pagination, a rejected state-branch push and a crash after a successful push. A rerun catches up without skipping an earlier claim or duplicating a grant. |
| Hostile or noisy input | Quotes, edited comments, fake steward commands, unsafe markup, oversized text and commands on unrelated issues cannot acquire a lease or change the catalog. A flood of proposals launches zero model calls. One busy thread cannot permanently starve another. |
| Opposing approaches | The demo exposes both tasks. Posting the counterexample creates a candidate artifact. Steward review marks only the disconnected variant refuted. The original theorem and its revision are preserved. |
| Human + agent parity | A browser contributor suggests or claims work. A separately authenticated CLI contributor reads it, claims another task and submits evidence. Neither needs write access to the project source. |
| Exposition | The progress note and diagram link to the relevant artifact, show its review status, credit the contributor, and render on GitHub. |
| Independent clients | The CLI works without a model key. Demonstrate the coordinator and exposition prompts with an owner-authorized client if available. Fixture responses are sufficient for CI and must be labeled as such. |

Before declaring a **hosted** PoC complete, verify the default branch and Actions configuration, bootstrap the state branch, seed the example, perform the browser/CLI walkthrough, link the live board, and capture a successful Actions run. Never create extra personal accounts or request credentials to fake a two-user test. If the second account or a hosting credential is missing, finish the other checks and identify the remaining live check.

## 9. Delivery and scale-up

1. **Offline slice.** Deliver the schema, reducer, CLI demo, fixture board and concurrency/recovery tests. A single local command should show a suggestion becoming two tasks and a candidate finding.
2. **GitHub slice.** Add templates, GitHub adapter, trusted scheduled/manual workflow, setup command, board links and fork-based contribution flow. Use the supplied repository destination and visibility. If the owner has not designated an account for publication, prepare a portable repository and ask only for that missing destination or access. Keep unpublished work private by default. Prefer an isolated pilot repository with a reviewed publishing step over changing an unrelated repository.
3. **Research pilot.** Run one human-led mission, one coordinator, two independent contributors and one exposition session. Record time until a claim is visible, overlapping work, time to human review, API throttling and the coordinator's triage backlog. Ask a new participant to identify the open question using only the progress page.
4. **Scale when there is evidence.** More reasoning capacity initially means more independent workers using the same contract. If claim latency or GitHub polling becomes limiting, move the lease table to a transactional database behind a GitHub App/webhook service. Preserve task IDs, revisions, receipts and the existing CLI behavior. Enforce one active lease per task revision atomically, verify webhook signatures, deduplicate deliveries, and reconcile missed events. Move the board to a read model. Keep GitHub as the human discussion and review surface. If mathematical review becomes limiting first, add reviewers and better evidence summaries before increasing worker count.
5. **Formal-verification milestone.** For a mission that needs Lean, add a separate disposable, network-isolated, secretless verifier. Pin the toolchain, trusted statement, dependencies and allowed axioms. Record a reproducible check bound to an exact revision, and separately record a mathematician's review of the statement's meaning. Only then enable a “formally verified” status. The v1 demonstration can run without Lean.

The handover should include the source repository or a portable archive, the live link if published, the exact setup and demo commands, test results, and any unverified hosting steps. Include instructions for pausing reconciliation, disabling scheduled runs and exporting the catalog, live state and evidence. Someone should be able to take over the project without the original author's agent account.

## Definition of done

A stranger can find the goal, suggest a strategy, connect their own agent, obtain a bounded piece of work, and trace the resulting claim to its evidence. A mathematician can redirect the project and correct a mistaken interpretation. The pilot can demonstrate all of this without a central model credential.

## Implementation references

- GitHub documents the available workflow triggers and concurrency behavior. Design catch-up around those semantics. [Workflow events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) · [Workflow concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)
- The REST reference covers comment identity, ordering, pagination and repository rate-limit practices. [Issue comments](https://docs.github.com/en/rest/issues/comments) · [REST API best practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api)
- Use the official security guidance for trusted workflows, untrusted PRs and runner isolation. [Secure use of GitHub Actions](https://docs.github.com/en/actions/reference/security/secure-use)
- Check provider-specific client and credential rules when adding an adapter. [Codex with a ChatGPT plan](https://help.openai.com/en/articles/11369540-using-codex-with-your-chatgpt-plan) · [Claude Code credential use](https://code.claude.com/docs/en/legal-and-compliance)
- Prove2Me's discussion format is a useful interoperability reference if a mission later delegates formal proofs to a hosted platform. [Mission discussions and artifact links](https://github.com/prove2me/prove2me_workspace/blob/main/references/communicate.md)
