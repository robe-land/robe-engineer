---
name: relational-database-design
description: Use when designing or materially changing a relational data model; guide requirements, schema assessment, conceptual/logical/physical modeling, approval, implementation, and verification.
---

# Relational Database Design

Use this skill when a capability is selecting relational persistence,
designing a relational schema, or making a material schema change. It provides
an engineering workflow; it does not select a shared runtime database,
database engine, migration tool, modeling tool, or data owner.

Follow the accepted [Relational Database Design ADR](https://github.com/robe-land/robe-engineer/blob/main/docs/decisions/relational-database-design.md),
the owning repository's instructions, and other applicable accepted
decisions. Reuse that repository's contracts, review mechanisms, and
migration practices. Keep service/consumer data ownership local to its
owning capability.

## Outcomes and boundaries

Produce, at a proportionate level of detail:

- requirements and existing-schema findings;
- a conceptual model;
- a normalized logical model, with any deviation explained;
- an engine-specific physical model when the engine is selected;
- explicit model approvals before material schema implementation; and
- implementation and verification evidence.

For transactional relational designs, use 3NF as the default. Specialized
dimensional, temporal, graph-oriented, denormalized, and other models remain
appropriate when requirements support them. Separate mandatory design
questions from optional mechanisms; do not turn this workflow into an
unnecessary catalog of database features.

## Workflow

### 1. Establish requirements and authority

Identify the user or system outcome, capability owner, data authority, scope,
and affected consumers. Read relevant accepted ADRs, repository instructions,
service contracts, existing data dictionaries, and migration practices.
Distinguish established decisions from proposals and unresolved choices.

Record the requirements that materially affect the model:

- business concepts, source of truth, data ownership, and domain vocabulary;
- reads, writes, query shapes, ordering, reporting, and workload criticality;
- expected volume, growth, concurrency, latency, availability, and consistency;
- business invariants, uniqueness scope, transaction boundaries, and
  duplicate/retry behavior;
- data classification, minimization, access, retention, correction, erasure,
  and audit obligations; and
- compatibility, deployment order, migration, and recovery constraints.

Do not infer a future requirement from a possible use case. Mark assumptions
and decisions needed before design approval.

### 2. Assess existing persistence

Inspect the owning repository's committed models, migrations, constraints,
indexes, queries, tests, and documentation. Identify:

- existing entities, names, keys, relationships, ownership boundaries, and
  data that already represents the same facts;
- schema history, deployed compatibility constraints, migration conventions,
  and backfill/recovery expectations;
- integrity rules enforced by the database versus application code;
- known query/write workloads, contention points, and observed data quality
  problems; and
- gaps between the documented design and actual schema.

Do not assume production access. Inspect live or shared environments only
when explicitly authorized and safe for the task; otherwise use repository
artifacts or an isolated representative environment. Report unknowns rather
than treating absence of evidence as evidence of absence.

### 3. Create the conceptual model

Describe the domain concepts and boundaries without committing to tables,
columns, database-specific types, or implementation techniques. Define each
concept, its owner/source of truth, lifecycle, and relevant business rules.
Show relationships with cardinality and optionality, and identify where data
crosses service or consumer ownership boundaries.

Validate terminology, scope, cardinality, lifecycle, and invariants with the
domain/data owner. Use the
[conceptual model template](./templates/conceptual-data-model.md) when
helpful.

### 4. Create and review the logical model

Translate the approved concepts into a logical relational model. Define
entities and attributes, their meaning and domains, nullability, candidate
keys, primary/alternate keys, foreign-key relationships, cardinality, and
referential rules.

Evaluate:

- business, natural, candidate, and surrogate key options, including
  uniqueness scope, mutability, and exposure;
- functional dependencies and the 3NF default for transactional models;
- duplication, update anomalies, and the authority and consistency behavior
  of any deliberate denormalization;
- primary, unique, foreign-key, check, and nullability constraints needed to
  protect invariants under concurrent writes; and
- change detection, historical requirements, ownership, and data lifecycle.

Keep logical meaning separate from engine-specific implementation. Record
justified exceptions and unresolved trade-offs. Use the
[logical ERD template](./templates/logical-erd.md) if it improves review.
Complete architectural review and obtain explicit repository-owner approval
of the logical model as distinct recorded activities before material schema
implementation. An architecture-capable person or agent may perform the
review; the repository owner retains approval authority. The reviewer and
owner need not be different humans unless repository policy requires it.
Repositories may require stronger separation of duties.

### 5. Create and review the physical model

Identify the target engine and version. If either is unresolved, document
preliminary options and assumptions, but do not treat an engine-agnostic
physical review as final approval for implementation. Final physical-model
approval requires the selected engine and version. Map logical concepts to
engine-specific schemas, tables, columns, types, constraints, indexes, and
supported features. Do not claim engine portability where semantics differ.

Evaluate:

- types for precision, range, units, time-zone semantics, encoding, and
  database-specific behavior;
- indexes against actual query, uniqueness, and referential-integrity
  requirements, including read/write trade-offs;
- transaction boundaries, isolation guarantees, concurrent update behavior,
  lock/contention risks, idempotency, and retry safety;
- data access controls, sensitive-data exposure, audit/change tracking,
  retention and deletion behavior;
- volume, growth, query plans, hot spots, and whether advanced scaling
  mechanisms are justified; and
- migration sequencing, compatibility, backfills, validation, deployment,
  rollback or forward recovery, and failure handling.

Treat partitioning, sharding, materialized views, soft deletes, audit tables,
specialized indexes, database-enforced row security, and denormalization as
optional techniques. Recommend them only when tied to an evidenced
requirement, and record trade-offs. Use the
[physical ERD template](./templates/physical-erd.md) and
[data dictionary](./templates/data-dictionary.md) as appropriate.

Complete architectural review and obtain explicit repository-owner approval
of the physical model as distinct recorded activities before material schema
implementation. Final approval requires the selected engine and version;
unresolved choices are preliminary only. Record the approved logical-model
revision as well; for a physical-only change, reaffirm that the logical model
is unchanged. Request security/privacy review when sensitive-data handling,
access boundaries, or retention obligations materially change.

### 6. Implement after approval

Only after the required logical and physical approvals, implement the
approved model using the owning repository's patterns and migration process.
Keep changes limited to the approved scope. A model change discovered during
implementation requires updating and re-approving the affected design before
proceeding with that material change.

Do not add a generic persistence layer, shared schema, cross-service write
path, or speculative abstraction as a side effect of modeling. Do not
generate or apply DDL outside the task's authorized implementation scope.

### 7. Verify and report

Select validation that directly demonstrates the relevant properties:

- migration applies safely from supported starting states and validates
  backfill or transformation results;
- database constraints reject invalid, duplicate, or orphaned records;
- transaction and concurrency tests cover relevant competing updates,
  retries, and idempotency;
- queries and indexes support required access patterns without unacceptable
  write or resource cost;
- authorization, data minimization, retention, and audit behavior match the
  approved design; and
- compatibility and rollback/forward-recovery expectations are checked.

Use isolated test data and environments; do not run destructive migrations
against shared or production systems without explicit authorization. Report
actual checks, failures, remaining unknowns, approved model revisions, and
any implementation deviation. Update the model documentation when the
approved design or implementation changes.

## Approval checklist

Before material schema implementation, confirm that:

- architectural review and explicit repository-owner approval are recorded
  as distinct activities; an architecture-capable person or agent may
  perform the review, and need not be a different human from the owner unless
  repository policy requires stronger separation;
- the conceptual scope and logical ERD are documented and explicitly
  approved;
- the physical ERD identifies the selected engine/version and is explicitly
  approved for implementation; unresolved engine choices are preliminary
  only and do not satisfy this gate;
- the logical and physical model revisions, approvers, date, decision, and
  conditions are recorded;
- security/privacy review is recorded when the change materially affects
  sensitive data, access, or retention; and
- migration and verification expectations are clear enough for the owning
  repository.

An unapproved prototype is not authority to promote a schema or migration.
