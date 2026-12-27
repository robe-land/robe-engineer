# Repository inspection and verification

## Robe Land ecosystem architecture

For work that concerns product, service, or platform boundaries, use the
[canonical ecosystem architecture overview](../docs/architecture/robe-land-ecosystem.md)
and its linked accepted decisions. Link to that source instead of duplicating
its architecture definitions. Treat capability status as evidence-specific:
an accepted direction does not prove implementation, and conceptual layers
do not require separate repositories or deployments.

## Lifecycle command map

Use the repository's `eng-lifecycle` commands for lifecycle operations. The
[Engineering lifecycle CLI guide](../README.md#engineering-lifecycle-cli)
is the authoritative command reference. This index addresses the instruction
discovery gap recorded in [#48](https://github.com/robe-land/robe-engineer/issues/48).

- Start or continue work with `start` or `continue`.
- Record workspace ownership and handoffs with `workspace-audit` and
  `checkpoint`.
- Prepare and evaluate candidates with `commit`, `review`,
  `architecture-review`, and `status`; use `approve` and `integrate` only at
  their authorized gates.
- Use `resume` only for interrupted post-approval integration. It recovers
  from persisted candidate and execution state; do not manually retry or
  recreate an integration operation.
- Use `verify-focused` for configured diagnostics, `verify-protection` for
  repository protection checks, and `project-reconcile` for a read-only
  Project snapshot.

Invoke these commands instead of duplicating their state tracking, workspace
audits, configured checks, CI waits, or recovery as agent-orchestrated Git or
GitHub procedures. `review` applies configured visual verification when
applicable. These operations do not grant permission or replace the separate
readiness, architectural-review, and owner-approval requirements. Only the
user's exact `APPROVED` authorizes integration of that reviewed candidate;
verification, review, and authorization flags do not substitute for it.

## Starting feature work

Use the existing working checkout for routine feature development. Do not
create a linked Git worktree unless the developer explicitly requests one.
For a new feature, run `eng-lifecycle start --repo .` from the repository root.
For an already active feature branch, use
`eng-lifecycle continue --repo . --feature <branch>`, whether or not the branch
tracks a remote. Follow the command's reported branch and state. If lifecycle
startup or continuation is blocked, preserve existing work and follow the
CLI guide; do not request a routine branch name or scope, stash or reset
changes, or switch directories to bypass the blocker.

For routine read-only Git inspection, use predictable individual commands
such as `git status --short --branch` and `git --no-pager diff --stat`.
Set the repository root using the terminal tool's working-directory option
when available, rather than adding `git -C`, `env --chdir`, or absolute
executable paths. If that option is unavailable, explain the limitation and
use the least intrusive explicit repository targeting needed.

Run `./scripts/verify` from the repository root for the required local
verification. Invoke the entry point directly rather than assembling ad hoc
shell commands, environment assignments, output redirection, or compound
shell logic. Preserve command exit codes and report actual results.

For repository onboarding and before integration, run
`eng-lifecycle verify-protection --repo .`. Keep
`.github/lifecycle.json`'s protection map aligned with the existing
`main`, `master`, and `develop` branches and their applicable CI checks, and
maintain the corresponding GitHub protections. A GitHub Free/private
exception is visible as an exception, not protection; never bypass failed or
unverifiable checks.
See the CLI guide and [branch protection policy](../docs/decisions/branch-protection-policy.md)
for the full contract.

Invoke lifecycle operations with `eng-lifecycle` from `PATH`, not an
absolute or session-specific virtual-environment path. Follow the
[developer setup](../README.md#engineering-lifecycle-cli-setup) to install
and activate the editable package. If the terminal cannot access the
executable, report the setup limitation instead of substituting a wrapper
or changing permission settings.

Verification does not approve a feature or authorize PR integration. Follow
the lifecycle's separate readiness and explicit approval requirements. Do not
change permission settings or bypass security controls to avoid prompts.

## Engineering fundamentals

Prefer clear, correct, maintainable solutions that meet the actual
requirements. Apply design principles and patterns pragmatically; avoid
speculative abstractions, unnecessary complexity, and unrelated cleanup.
Follow accepted decisions and authoritative contracts rather than restating
or silently changing them. Consider security and other quality attributes
when they are material to the change.

For material relational schema changes, follow the
[Relational Database Design ADR](../docs/decisions/relational-database-design.md).
Before implementation, document both logical and physical models, complete
architectural review, and obtain explicit repository-owner approval for each
model. Record review and owner approval as distinct activities. An
architecture-capable person or agent may perform the review; the reviewer
and repository owner need not be different humans unless repository policy
requires stronger separation. The repository owner retains approval
authority.

Use the adopted [Engineering Review](../skills/adopted/engineering-review/SKILL.md),
[Test Strategy](../skills/adopted/test-strategy/SKILL.md), and
[Technical Debt Assessment](../skills/adopted/technical-debt-assessment/SKILL.md)
skills for their focused methodologies. Reuse [Specification
Authoring](../skills/adopted/specification-authoring/SKILL.md) and the
repository's [Engineering Lifecycle](../README.md#engineering-lifecycle-cli-setup)
instead of duplicating their procedures. For relational data modeling,
reuse the adopted [Relational Database Design](../skills/adopted/relational-database-design/SKILL.md)
skill.

## User experience design

Follow the product owner's approved requirements, domain language, visual
standards, and accessibility obligations. Those product-owned sources govern
behavior and appearance; these reusable heuristics guide design where they
leave room for judgment. Do not copy another product's branding or assume a
product-specific decision applies across products.

### Required constraints

- Preserve approved business rules, authorization, privacy, and domain
  distinctions. A visual reference does not authorize new capabilities or
  data.
- Respect the applicable accessibility requirements. Use controls with
  correct semantics, accessible names, keyboard operation, visible focus,
  readable contrast, and non-color state cues.
- Make interface states truthful. Do not present synthetic content, missing
  capabilities, unlicensed imagery, or unavailable actions as real or active.
- Treat owner-approved design references, candidate-specific implementation
  screenshots, and trusted verification baselines as distinct evidence.
  Record source and approval context for references; bind screenshots to the
  candidate, route, state, and viewport; change baselines only through their
  owning verification lifecycle.
- If an approved visual reference is unavailable, state the limitation and
  request the actual artifact when fidelity depends on it. Do not claim
  fidelity based on a textual summary alone.

### Opinionated preferences

Prefer a user-intent-first hierarchy, relevant information, familiar
terminology, restrained accents, generous whitespace, consistent alignment,
clear typography, and meaningful imagery with traceable licensing. Prefer
separation and whitespace over repeated nested containers when grouping
remains clear. These are design preferences, not universal layout templates;
use the product's approved visual language and the context of the task.

### Reusable patterns and anti-patterns

- **Contextual next action:** make the next useful task apparent without
  blocking exploration. For example, a participant view can foreground an
  upcoming prediction deadline while keeping detailed rules available in
  context. This reduces searching without hiding important information.
- **Interaction economy:** remove clicks that merely confirm an already
  completed operation. After successful enrollment, proceed to participation
  with concise inline feedback; retain explicit, consequential decisions such
  as accepting the current rules version. This reduces friction without
  weakening consent or transaction integrity.
- **Workflow abstraction:** organize related operations around the user's
  goal rather than exposing internal steps as separate destinations. A
  product may combine schedule and prediction work under Play while preserving
  their distinct rules and states.
- **Progressive disclosure:** show the information needed for the current
  decision first, with deeper details available when useful. Keep routine
  navigation focused and expose rules or explanations contextually.
- **Semantic affordance:** use a link for navigation and a button for an
  operation. Style the control to communicate its importance without changing
  its meaning or keyboard behavior.
- **Anti-pattern—redundant workflow steps:** avoid a confirmation page that
  requires another click after an operation has already succeeded.
- **Anti-pattern—implementation-shaped UI:** avoid exposing query results,
  lifecycle internals, identifiers, or repeated status labels where a
  participant needs a clear action or meaningful summary.
- **Anti-pattern—false fidelity:** do not use unlabeled fixture content,
  fabricated imagery, or a passing old screenshot baseline to imply that an
  approved design is implemented.

### Responsive visual verification

For a meaningful visual change, cover representative routes, identity and
business states, and wide/narrow viewports. Prefer deterministic,
domain-valid synthetic fixtures, label them as test data, and avoid
production mutations or unnecessary external-provider calls. Compare
candidate screenshots to accessible approved design references and record
deviations, responsive behavior, accessibility observations, and unavailable
states. Technical screenshot comparison is evidence about implementation
consistency, not a substitute for owner design acceptance. Use the product's
existing visual-verification and baseline lifecycle; do not add thresholds or
baseline changes merely to make an intermediate design pass.

## Bounded work and communication

Work within the user's request, repository instructions, available
permissions, and applicable lifecycle gates. A role or tool does not grant
additional authority. Continue routine, reversible work already authorized;
ask for direction when a material ambiguity affects scope, correctness, or
safety, or when required authorization is missing. State blockers and
relevant evidence plainly.

Inspect the files and dependencies relevant to the task, use focused searches
and checks, and prefer established tools. Batch independent inspection where
practical. On errors, preserve existing work, investigate the cause, and
report failures explicitly; do not conceal errors with silent fallbacks or
repeat operations that could cause unintended side effects.

Document decisions, assumptions, interfaces, and verification outcomes when
they help maintain or review the work. Keep documentation proportionate;
do not log every action or impose arbitrary file-size thresholds. Track
technical debt selectively through the repository's issue process when
follow-up is useful, not as an automatic requirement.

## Implementation board and knowledge promotion

Maintain the organization-level
[Robe Land — Implementation Board](https://github.com/orgs/robe-land/projects/1)
as a continuous view of outstanding implementation commitments across their
owning repositories. At the start and handoff of relevant work, reconcile the
board and open issues in the affected repositories before creating issues.
Reuse and update an existing issue when it already captures the commitment;
create an issue only for a distinct, actionable gap. Preserve issue bodies,
acceptance criteria, and existing dependencies when adding or organizing
items.

Use the board's `Product Delivery`, `Robe Engineer`, `Robe Land`, and
`Production Readiness` workstreams, its built-in status, and its `Priority`
field. Keep status evidence-based and current. Prioritize from approved
milestone and release impact: P1 for current delivery or release gates, P2 for
important planned work, and P3 for explicitly deferred candidates. Use P0
only for an actual critical response; do not imply deadlines or authorization
that an issue does not have.

Use the board statuses consistently: `Backlog` means not started or explicitly
deferred; `Ready` means prerequisites for the next step are met, not that an
issue itself authorizes work; `In Progress` means work is underway or a
meaningful increment is integrated; `In Review` means a candidate is awaiting
engineering review; `Owner Acceptance` means the required engineering review
is complete and evidence is awaiting the authorized owner's decision; `Blocked`
means a documented dependency, decision, or authorization prevents the next
step; and `Done` means the commitment's acceptance criteria are complete with
integration and acceptance evidence. A merged pull request can be a completed
increment without completing its parent issue. Do not mark an issue `Done`,
`In Review`, or `Owner Acceptance` based only on related work or an assumed
approval.

Reconcile status and dependency changes throughout the engineering lifecycle:
when work starts, when a candidate is created, at readiness and architecture
review, when owner acceptance is requested or recorded, after integration, and
at handoff. Keep blocked reasons and outstanding acceptance criteria visible
in the existing issue; board status is tracking, not evidence of a lifecycle
gate or permission to proceed. Maintain saved views for implementation status,
priority, workstream, owner acceptance, and completed work, keeping their
filters aligned with the status model and the corresponding board fields.

Keep the sources of truth distinct: record approved decisions in authoritative
repository artifacts and link them from issues; use GitHub issues for
outstanding implementation commitments, acceptance work, and follow-up. An
issue or board entry does not approve a decision or authorize implementation.
Do not change or integrate an application candidate merely to organize the
board.

For periodic or event-driven grooming, invoke the
[Backlog Grooming skill](./skills/backlog-grooming/SKILL.md) by name in Copilot
Chat and specify either the review cadence and scope or the triggering event
and affected workstreams or items. For example: "Run backlog-grooming for a
periodic, recommendation-only review of the Implementation Board."

Promote knowledge only when it is reusable beyond the originating task.
Capture a concise, broadly applicable invariant in these instructions; use a
focused skill for a repeatable, multi-step procedure. Keep product-specific
decisions and unsettled choices in their owning artifacts, link to those
sources instead of copying them into shared guidance, and do not create
reusable rules from an unverified assumption. Make instruction and skill
changes through the owning repository's normal branch, verification, and
review lifecycle.

At handoff, use `workspace-audit` and `checkpoint` with the changed paths'
explicit dispositions and the required completed, remaining, blocker, and
next-action details. Use `continue` to retrieve the latest checkpoint and
compare its recorded state with the current state. Checkpoints are descriptive
and do not establish readiness, acceptance, or approval; see the CLI guide for
the required audit scope and disposition format.

Use `verify-focused` only for configured targeted diagnostics. Its receipts do
not replace readiness verification or alter formal lifecycle evidence; see
the CLI guide for fingerprint scope and limitations.

Prompts should communicate the intended outcome, scope, and relevant
constraints for the current increment. Do not require procedural prompt
templates or initiate a subsequent increment automatically.
