# Robe Land engineering ecosystem assessment

**Assessment date:** 2026-11-30  
**Status:** Point-in-time assessment; not an architectural decision or an approved implementation backlog.

## Executive assessment

The reviewed baseline is a coherent, deliberately scoped event-driven reference ecosystem. Its strongest engineering decisions are clear service-owned data boundaries, transaction-backed deduplication, least-privilege email persistence, bounded local tooling, and a lifecycle process that binds approval to a specific candidate. The main risks are not widespread design failures: they are a governance gap in the email-persistence repository, missing automated verification across the Gmail-to-persistence boundary, and production operations that the accepted architecture explicitly defers.

**Do not treat these repositories as a production-ready email platform.** That is consistent with the accepted local/reference scope, but production deployment needs explicit gates for identity, operations, data recovery, retention, and dead-letter handling.

## Scope and evidence

I used the committed integration-branch snapshots as the assessment baseline:

| Repository | Baseline |
|---|---|
| [`robe-engineer`](https://github.com/robe-land/robe-engineer/commit/9cad224) | `origin/develop` [`9cad224`](https://github.com/robe-land/robe-engineer/commit/9cad224) |
| [`robe-platform-event`](https://github.com/robe-land/robe-platform-event/commit/f02e071) | `origin/develop` [`f02e071`](https://github.com/robe-land/robe-platform-event/commit/f02e071) |
| [`robe-land/.github`](https://github.com/robe-land/.github/commit/85aead7) | `origin/main` [`85aead7`](https://github.com/robe-land/.github/commit/85aead7) |
| [`robe-svc-communication-email-gmail`](https://github.com/robe-land/robe-svc-communication-email-gmail/commit/a8e4df4) | `origin/develop` [`a8e4df4`](https://github.com/robe-land/robe-svc-communication-email-gmail/commit/a8e4df4) |
| [`robe-svc-communication-email-persistence`](https://github.com/robe-land/robe-svc-communication-email-persistence/commit/58eced3) | `origin/develop` [`58eced3`](https://github.com/robe-land/robe-svc-communication-email-persistence/commit/58eced3) |

The separate Gmail checkout contained uncommitted active work; I excluded it rather than treating it as integrated. This assessment therefore does **not** make claims about that unmerged work. Mailflow and Robecruit are described in the ecosystem overview but were not available as source checkouts, so they are not individually reviewed. The canonical overview itself describes them as partly implemented: [robe-land-ecosystem.md at the assessment baseline](https://github.com/robe-land/robe-engineer/blob/9cad224/docs/architecture/robe-land-ecosystem.md).

No files were changed, and I ran no local tests during the assessment. I checked repository artifacts and sampled remote CI and GitHub governance state; those observations are not a substitute for running the full suites or verifying every workflow.

## Prioritized findings

### P1 — Email-persistence integration branch lacks protection

**Evidence:** The persistence lifecycle config requires `Unit tests` but has no branch-protection mapping: [lifecycle.json at the assessment baseline](https://github.com/robe-land/robe-svc-communication-email-persistence/blob/58eced3/.github/lifecycle.json#L17). In the GitHub state inspected, `develop` also had no active ruleset or classic protection. This conflicts with the accepted branch-protection policy: [branch-protection-policy.md](https://github.com/robe-land/robe-engineer/blob/9cad224/docs/decisions/branch-protection-policy.md).

**Impact:** Changes may bypass required review or CI on the integration branch, weakening the gate on code that stores sensitive email data.

**Recommendation:** Apply protection consistent with the other reviewed repositories and make the lifecycle policy accurately describe and validate it.  
**Effort/dependencies:** Small, under a day; requires repository-admin access and agreement on required checks.

### P1 — Gmail producer-to-persistence behavior is not continuously verified

**Evidence:** Gmail and email-persistence CI each run unit tests only: [Gmail CI](https://github.com/robe-land/robe-svc-communication-email-gmail/blob/a8e4df4/.github/workflows/ci.yml#L22) and [persistence CI](https://github.com/robe-land/robe-svc-communication-email-persistence/blob/58eced3/.github/workflows/ci.yml#L22). The producer and consumer independently implement the v2 contract. The persistence repository has integration tests for transaction, conflict, ordering, and concurrency behavior, but they are not part of PR CI: [test_database.py](https://github.com/robe-land/robe-svc-communication-email-persistence/blob/58eced3/tests/integration/test_database.py).

A sampled merged persistence PR reported manual acceptance and isolated PostgreSQL integration checks, but those were not automated checks. That evidence is useful, but it does not prevent later producer/consumer drift.

**Impact:** A locally valid producer change could emit events that the consumer rejects or stores differently, without either repository’s normal CI detecting it.

**Recommendation:** Add an isolated CI path that validates a producer-generated v2 event through Pub/Sub emulation and PostgreSQL persistence. Also run the persistence integration tests against a fresh, isolated database in CI. Keep contract ownership clear; the goal is boundary verification, not a shared runtime dependency.  
**Effort/dependencies:** Medium, roughly 2–5 engineering days; requires coordination across both repositories and CI service setup.

### P2 — Event Platform item consumer performs synchronous database work on its async request path

**Evidence:** The Pub/Sub push handler is async, but calls `apply_event` directly: [consumer.py, push handler](https://github.com/robe-land/robe-platform-event/blob/f02e071/src/robe_event_platform/consumer.py#L53) and [consumer.py, database call](https://github.com/robe-land/robe-platform-event/blob/f02e071/src/robe_event_platform/consumer.py#L70). The audit consumer uses a threadpool for its synchronous database work, which is a useful existing pattern.

**Impact:** Under concurrent delivery or a slow database, synchronous work can block the item consumer’s event loop and delay unrelated requests and acknowledgements. This is a risk to validate, not evidence of a current production incident; the deployment is explicitly a local reference slice.

**Recommendation:** Offload the blocking call using the existing threadpool pattern, or adopt an async database interface. Set an explicit connection timeout and test behavior with a slow or unavailable database.  
**Effort/dependencies:** Medium, roughly 1–3 days; depends on choosing the intended concurrency model and adding a focused integration test.

### P2 — Production operations and recovery remain explicit pre-launch work

**Evidence:** Accepted decisions defer production hosting and identity, monitoring and alerting, dead-letter operations, backups, retention, and recovery guarantees. The persistence README warns against restoring a snapshot that could predate an erasure. The Gmail service provisions a dead-letter policy with five delivery attempts, but provisioning a dead-letter subscription alone does not provide operational triage or safe replay: [Gmail resource provisioning](https://github.com/robe-land/robe-svc-communication-email-gmail/blob/a8e4df4/src/robe_svc_communication_email_gmail/provision_resources.py#L14), [ADR-0001](https://github.com/robe-land/robe-platform-event/blob/f02e071/docs/decisions/0001-platform-and-deployment-strategy.md), [ADR-0002](https://github.com/robe-land/robe-platform-event/blob/f02e071/docs/decisions/0002-event-delivery-and-failure-model.md), and [persistence README](https://github.com/robe-land/robe-svc-communication-email-persistence/blob/58eced3/README.md).

**Impact:** Before production use, an operator needs to detect and diagnose unprocessed email events and recover data without violating erasure or retention requirements. Current accepted design does not establish those guarantees.

**Recommendation:** Treat this as a release gate, not a defect in the local reference implementation. Before deployment, approve the hosting and IAM model, secret handling, monitoring/alerting, DLQ ownership and replay procedure, retention/erasure policy, and backup/recovery design together.  
**Effort/dependencies:** Large, likely 1–3 weeks across repositories and infrastructure; depends on deployment target and data-owner/security decisions.

### P2 — Dependency and repository-security assurance is weaker than the data sensitivity warrants

**Evidence:** The Python application manifests use version ranges without a committed Python lockfile, so builds may resolve different permitted versions over time. In the GitHub repository-security state inspected, Dependabot security updates and secret scanning/push protection were disabled on the reviewed code repositories; vulnerability alerts were enabled only for the organization-config repository.

**Impact:** This is an assurance and reproducibility gap, not evidence of a known vulnerable dependency or leaked credential. It makes timely vulnerability response and repeatable application builds harder to demonstrate, especially for the Gmail OAuth and email-storage code.

**Recommendation:** Enable repository security features where available, establish a repeatable dependency-update process, and lock application build environments. Review container base images and action references as part of the same supply-chain policy.  
**Effort/dependencies:** Small to medium, roughly 1–3 days to establish the controls; requires repository-admin access and a decision on lockfile/update tooling.

### P3 — A valid event containing NUL text can fail at PostgreSQL persistence

**Evidence:** The persistence event parser validates that `body_text` is a string and enforces a UTF-8 byte limit, but does not reject embedded NUL: [events.py](https://github.com/robe-land/robe-svc-communication-email-persistence/blob/58eced3/src/robe_svc_communication_email_persistence/events.py#L204). The resulting value is written to PostgreSQL text columns in [database.py](https://github.com/robe-land/robe-svc-communication-email-persistence/blob/58eced3/src/robe_svc_communication_email_persistence/database.py#L254). PostgreSQL text cannot represent NUL; the worker nacks database failures: [worker.py](https://github.com/robe-land/robe-svc-communication-email-persistence/blob/58eced3/src/robe_svc_communication_email_persistence/worker.py#L76).

**Impact:** An event with such text can fail persistence and eventually reach the dead-letter path instead of being stored. The path is code-grounded; no test or live reproduction was run, and the practical frequency is unknown.

**Recommendation:** Decide whether the producer should sanitize NUL or the contract should reject it, then test that behavior explicitly. Ensure terminal invalid input is distinguishable from transient database failure in logs and DLQ handling.  
**Effort/dependencies:** Small, under a day; requires a producer/consumer contract decision.

### P3 — Published specification skill provenance does not match its catalog claim

**Evidence:** The catalog states the published specification-authoring skill and template match canonical files: [catalog.json](https://github.com/robe-land/.github/blob/85aead7/agents/catalog.json#L40). The published copy differs from the canonical source and includes a stale `robe-event-platform` repository name: [published skill](https://github.com/robe-land/.github/blob/85aead7/skills/specification-authoring/SKILL.md) and [canonical skill](https://github.com/robe-land/robe-engineer/blob/9cad224/skills/adopted/specification-authoring/SKILL.md). Publication CI validates JSON and diff whitespace, not resource-content equivalence: [verify.yml](https://github.com/robe-land/.github/blob/85aead7/.github/workflows/verify.yml#L20).

**Impact:** Consumers cannot rely on the catalog’s stated provenance to determine what was actually published; this weakens resource traceability.

**Recommendation:** Align the published copy with the canonical source or record the adaptation accurately, correct the repository reference, and add a content/provenance check appropriate to the intended publication process.  
**Effort/dependencies:** Small, under a day; depends on whether the copy is intended to be byte-identical or adapted.

### Low-priority residual lifecycle risk — Base can move between preflight and merge

The lifecycle integration rechecks the PR head, base, reviews, checks, and protection before merge, and binds merge to the candidate head. However, the accepted documentation recognizes that GitHub cannot atomically bind all preflight state to the merge. The sampled rulesets also had strict status-check policy disabled. This is a residual race, not evidence of an unsafe merge having occurred. Consider strict up-to-date checks or a merge queue if the workflow’s risk tolerance requires stronger base-state guarantees: [integration.py](https://github.com/robe-land/robe-engineer/blob/9cad224/src/eng_lifecycle/integration.py#L1147), [lifecycle-integration.md](https://github.com/robe-land/robe-engineer/blob/9cad224/docs/decisions/lifecycle-integration.md).

## Repository and ecosystem evaluation

### `robe-engineer`

The lifecycle design is unusually strong: approval is tied to candidate commit/tree, criteria, quality policy, review packet, and evidence; integration performs explicit preflight checks. The CLI uses list-form subprocess arguments, and tests exercise temporary Git repositories and a fake GitHub surface. The governance weakness identified above is repository-specific rather than a general failure of the lifecycle implementation.

### `robe-platform-event`

The event platform has sound ownership boundaries: per-consumer subscriptions, transactional deduplication, and consumer-owned persistence. The item and audit projections use separate schemas and roles, and the audit writer is append-only by grants. Its CI is the strongest of the reviewed service repositories: it runs unit/UI checks, migration verification, Pub/Sub/PostgreSQL integration, and end-to-end tests: [platform CI](https://github.com/robe-land/robe-platform-event/blob/f02e071/.github/workflows/ci.yml#L32).

Workbench is intentionally developer-only/local. Its bounded in-memory capture, constrained synthetic publishing, and benchmark limits are appropriate safeguards for that purpose. This should not be confused with production observability or a production event-management console.

### Gmail service

The committed baseline contains the v2 event producer and host-side OAuth CLI. The Gmail authorization path requests read-only scope and stores credentials through a keyring rather than a token file. Request/event sizes are bounded, and the handling of partial retrieval is represented separately from complete message content.

The main integration risk is not a weak event model; it is the absence of routine CI proving the real producer-to-consumer boundary. The local Gmail/Pub/Sub workflow is distinct from the unit-only repository CI.

### Email-persistence service

The persistence design is a notable strength. It uses PostgreSQL transactions, event-ID/hash conflict detection, deterministic freshness ordering, generation locks and tombstones, receipt foreign keys, and separate complete-content/latest-outcome projections. Column-scoped grants restrict the application role from reading email content; erasure behavior and snapshot-recovery limitations are documented: [initial migration](https://github.com/robe-land/robe-svc-communication-email-persistence/blob/58eced3/src/robe_svc_communication_email_persistence/migrations/001_initial.sql).

Its integration tests cover important relational invariants, including duplicates, conflicts, ordering, concurrency, and erasure. The key weakness is that these tests are not part of normal CI, compounded by the missing branch protection.

### `robe-land/.github`

Versioned resource publication and human review are intentional controls; native organization-agent discovery is explicitly deferred. The catalog mismatch above should be corrected so those controls provide reliable provenance. The publication workflow’s limited content verification is documented, so this is a traceability gap rather than an unexpected policy violation.

## Positive engineering decisions and accepted tradeoffs

- Event delivery is treated as **at least once**, with transactional deduplication rather than a fragile claim of exactly-once delivery.
- Consumers own their persistence; the platform avoids a shared cross-service write path.
- Email content is separated from retrieval outcome, and database grants reinforce privacy boundaries instead of relying only on application behavior.
- Workbench capture and synthetic operations are explicitly bounded and local; this is a reasonable tradeoff for a developer tool.
- Gmail’s limited read-only OAuth scope and separation of user credentials from service deployment are appropriate for the committed host-side workflow.
- Lifecycle approval and integration evidence are candidate-bound, and the implementation acknowledges GitHub’s residual race rather than claiming atomicity.
- Production deployment, identity, monitoring, recovery, and backup are explicitly deferred in the accepted architecture. They should remain release gates, not be mischaracterized as accidental omissions in a local reference system.

## Suggested implementation sequence

The sequence below records the assessment's recommendations only. It is not an approved backlog, implementation authorization, or a change to any architecture decision.

1. **Close the governance gap:** protect persistence `develop` and align lifecycle policy with actual rules.
2. **Prove the integrated data path:** run persistence relational tests in CI and add producer-to-emulator-to-PostgreSQL contract integration.
3. **Address reliability edges:** make item-consumer database work nonblocking, set timeouts, and decide/test NUL handling.
4. **Before production:** approve identity, monitoring, DLQ triage/replay, retention, erasure-safe recovery, and backup operations.
5. **Improve release assurance:** enable repository security controls and reproducible application dependency builds.
6. **Correct publication provenance:** resolve the specification-skill mismatch and consider automated content checks.

This assessment is based on committed snapshots and sampled external CI/governance evidence. No local test results are claimed.
