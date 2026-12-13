---
name: backlog-grooming
description: Review the Robe Land Implementation Board periodically or after delivery events, reconcile evidence and dependencies, and recommend next work without silently changing owner decisions.
---

# Backlog Grooming

Use this skill for periodic or event-driven reviews of the
[Robe Land — Implementation Board](https://github.com/orgs/robe-land/projects/1).
The Project is the authoritative backlog; this skill produces a review, not a
parallel backlog or tracking document.

## Authority and scope

- Follow the board semantics, priority guidance, and lifecycle reconciliation
  in the repository's [Copilot instructions](../../copilot-instructions.md).
  This skill operationalizes that governance; it does not redefine it.
- Read the Project cards together with their source issues, relevant pull
  requests, dependencies, and available history. Preserve issue scope,
  acceptance criteria, and existing dependencies.
- For a periodic review, use the owner's stated cadence and requested scope. If
  no cadence is established, do not invent one. For an event-driven review,
  name the triggering event (for example, an acceptance decision, a resolved
  blocker, or an integrated change) and inspect the affected issues, their
  explicit dependencies and dependents, and the directly affected workstreams.
- Keep review findings in the response unless the owner explicitly requests a
  durable report. Do not create a parallel backlog, duplicate issue, artificial
  sprint, or speculative deadline.

## Review procedure

1. **Collect and reconcile the records.** From the repository root, run:

   ```sh
   eng-lifecycle project-reconcile --owner robe-land --number 1
   ```

   Use the command's complete, timestamped JSON snapshot as the source for
   Project items, linked issue metadata, single-select fields, and mechanical
   discrepancy candidates. If the command fails or `complete` is not `true`,
   report the collection failure and do not describe the snapshot as complete.
   Treat every discrepancy as a candidate for review, not as a correction or
   owner decision. The command does not determine whether an issue missing
   from the Project should have a card; it reports that missing-card coverage
   was not assessed because no issue-eligibility scope was supplied. Inspect
   issue details only when needed for the remaining review.
2. **Assess staleness.** Check the issue's last activity, explicit due dates or
   milestones, stated review cadence, current dependencies, and any superseding
   decisions. Age alone does not make a commitment stale. Where no agreed
   threshold or evidence establishes staleness, report a candidate for owner
   review rather than silently changing or closing it.
3. **Trace dependencies and readiness.** Use dependencies stated in issues or
   otherwise explicitly agreed; do not infer edges from related wording. Show
   unmet prerequisites, blocked reasons, cycles or conflicting sequencing, and
   whether the next step's prerequisites are met. A `Ready` status is not
   authorization to begin work. If a blocked reason is absent or ambiguous,
   identify that information gap rather than guessing.
4. **Review priority and balance.** Summarize status and priority across the
   relevant workstreams. Assess priority against approved milestone and release
   impact, and identify concentrations, sequencing risks, or deferred work.
   Counts describe the board; without capacity evidence they do not prove
   imbalance or justify reprioritization.
5. **Look for reuse.** Check existing issues, decisions, documentation, and
   skills before suggesting a new artifact. Link to the authoritative source
   and recommend reuse or an update when it already covers the need.
6. **Recommend next work.** Ground recommendations in current priority,
   readiness, dependencies, and evidence. Distinguish work that can proceed
   from work awaiting a blocker, decision, or owner acceptance. Do not add
   deadlines, sprint assignments, or priority changes by inference.

## Change boundary

Classify each proposed board correction before acting:

- **Evidence-supported administrative correction:** a narrow correction whose
  right value is unambiguous from the source record, such as fixing a broken
  issue link or reconciling a card with a completed, accepted source issue.
  Apply only when the request authorizes board updates; state the evidence and
  fields changed. When the request is recommendation-only, make no changes.
- **Owner decision:** any substantive change to priority, scope, workstream,
  milestone, dependency or sequencing, deadline, deferral, cancellation, or
  acceptance. Present the evidence, options, and consequences; do not apply it
  until the owner agrees. Do not add an extra approval step after that agreement.

When the evidence supports neither a correction nor a clear recommendation,
state what is unknown and what decision or information would resolve it. A
review does not itself authorize implementation or change the board's
authoritative status.

## Report

Include the review date, trigger or cadence, Project scope, and the snapshot's
as-of time. Present material findings with issue links and evidence, covering
reconciliation, staleness, dependencies and readiness, priority and
cross-workstream balance, and reuse. Distinguish tool-detected candidates
from findings that require judgment. Separate any authorized administrative
corrections from owner decisions requiring agreement, then list recommended
next work and unresolved evidence gaps. State explicitly when no changes were
made.
