# EPIC-INTENT TEMPLATE
> One document, two homes. Paste this into the **Jira Epic description** (master) and keep a
> short mirror in the repo as `docs/intent.md` (summary + link to the Epic). Edit in full
> only in Jira. Delete the italic hints before publishing.

---

## 0. Header
| Field | Value |
|---|---|
| Epic key | ABC-100 |
| Epic title | _Outcome-oriented, e.g. "Cut artwork turnaround from 10 days to 3"_ |
| Product / solution | Atelier |
| Business owner | _name_ |
| Technical owner | _name_ |
| Status | Draft / Approved / In delivery / Done |
| Last reviewed | _YYYY-MM-DD_ |
| Related links | _design doc, repo, ADRs, process map_ |

## 1. Problem statement
_What hurts today, for whom, and what it costs (time, money, risk, rework). 3-5 sentences, facts over opinions._

## 2. Desired outcome
_What is true when this epic succeeds? Written as a result, not a feature list._

### Success metrics (KPIs)
| Metric | Baseline today | Target | How measured |
|---|---|---|---|
| Artwork cycle time | | | |
| First-pass approval rate | | | |
| Manual effort per artwork (hours) | | | |
| Agent quality score (eval set) | | | |

## 3. Users and stakeholders
| Persona / group | Needs from this solution | Role in approval |
|---|---|---|
| | | |

## 4. Scope
**In scope (this epic)**
-

**Out of scope (explicitly not now)**
-

**Phasing**
- Phase 1 (thin slice): _one artwork type, one market, happy path_
- Phase 2: _widen types / markets_
- Phase 3: _optimise, scale_

## 5. Constraints and guardrails
- **Regulatory / compliance:** _labeling, review and approval rules, audit trail_
- **Brand and content:** _approved content sources, brand rules_
- **Security and data:** _classification, PII, where data may live_
- **Technology:** _approved platforms, cloud, model access_
- **Budget / timeline:**

## 6. Human-in-the-loop
| Decision point | Who approves | What the agent must never do alone |
|---|---|---|
| | | |

## 7. Solution principles
_The architectural intent in 4-6 bullets. Detail belongs in `docs/architecture`._
- Contracts-first: Studio and Forge communicate only through versioned API schemas.
- Asynchronous, job-based generation with traceable state.
- Every agent decision is logged and auditable.
- Infrastructure is code, delivered with the feature.
- Quality is measured by evals before each release.

## 8. Assumptions, dependencies, risks
| Type | Description | Owner | Mitigation / status |
|---|---|---|---|
| Assumption | | | |
| Dependency | | | |
| Risk | | | |

## 9. Milestones
| Milestone | Target date | Exit criteria |
|---|---|---|
| Intent approved | | |
| Thin slice working end to end | | |
| Pilot with real users | | |
| Production release | | |

## 10. Child stories
_Link or list. Each story uses the story template and must trace to a section above._
- ABC-101 -
- ABC-102 -

## 11. Epic Definition of Ready
- [ ] Problem and outcome agreed with the business owner
- [ ] KPIs have baselines and targets
- [ ] Scope, out of scope and phase 1 are explicit
- [ ] Compliance and security constraints reviewed
- [ ] Human approval points defined
- [ ] First stories written and estimated

## 12. Epic Definition of Done
- [ ] KPI targets measured and met (or variance accepted)
- [ ] Production deployed, monitored and supported (runbook exists)
- [ ] Documentation and decisions up to date
- [ ] Lessons learned captured

## 13. Change log
| Date | Change | By |
|---|---|---|
| | | |

---

## Repo mirror: `docs/intent.md` (keep to about 15 lines)
```markdown
# Intent: Atelier
Master: Jira Epic ABC-100 (edit there; this file is a summary)
Outcome: <one sentence from section 2>
Phase 1 scope: <one line from section 4>
Key constraints: <3 bullets from section 5>
Human approval: <one line from section 6>
Principles: contracts-first, async jobs, auditable decisions, IaC with the feature, eval-gated releases
KPIs: <names and targets>
```
