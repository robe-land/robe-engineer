# Robe Land branch protection policy

**Status:** Accepted

## Context

Robe Land requires a common protection baseline for integration branches while
remaining on GitHub Free. Organization-level rulesets are not part of this
plan. Repository-level rulesets are available for public repositories, and
classic branch protection remains available for public repositories.

The engineering lifecycle has an explicit, candidate-bound user approval
mechanism and does not require an independent GitHub reviewer. GitHub
protection configuration is separate from that local approval evidence and
must be checked against the remote repository state.

## Decision

Apply repository-level protection to every existing `main`, `master`, and
`develop` branch in supported repositories:

1. Require changes through pull requests.
2. Block force pushes and branch deletion.
3. Require all pull request conversations to be resolved.
4. Require the existing CI checks applicable to that branch.
5. Require zero independent reviewer approvals.
6. Configure no ruleset bypass actors. Where classic branch protection is
   present, enforce its restrictions for administrators.

Use repository-level rulesets on supported public repositories. Retain
existing rulesets and classic protections; reconcile only settings that
conflict with this baseline. Keep unrelated checks, restrictions, review
dismissal settings, and other safeguards. Existing check contexts must be
preserved and reflected in each repository's lifecycle configuration.

The lifecycle configuration records all protected integration branches and
their applicable CI contexts in `branch_protection.branches`. The configured
base branch's contexts must equal `required_ci`. The lifecycle CLI verifies
effective active rulesets and classic protection before integration, and
rechecks immediately before merge. It does not configure GitHub settings.

Robe Land's private `quick-platypus-snore` repository is an explicit
exception: GitHub Free does not permit branch protection for private
repositories. The exception is not compliance and remains until the
organization's plan or repository visibility changes. Lifecycle users may
declare `branch_protection.exception` as `github-free-private`. For an
existing integration branch, the CLI honors it only after confirming the
repository is private and receiving GitHub's specific Free-plan restriction
response. If no integration branches exist, it confirms the repository is
private and reports a visible exception with no branches to protect.

The existing candidate-bound approval remains the single-developer approval
gate. This policy adds no independent review requirement, standardized CI
aggregation, new workflow, or GitHub-required lifecycle approval check.

## Consequences

- Repository administrators must apply and audit protections per repository;
  organization-wide rulesets are not available under the current plan.
- New and adopted repositories must declare their branch/check mapping and
  run `eng-lifecycle verify-protection` during onboarding.
- Missing, conflicting, bypassable, or unverifiable protection blocks
  lifecycle integration, except for the explicitly declared private-repository
  plan limitation.
- Robecruit's former `develop` one-review rule was reconciled to zero
  approvals. Existing CI requirements and all unrelated safeguards remain in
  force.
- A future change to GitHub plan, repository visibility, branch topology, or CI
  names requires updating this decision and the affected repository policy.
