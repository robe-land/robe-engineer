# Logical ERD: <capability or bounded context>

> Document relational meaning independently of a specific database engine.
> This is a logical model, not production DDL. Remove sections that do not
> apply and resolve placeholders before approval.

## Document control

| Field | Value |
| --- | --- |
| Owner / data authority | <team or role> |
| Status and revision | <draft / approved; revision> |
| Date | <YYYY-MM-DD> |
| Conceptual model revision | <link and revision> |
| Related contracts / decisions | <links> |
| Reviewers and approval record | <link or reference> |

## Scope and model

- **Data owner and boundary:** <service/consumer; ownership rules>
- **In scope / out of scope:** <boundary>
- **Transactional model default:** <3NF assessment; if deviating, explain>
- **Authoritative facts and external references:** <source-of-truth mapping>

### ER diagram

<Insert a logical ERD or link to a reviewed diagram. Show entities,
relationships, cardinality, and optionality. Do not include engine-specific
types or index syntax.>

## Entities and attributes

| Entity | Attribute | Definition / domain | Required? | Candidate key or uniqueness | Source / lifecycle notes |
| --- | --- | --- | --- | --- | --- |
| <entity> | <attribute> | <meaning and allowed values> | <yes/no/conditional> | <key or none> | <notes> |

## Keys and relationships

| Entity / relationship | Key or related entities | Business meaning | Scope, mutability, cardinality, optionality | Rule |
| --- | --- | --- | --- | --- |
| <item> | <natural/business/candidate/surrogate/FK> | <meaning> | <scope> | <uniqueness or referential behavior> |

Explain the selected primary key and any alternate keys. Record rejected
natural/business-key and surrogate-key options when the choice is material.

## Integrity and normalization

| Rule / dependency | Invariant protected | Logical enforcement | If not database-enforced, why and where |
| --- | --- | --- | --- |
| <rule> | <meaning> | <PK / UNIQUE / FK / CHECK / nullability / other> | <reason and enforcement> |

- **Functional dependencies considered:** <list or reference>
- **3NF assessment:** <why the transactional model meets or does not meet 3NF>
- **Deliberate redundancy or denormalization:** <authoritative copy,
  consistency/update behavior, justification; or “none”>
- **Change detection / history needs:** <required behavior; do not prescribe a
  technique without a requirement>

## Ownership, lifecycle, and security

- **Data owner and write authority:** <capability and boundary>
- **Cross-boundary references:** <semantic identifiers/contracts; no shared
  ownership implied>
- **Correction, deletion, retention, and historical obligations:** <rules>
- **Classification and access obligations:** <field or entity categories and
  required restrictions>

## Assumptions and unresolved issues

| Item | Impact on model | Owner | Resolution |
| --- | --- | --- | --- |
| <item> | <impact> | <owner> | <decision or milestone> |

## Logical-model approval

Record architectural review and repository-owner approval as distinct
activities. An architecture-capable person or agent may perform the review.
The reviewer and repository owner need not be different humans unless
repository policy requires it; the repository owner retains explicit
approval authority.

| Activity | Reviewer / approver (person or agent) | Model revision | Decision | Date | Conditions / evidence |
| --- | --- | --- | --- | --- | --- |
| Architectural review | <architecture-capable person or agent> | <revision> | <accepted / changes requested> | <date> | <details> |
| Repository-owner approval | <repository owner> | <revision> | <approved / changes requested> | <date> | <details> |
