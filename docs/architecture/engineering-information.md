# Engineering information architecture

## Status and authority

**Status:** Owner-established long-term direction, recorded in
[robe-land/robe-engineer#60](https://github.com/robe-land/robe-engineer/issues/60).
This document promotes that direction into versioned architecture
documentation. It does not select a storage technology, approve a data model,
authorize new evidence collection, or commit implementation or deployment.

Keep the following statuses distinct:

- Accepted decisions define current architectural constraints, including
  [lifecycle integration](../decisions/lifecycle-integration.md),
  [relational data design](../decisions/relational-database-design.md), and
  [shared-resource ownership and publication](../decisions/shared-resource-publication.md).
- Owner-established objectives in #60, [#61](https://github.com/robe-land/robe-engineer/issues/61),
  and [#62](https://github.com/robe-land/robe-engineer/issues/62) describe
  long-term direction; they do not amend those accepted decisions.
- A proposed capability or research hypothesis is not an accepted decision,
  verified finding, or authorization to implement.
- Each implementation increment requires its own scope, evidence, review,
  and explicit authorization under the owning repository's lifecycle.

Git remains authoritative for versioned engineering knowledge, configuration,
and accepted decisions. GitHub remains authoritative for operational issue,
review, check, and integration state. Derived analytical views or generated
documentation do not replace their sources of truth or confer approval.
Information and persistence remain owned by the repository, service, or
consumer responsible for their meaning; this architecture establishes no
shared schema, universal store, process, repository, or deployment.

## Owner-established direction

Progressively improve durable, structured information for ideation, decisions,
lifecycle events, execution evidence, knowledge consumption, verification,
owner interactions, and continuous improvement. Prefer source-backed,
queryable information over fragmented, untracked persistence where a
demonstrated need justifies it.

Collect only authorized information for an appropriate purpose. Future
analytical usefulness alone does not justify capturing sensitive content.
Where preserving source-native evidence is not authorized or feasible, retain
only permitted metadata or references, the reason for omission, and known
coverage gaps. Keep source identity and version, collection and source times,
relevant actors, and correlation metadata distinguishable. Represent unknown,
partial, inferred, and unverified relationships honestly.

Use Bronze, Silver, and Gold as logical responsibilities, not mandatory
physical stages:

- **Bronze** preserves authorized source-native evidence, or a faithful
  representation, with provenance and relevant corrections or collection
  gaps. Raw evidence is not unrestricted evidence.
- **Silver** progressively normalizes, deduplicates, and correlates
  information while retaining lineage and uncertainty back to its sources.
- **Gold** provides purpose-specific, interpretable measures and views with
  definitions, lineage, coverage, and limitations.

Keep collection, transport, persistence, transformation, and consumption
responsibilities distinct. Favor economical local-first persistence; selective
synchronization, cloud storage, backup, and retention require demonstrated
need and separate authorization. A request/retry queue may coordinate
collection or transport without being the Bronze store, system of record, or
analytical database.

## Privacy, integrity, and lifecycle boundaries

Apply authorization, purpose limitation, minimization, classification, access
boundaries, retention, correction, and deletion from the outset. Address
derived copies and backups, and revalidate consent when applicable. Unknown
future utility does not override sensitive-payload exclusions.

The integrated [Engineering Observability standard](../standards/engineering-observability.md)
excludes prompts, source contents, tool arguments and outputs, credentials,
and personal details by default. This broader information direction does not
change that collection boundary or expand the separately authorized
observability increment tracked by #58. The completed #58 increment provides
bounded evidence preservation; it does not establish complete source
coverage, a general analytics platform, or a replacement for operational
source systems.

Any future design should address source and schema evolution, idempotency,
replay, portability and export, durability, integrity, partial failure and
loss, backup and restoration testing, and operating cost in proportion to its
actual use cases. Do not equate collection with completeness, a knowledge
read with application, or correlation with causation.

## Alternatives to investigate, not selections

The following are candidate roles for future discovery, not technology
decisions or empirical findings. Evaluate them against inventoried sources,
authorized use cases, workload, privacy, recovery, portability, and cost
before selecting any implementation.

| Candidate | Possible fit | Questions and trade-offs to validate |
| --- | --- | --- |
| Append-only files or JSONL | Simple local capture and export | Querying, concurrent writers, correction, and recovery limits |
| SQLite | Local transactional queries and structured evolution | Writer concurrency, migration, and operational ownership |
| Separate payload storage or references | Source fidelity with distinct access boundaries | Retention, deletion, reference durability, and lifecycle complexity |
| Parquet | Portable analytical exports | Batch-oriented analysis rather than transactional queueing |
| DuckDB | Local analytical exploration | Operational fit and concurrent access; not a transactional queue |
| PostgreSQL or managed storage | Shared access where a demonstrated need exists | Additional infrastructure, cost, security, synchronization, and authorization |

No option is approved by appearing in this list. The file-backed durable
request/retry queue in #58 remains a collection/transport mechanism unless a
separately reviewed design establishes another role. Its private request data,
retry, authorization, idempotency, loss, and recovery semantics require
evaluation before any future integration; no replacement is implied.

## Incremental discovery and authorization

1. Inventory representative authorized sources, owners, source-of-truth
   status, sensitivity, collection permissions, existing evidence, and gaps.
   Identify concrete analytical and operational use cases without requiring
   every future question to be known in advance.
2. Compare proportionate alternatives against those sources and needs.
   Record evidence, trade-offs, uncertainty, lifecycle gaps, and queue-versus-
   persistence boundaries without selecting technology prematurely.
3. Define only the contracts required by a bounded use case: source identity
   and version, event and collection time, permitted payload or reference,
   lineage, correlations and uncertainty, ownership, idempotency, evolution,
   retention, access, recovery, and synchronization.
4. Propose a thin, independently reviewable increment with measurable
   verification and explicit authorization. For material relational models,
   follow the accepted relational-design ADR, including separate logical and
   physical model review and owner approval. Obtain security/privacy review
   when data handling or access boundaries materially change.

Related direction is maintained in #61 for continuous, audience-oriented
documentation and #62 for selectively invoked professional perspectives and
progressive automation. They may consume approved sources but do not replace
source ownership, this information architecture, or its authorization gates.
Issue [#31](https://github.com/robe-land/robe-engineer/issues/31) remains the
evidence-led governance assessment; [#43](https://github.com/robe-land/robe-engineer/issues/43)
owns dated board snapshots; and [#45](https://github.com/robe-land/robe-engineer/issues/45)
owns lifecycle issue, pull request, and board reconciliation. Do not duplicate
or expand their commitments here.
