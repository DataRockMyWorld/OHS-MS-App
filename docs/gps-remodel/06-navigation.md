# Navigation — grouped by work, in PDCA order

Branch `gps/nav-groups` (from `gps/m4-documents`).

## Decision

The sidebar is grouped **by the work people do**, in Plan–Do–Check–Act order. Each group heading shows the ISO 45001 clauses it mainly serves as a secondary hint.

Why not group by ISO clause:
- Clause groups would split connected work. A PI (hazard identification, 6.1.2) becomes an issue and then an action (10.2), and those would end up in different groups.
- Several clauses (5 Leadership, 7.2 Competence, 8 Operation) would have empty or near-empty groups.
- Staff don't navigate by clause number.

The auditor's clause view stays on the ISO 45001 reference page. Its module links are now derived from the navigation, so they stay accurate as modules ship. Members see a link only to modules they can open.

| Group | Clauses | Modules |
|---|---|---|
| (top) | | Overview |
| Report & respond | 8, 10 | Potential incidents, Issues, Incidents, Investigations, Actions |
| Plan | 4–6 | Context & interested parties (was "Planning"), HIRA, Legal & other requirements, Objectives |
| Support | 7 | Documents, Team (Training and PPE will join here) |
| Check & improve | 9–10 | Audits, Reports, PI league (Monthly reports will join here) |
| Reference | | ISO 45001 reference |

## Behaviour

- **Visibility:** members see only the items they can open, and a group with none is hidden. Staff, for example, have no Plan group. Permissions and routes are unchanged.
- **Collapsing:** groups collapse on click, and the choice is remembered on that browser. Opening a page expands its group.
- **Phone:** the menu drawer (More) uses the same groups. The bottom tab bar is unchanged.

## Checks

- Typecheck, lint and build are clean.
- In a headless browser, each profile saw the expected groups:
  - HSE: all four groups;
  - staff: Report & respond (without Issues), Support (Documents), Check & improve (PI league);
  - observer: as staff, plus Reports.
- A collapsed group stayed collapsed after a reload, and opened when navigating to HIRA. Page titles are unchanged.
- The phone drawer matched the desktop sidebar.
- ISO 6.1.2 links HIRA and Incidents for HSE, but only Incidents for staff.
- No console errors.
