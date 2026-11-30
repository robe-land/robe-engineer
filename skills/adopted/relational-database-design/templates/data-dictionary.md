# Data Dictionary: <capability or bounded context>

> Define terms and stored attributes so their meaning, ownership, validation,
> and handling are unambiguous. Link to the approved logical and physical
> models; this dictionary does not replace either model.

## Document control

| Field | Value |
| --- | --- |
| Owner / data authority | <team or role> |
| Status and revision | <draft / approved; revision> |
| Date | <YYYY-MM-DD> |
| Logical model revision | <link and revision> |
| Physical model revision | <link and revision, if selected> |

## Entity definitions

| Logical entity | Physical table (if known) | Definition | Owner / source of truth | Lifecycle |
| --- | --- | --- | --- | --- |
| <name> | <schema.table or TBD> | <business meaning and scope> | <owner> | <creation/change/end> |

## Attribute definitions

| Entity | Attribute | Definition | Logical domain / unit | Physical type | Nullable / default | Key / relationship | Classification | Source / derivation | Retention / deletion |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| <entity> | <attribute> | <meaning; distinguish from similar terms> | <domain and units> | <engine type or TBD> | <rule> | <PK/FK/unique/none> | <classification> | <source or derivation> | <rule or N/A> |

## Controlled values and validation

| Attribute | Allowed values / format | Validation or integrity rule | Owner of change |
| --- | --- | --- | --- |
| <attribute> | <definition> | <constraint or validated location> | <owner> |

## Sensitive-data handling

| Data group / attribute | Why it is stored | Access boundary | Permitted exposure | Retention / deletion obligation |
| --- | --- | --- | --- | --- |
| <item> | <purpose> | <roles/capability> | <logs, exports, APIs; restrictions> | <rule> |

## Terminology and unresolved questions

| Term or question | Definition / impact | Owner | Resolution |
| --- | --- | --- | --- |
| <item> | <details> | <owner> | <decision or milestone> |
