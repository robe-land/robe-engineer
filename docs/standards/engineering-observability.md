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

Collect only authorized metadata. Exclude prompts, source contents, tool
arguments and outputs, credentials, and personal details by default. Even
identifiers, timestamps, and path hashes can be sensitive; apply access,
retention, backup, and deletion policies appropriate to the environment.
Observability must not change authorization, model selection, verification,
or delivery outcomes. Controls and automated interruption require separate
design and approval.
