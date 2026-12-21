# Milestone 14 — Simpler legal and objectives pages

Branch `gps/m14-simpler-registers` (from `gps/m13-hira-approved`). Frontend only: no change to data, rules or the API.

## Register pages

Both now follow the context and HIRA pages: one header (Import / export, Add …), tabs with counts, one line of status,
a short toolbar, then the workbook's columns only. Phones get cards instead of a sideways table.

- **Legal:** the search panel, status bar, six tiles, three of five drop-downs and the filter chips are gone. One line
  gives the open sheet's compliance figures (each filters the table). Toolbar: search, compliance status,
  applicability. Search now also works on renewals and decisions. Dots mark renewals expired or due and reviews due.
  With the AI on, "Ask AI" opens the question box.
- **Objectives:** year switch beside the title; the two panels are one line (document, revision, approval, score to
  date once scored). **Details** holds the quarterly weighted scores, evidence of approval, "Download <year> workbook"
  and "Start <next year>". Record approval / Close the year stay on the line. New search on every tab.
- Filters from Overview links (`?gap=1`, `?due=score`, `?overdue=1` …) still work and show as removable chips.
- The app's extra columns (named owner, last checked, figure source …) are on the entry pages, not in the tables.
  An overdue step is marked in its timing cell.

## Entry pages

Obligation, other requirement, renewal, decision, source and objective use one shared layout
(`context/components/EntryLayout.tsx`): header card, main column, side panel, history last, sticky save bar. Cancel now
discards unsaved legal edits. An objective's year review is left out while nothing in it is filled in.

Shared list parts are in `context/components/RegisterPage.tsx` (`RegisterTabs`, `RegisterToolbar`): use them for new registers.
