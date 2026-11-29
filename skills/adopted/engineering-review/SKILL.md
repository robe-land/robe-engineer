---
name: engineering-review
description: Review engineering changes or designs for material, evidence-backed risks and actionable findings.
---

# Engineering Review

Review the requested change or design against its intended outcome, relevant
repository instructions, accepted architectural decisions, and available
implementation and test evidence.

Assess correctness and important edge cases, architectural alignment,
security, maintainability, and other quality attributes material to the
change, such as reliability, compatibility, performance, or operability.
Select the areas that matter; do not turn this into a universal checklist.

Report material findings first. For each finding, identify the affected
location, the condition that causes the issue, its likely impact, and an
actionable recommendation. Distinguish verified facts from uncertainty and
avoid unsupported or purely stylistic comments.

If the review identifies no material issues, explicitly say that there are no
findings. Do not invent findings to fill a report.
