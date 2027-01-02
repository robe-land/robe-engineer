# Engineering observability and continuous improvement

Engineering observability supports evidence-informed improvement, not automatic
judgment of people, agents, or models. Begin with a decision and a comparable
outcome; preserve the smallest useful evidence with its provenance; state
coverage and uncertainty; investigate alternatives and confounders; review a
bounded change; and remeasure. Robe Engineer is a reference implementation,
not a provider-independent definition of the method.

Distinguish observations, derived measurements, inferences, and unavailable
information. A resource read does not prove application or conformance; an
invocation count does not prove effectiveness; elapsed time is not active
effort; correlation does not establish causation. Preserve requested selection
separately from observed models and do not treat provider-reported units as
currency or a reconciled bill.

Keep collection, normalization, correlation, persistence, analysis, and
execution controls distinct. Use existing evidence before adding instrumentation.
Record source identity, version, collection time, and known relationships;
mark missing, partial, ambiguous, or inferred relationships explicitly. Preserve
corrections rather than silently overwriting observations. Evaluate quality,
cost, productivity, and capability effectiveness only against suitable
outcomes and with stated limitations.

Engineering processes, governance controls, and abstractions are capabilities
to evaluate, not assumed benefits. When a decision warrants measurement,
consider their direct and coordination costs, effectiveness against the
intended risk or delivery outcome, friction imposed on engineers or native
platform use, and demonstrated value. Choose evidence appropriate to the
process: for example, recurring wait or rework, workarounds, support effort,
avoidable integration burden, defects prevented, or improved delivery
reliability. Do not treat activity counts, individual performance scores, or
process completion as proof of value. State attribution limits, use
before/after comparisons where meaningful, and revise or retire abstractions
whose costs or friction exceed their demonstrated benefit. This does not
mandate new telemetry, surveys, scorecards, or governance gates; collect only
the smallest authorized evidence needed for a concrete improvement decision.

Collect only authorized metadata. Exclude prompts, source contents, tool
arguments and outputs, credentials, and personal details by default. Even
identifiers, timestamps, and path hashes can be sensitive; apply access,
retention, backup, and deletion policies appropriate to the environment.
Observability must not change authorization, model selection, verification,
or delivery outcomes. Controls and automated interruption require separate
design and approval.
