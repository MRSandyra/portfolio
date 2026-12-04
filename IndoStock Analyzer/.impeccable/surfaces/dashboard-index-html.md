---
version: 1
slug: "dashboard-index-html"
primary_target: "dashboard/index.html"
related_targets: ["dashboard/styles.css","dashboard/app.js"]
---

# Dashboard report viewer

Mode: Operate

Primary target: `dashboard/index.html`

Audience: the project owner reviewing Indonesian equities personally, with portfolio reviewers as a secondary audience.

Job: import an IndoStock Analyzer JSON report, compare ticker indicators, inspect component coverage and failures, and trace the selected result back to sources.

Primary action: select a ticker and inspect its evidence. Secondary action: import a report JSON. The interface must keep sample data explicitly labeled, preserve partial and unavailable states, and never imply an investment recommendation.

## Direction contract

THESIS: Decision Wayfinding turns analysis into a clear route through evidence. It refuses the default dashboard stack of interchangeable KPI cards above a generic chart; ticker comparison leads and every next inspection step is signed.

OWN-WORLD: Schiphol yellow owns the orientation band and active route, sign black owns navigation and the selected record, cool gray holds working data, and white carries pictograms. Humanist sans, monumental ticker codes, edge-locked arrows, square black icon plates, thin frames, and direct state labels form the vocabulary.

STORY: The user enters a report, sees its status and limitations, narrows the ticker list, selects a destination, then follows Sentiment, Fundamental, and Technical checkpoints into source detail. Portfolio viewers can understand the mechanism without fabricated performance claims.

FIRST VIEWPORT: A black top bar names the product and exposes report import. A full-width yellow report band states the active dataset and failures. Below it, filters occupy a narrow left column, a dense sortable ticker table leads the center, and a black selected-ticker panel anchors the right with a monumental code, score, and three evidence checkpoints. Selecting a row triggers a split-flap-like message swap in the yellow band and detail panel.

FORM: Assigned challenger `wayfinding-cartography-signage-terminal-yellow-wayfinding`, translated to a conventional responsive web dashboard shell. seed:bdc2e71794e5bcd6

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
