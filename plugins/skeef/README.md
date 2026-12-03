# SKEEF — Knowledge Engineering / 知识工程

Semantier Knowledge Engineering Evaluation Framework / 司序知识工程评价框架 is an installable Hermes standalone plugin for portfolio discovery, deterministic Tender preparation, artifact/output-custody inspection and supported retained-evidence replay. It does not implement a second inference engine, scientific scorer, evaluator authority or data store.

- **KEQ** extraction; **KBQ** building; **KVQ** preservation/evolution (P-TEXT, P-SEM, P-EPI); **KUQ** utilization.
- Controller and candidate sessions remain separate. The authoritative portfolio catalog, research corpus, evaluator references, scoring and experimental records are owned by `dlm-research`; `skeef_catalog.json` is its generated packaged projection.
- Install from source as `chris-han/semantier-skills/plugins/skeef`. This refactor is not a public Market publication or Windows release.

Source: the Semantier SKFEF Tender v1 and preservation diagnostic research. Historical scores are not a legal qualification or generalized model ranking.

## Portable Tender Law benchmark

Use `skeef_catalog` or `hermes skeef list` for the full portfolio. Use `skeef_dataset` to list package releases, install historical `skfef-tender-law` version `1.0.0`, and replay its retained assessments offline. Installation verifies the archive size and SHA-256, verifies each member, and extracts into the active Hermes profile without renaming the historical data root.

On a desktop with the plugin enabled, the Semantier CLI exposes the same operations without a model:

```text
hermes skeef list
hermes skeef show skfef-tender-law@1.0.0
hermes skeef install skfef-tender-law 1.0.0 --archive /path/to/skfef-tender-law-1.0.0.zip
hermes skeef replay skfef-tender-law 1.0.0
```

Legacy `hermes skfef list|install|replay` and `skfef_*` tools resolve to the same implementation for historical automation.
