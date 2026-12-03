# Jira User Story Template

Copy the sections below into the story's Description field. Delete the hints in italics.

---

## User story
**As a** <role / persona>,
**I want** <capability>,
**so that** <business value / outcome>.

## Context
_Why now? Link the epic, related stories, design docs, or source documents._

## Acceptance criteria
_Each criterion must be testable. Use Given / When / Then._

1. **Given** <starting state> **When** <action> **Then** <observable result>
2. **Given** ... **When** ... **Then** ...
3. **Given** <error or edge case> **When** ... **Then** ...

## Scope
**In scope:**
-

**Out of scope:**
-

## Non-functional requirements
_Delete what does not apply._
- Security / compliance (data classification, PII, access):
- Performance / volume:
- Availability / error handling:
- Auditability / logging:

## Dependencies and assumptions
-

## Agent / automation specifics
_Only for agentic or automation stories._
- Inputs and outputs:
- Tools / systems the agent may use:
- Human-in-the-loop points (what needs approval):
- Confidence thresholds and escalation path:
- Eval set / how accuracy is measured:

## Definition of Ready (check before moving to Approved)
- [ ] Business value is clear
- [ ] Acceptance criteria are testable and agreed with the product owner
- [ ] Dependencies identified
- [ ] Estimated by the team
- [ ] Small enough for one sprint

## Definition of Done
- [ ] All acceptance criteria pass
- [ ] Automated tests written and passing
- [ ] Code reviewed and merged
- [ ] Documentation / README updated
- [ ] Deployed to staging and demoed to the product owner

---

## Suggested Jira fields
| Field | Value |
|---|---|
| Issue type | Story |
| Summary | Verb-first, under 80 characters, e.g. "Extract invoice fields from PDFs" |
| Labels | e.g. `agentic`, `bedrock` |
| Story points | Team estimate |
| Epic link | Parent epic |
| Status flow | Backlog > Ready for Dev (Approved) > In Progress > In Review > Done |
