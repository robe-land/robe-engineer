# ADR: Relational Database Design

- **Status:** Accepted
- **Date:** 2026-11-29

## Context

Robe Land repositories need a consistent way to design relational data
without coupling services to a shared schema or assuming that every
capability should use the same persistence technology. Existing decisions
already establish important boundaries:

- The Event Platform's [ADR-0001](https://github.com/robe-land/robe-platform-event/blob/develop/docs/decisions/0001-platform-and-deployment-strategy.md)
  selects PostgreSQL 17 locally and Cloud SQL for PostgreSQL in GCP as an
  initial platform direction, not a universal engine mandate.
- [ADR-0002](https://github.com/robe-land/robe-platform-event/blob/develop/docs/decisions/0002-messaging-and-reliability.md)
  defines semantic events independently from consumer storage and specifies
  local transactional behavior only for consumers that persist state
  transactionally.
- [ADR-0003](https://github.com/robe-land/robe-platform-event/blob/develop/docs/decisions/0003-persistence-independence.md)
  makes persistence mapping consumer-owned, allows shared physical database
  infrastructure without shared data ownership, and leaves each consumer's
  schema evolution to that consumer.
- The accepted [organizational architecture and repository taxonomy](organizational-architecture-and-repository-taxonomy.md)
  assigns each service its own internal state and data model. It does not
  require repository, process, or deployment boundaries to match.

These decisions do not define a reusable relational modeling workflow,
normalization default, model documentation set, or explicit design-approval
gate. The proposed ADR fills that engineering-guidance gap. It is not a
runtime persistence architecture and does not change the decisions above.

## Decision

### Scope and ownership

Apply this guidance when a capability chooses relational storage or makes a
material change to its relational schema. The owning service or consumer
remains accountable for its data meaning, schema, persistence code, access
boundary, and schema evolution. Shared database instances do not transfer
ownership or authorize one capability to write another capability's data.
Do not introduce a generic persistence service, common schema, cross-service
transaction, or database-per-service requirement through this guidance.

Keep the guidance engine-independent where practical. The physical model
must identify and account for the selected database engine and version for
final implementation approval; engine-specific features and operational
constraints belong there. This ADR does not promise that designs or code are
portable between engines.

### Model before material implementation

Document the model at the level needed to review the design:

1. A conceptual model of the domain boundary, concepts, ownership, and
   business relationships.
2. A logical model of entities, attributes, keys, relationships,
   cardinalities, integrity rules, and normalization.
3. A physical model for the target engine, including implementation-level
   types, constraints, indexes, transaction/concurrency behavior, access
   controls, and migration approach.

Before implementing a material schema change in persistence code, migrations,
infrastructure, or a database, complete an architectural review and obtain
explicit approval of both the logical and physical models from the repository
owner, who retains accountable approval authority. Architectural review and
owner approval are distinct activities and must be recorded separately. An
architecture-capable person or agent may perform the review; an agent's
review does not replace the repository owner's explicit approval. The review
and approval need not be performed by different humans unless the owning
repository's policies require it. Repositories may establish stronger
separation-of-duties requirements. The physical model must identify the
selected database engine and version for final implementation approval. An
engine-agnostic review while that choice is unresolved is preliminary and
does not satisfy the implementation gate; a later material engine choice or
change requires physical-model review and approval. Record the approved
model revisions, reviewer, repository owner, decisions, date, and any
conditions in the owning repository's review record or model documentation.
Reaffirm the approved logical model when a physical-only change is material.
Obtain security/privacy review when the change materially alters
sensitive-data handling, access boundaries, or retention obligations. A
prototype isolated from production data and workloads is not approval to
promote its schema.

Use the owning repository's documented review and approval practices where
they exist. Where no architecture reviewer is defined, the repository owner
may identify an architecture-capable person or agent, or conduct the review
if local policy permits. If architectural review cannot be completed, do not
implement the material schema change. This guidance does not create a
central architecture board or require different human reviewers and
approvers.

For this gate, a material schema change includes introducing or changing
persistent entities, attributes, keys, relationships, constraints, indexes,
data ownership/access boundaries, or retention/deletion behavior. A change
that affects the meaning or integrity of stored records is material even if
it is described as a small or additive migration.

### Relational modeling principles

- **Transactional OLTP default:** For transactional relational designs,
  target third normal form (3NF) as the default. Identify functional
  dependencies and avoid storing the same fact redundantly when that would
  create update, insertion, or deletion anomalies.
- **Justified alternatives:** Normalization is a default, not an absolute.
  Denormalization, materialized views, duplicated snapshots, or a different
  normal form may be used when a concrete integrity, latency, throughput,
  availability, or reporting requirement justifies the trade-off. State the
  consistency rule, authoritative copy, refresh/update behavior, and
  verification needed. Dimensional, temporal, graph-oriented, and other
  specialized models remain available when they fit the workload; do not
  force transactional 3NF onto a different problem.
- **Requirements and ownership:** Establish domain terminology, data
  ownership and sources of truth, lifecycle and state transitions, read/write
  workloads, transaction boundaries, data quality rules, and relevant
  privacy/security obligations before choosing tables.
- **Keys and relationships:** Evaluate business identifiers, natural keys,
  candidate keys, and surrogate keys. Choose primary and alternate keys
  deliberately; document uniqueness scope, mutability, null behavior, and
  external exposure. Model relationship meaning, cardinality and optionality,
  including identifying relationships and many-to-many associations.
- **Integrity:** Express row-level and cross-row invariants as database
  constraints when the engine can enforce them reliably and the owning
  design calls for it. Specify primary/unique/foreign keys, nullability,
  checks, referential actions, and required handling where a rule is enforced
  outside the database. Do not rely on application validation alone for
  invariants that concurrent writes could violate.
- **Types and physical structures:** Select types for the value's semantics,
  precision, range, units, and lifecycle, not convenience. Define
  representations for time zones, money/decimal values, identifiers,
  booleans, enumerations, and unbounded or sensitive content. Add indexes
  for evidenced query, uniqueness, or integrity needs; consider write cost,
  selectivity, ordering, and engine-specific behavior rather than indexing
  every field.
- **Transactions and concurrency:** Define atomic work boundaries and the
  required consistency guarantees. Evaluate isolation, competing writes,
  lost updates, duplicate submissions, idempotency, lock behavior, and retry
  safety against the actual engine and workload. Use consumer-local
  transactions where required by existing architecture; do not imply
  cross-service atomicity or distributed transactions.
- **Change detection and auditability:** Define which changes must be
  detected, attributed, retained, or reconstructed. Choose timestamps,
  version counters, audit history, immutable records, or change events only
  when the requirement calls for them. Distinguish operational metadata from
  domain history and state who can alter or read audit data.
- **Security and data lifecycle:** Classify and minimize stored data.
  Document authorization and ownership boundaries, sensitive fields,
  retention, correction/deletion, archival, and any legal or contractual
  requirements. Apply least privilege and avoid exposing sensitive data in
  logs, indexes, exports, or audit records without a justified control.
- **Scalability and migrations:** Use expected volume, growth, concurrency,
  availability, and query patterns to assess the design. Evaluate partitioning,
  sharding, specialized indexes, caches, and other advanced techniques only
  where evidence justifies them. Plan compatible schema changes, backfills,
  data validation, deployment ordering, rollback or forward recovery, and
  migration safety for the owning service's release model.

### Optional techniques

The design review must consider relevant integrity, workload, concurrency,
security, lifecycle, and migration consequences. It does not require every
optional mechanism. Techniques such as surrogate identifiers, soft deletes,
audit tables, temporal history, optimistic locking, partitioning,
denormalized projections, row-level security, and specialized indexes are
selected only when supported by requirements and engine capabilities.
Document material trade-offs and the chosen alternative; do not add a
mechanism merely because it appears in a checklist.

## Consequences

The shared workflow should make data ownership, integrity, and performance
trade-offs reviewable before schema decisions become expensive to change.
Three-normal-form transactional defaults reduce avoidable duplication while
explicitly permitting evidence-backed alternatives and specialized models.
Engine-independent principles can be reused across services, while the
physical model remains honest about target-specific semantics and limitations.

The approval gate adds design work before material schema implementation.
Keeping the artifacts proportionate to risk, and permitting existing
repository review mechanisms, avoids requiring a new modeling platform or a
uniform toolchain. The gate does not authorize implementation, select an
engine, or approve any particular service schema.

The owning service's schema migration process, deployment coordination,
backup/recovery operations, and runtime access policies remain governed by
its architecture and operational decisions. This proposal establishes no
database administration program.
