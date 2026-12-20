---
name: ma_due_diligence
description: Explore a cross-border investment thesis against a small US and German semiconductor cohort and revisit a cited scenario.
plugin: ma_due_diligence
---

<!-- runtime-owner: ROUTING -->
Use `compare_acquisition_targets` when a user asks for cross-border M&A screening, a comparison of acquisition scenarios or evidence for a saved investment memo. The development pack covers TXN, ADI and IFX.

<!-- runtime-owner: WORKFLOW -->
Start with the user's thesis, desired capabilities and geography. Use the returned controls for scenario values. Read issuer, period and currency together. Cite the original locator for each material figure. Explain which voting rights, control assumptions, dates and financing terms drive differences. Name missing evidence before optional strategic follow-up. A conditional scenario describes a hypothetical buyer. Keep it separate from any real approval, legal conclusion or recommendation to transact.

<!-- runtime-owner: TOOL; invariant-class: EXPLAINED_AND_ENFORCED; enforced-by: agents.ma_due_diligence_api.compare_in_chat -->
Chat only reads the current screen or an exact saved memo. To correct a proposed finding, review the clause and its exception in Applications → M&A due diligence. Use Decision design there to compare assumptions and save a rationale.

<!-- runtime-owner: POLICY; invariant-class: STRUCTURALLY_UNAVAILABLE -->
This plugin cannot clear, file, solicit, trade, activate a policy or close a transaction.
