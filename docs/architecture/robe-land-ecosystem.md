# Robe Land ecosystem architecture

This is the canonical conceptual overview of the Robe Land product ecosystem.
It places presentation, application, service, and platform capabilities in
logical layers; it does not prescribe repository, process, or deployment
boundaries.

![Robe Land ecosystem architecture](./robe-land-ecosystem.svg)

The editable [Mermaid source](./robe-land-ecosystem.mmd) is kept alongside the
rendered SVG. Colors follow the Robe Land brand assets: Mailflow is teal,
Robecruit indigo, shared capabilities slate, and Platform amber. Simple line
icons identify capability roles; explicit status labels prevent color from
being mistaken for implementation status.

See the [architecture collection](./README.md) for the event, email,
development, GCP-target, and engineering-enablement views.

## Relationships and boundaries

- Each product UI presents its corresponding application.
- Mailflow consumes shared communication capabilities.
- Robecruit consumes shared communication and job capabilities. It does not
  depend on the Mailflow application.
- Both service groups use shared Platform capabilities.
- Arrows express logical consumption, not a required network protocol,
  synchronous call, event flow, or deployment topology.
- The diagram's four layers are logical boundaries. A capability may share a
  repository, process, or deployment with another layer when that is the
  appropriate lifecycle; the overview does not authorize repository creation,
  splitting, renaming, or deployment separation.

## Implementation status

The diagram is a target-oriented conceptual view. Status below distinguishes
verified implementation from accepted direction and intended future work.
“Implemented” describes the evidence in the cited owner documentation; it
does not imply production deployment, complete integration, or a separately
deployed service. Capabilities without implementation evidence are not
asserted to be absent.

| Layer | Capability | Evidence and status |
| --- | --- | --- |
| Presentation | Mailflow UI — email management | Intended in this overview; a Mailflow UI implementation was not verified in the reviewed Mailflow architecture and README. |
| Presentation | Robecruit UI — job search management | Partly implemented: the React dashboard's Opportunities section uses the backend API; other metrics are example data and remaining navigation sections are not implemented. See the [frontend README](https://github.com/robe-land/robecruit/blob/develop/frontend/README.md). |
| Application | Mailflow — email rules, automation, and account configuration | Partly implemented: offline normalization, classification, policy and persistence components exist; Gmail workflows and persistence integration remain in progress. See [Mailflow architecture](https://github.com/robe-land/robe-app-mailflow/blob/develop/docs/architecture.md). |
| Application | Robecruit — job-search orchestration and candidate preferences | Partly implemented: the backend persists opportunities. Job-search orchestration and candidate preferences were not verified in the reviewed [backend README](https://github.com/robe-land/robecruit/blob/develop/backend/README.md). |
| Service | Shared communication — Gmail, Outlook, iCloud, email persistence, classification, and tagging | Partly implemented across existing owners, not as one verified shared service group: the Gmail service currently uses synthetic fixtures and does not include live Gmail access, persistence, or tagging; Mailflow has offline processing and application persistence components. Outlook and iCloud integrations and a shared extraction of these capabilities are intended, not established here. See the [Gmail service README](https://github.com/robe-land/robe-svc-communication-email-gmail/blob/develop/README.md), [Mailflow architecture](https://github.com/robe-land/robe-app-mailflow/blob/develop/docs/architecture.md), and [Mailflow ADR-0003](https://github.com/robe-land/robe-app-mailflow/blob/develop/docs/adr/0003-processing-and-policy-boundaries.md). |
| Service | Job services — job-board ingestion, matching, persistence, and opportunity analysis | Partly implemented within the Robecruit backend: opportunity persistence is documented. Separate reusable job services, job-board ingestion, matching, and opportunity analysis are intended; no separate service implementation was verified. |
| Platform | Shared messaging, observability, scheduling, and infrastructure | Partly implemented: the Event Platform documents a local Pub/Sub and PostgreSQL reference slice, with optional tracing. Scheduling and broader shared infrastructure capabilities are intended or not verified in this overview. See the [Event Platform README](https://github.com/robe-land/robe-platform-event/blob/develop/README.md). |

These implementation notes are a point-in-time summary, not new service
contracts or a replacement for the owning repositories' status documents.
Recheck those documents before treating a capability as implemented.

## Existing decisions

This overview illustrates the accepted
[organizational architecture and repository taxonomy](../decisions/organizational-architecture-and-repository-taxonomy.md);
the taxonomy remains authoritative for logical ownership and naming.
Mailflow's accepted [processing and policy boundaries](https://github.com/robe-land/robe-app-mailflow/blob/develop/docs/adr/0003-processing-and-policy-boundaries.md)
require any future Robecruit consumption to use explicit versioned contracts
and validated preferences, and do not establish a current integration.
Mailflow's [versioned classification, tagging, policy, and evaluation history
decision](https://github.com/robe-land/robe-app-mailflow/blob/develop/docs/adr/0004-versioned-classification-tagging-and-policy.md)
continues to govern those Mailflow responsibilities. Neither ADR is changed
or superseded by this diagram.
