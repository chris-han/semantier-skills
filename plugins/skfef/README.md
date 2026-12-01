# SKFEF — Knowledge Engineering / 知识工程

Semantier Knowledge Formation Evaluation Framework is an installable Hermes standalone plugin for managing reproducible, source-grounded knowledge formation evaluations. It provides a bundled SKILL and deterministic tools: preparation of the exact historical Tender v1 S0 prompt and retained-artifact fingerprint/representation inspection. It does not implement a second inference engine, scientific scorer or data store.

- **KEQ** extraction; **KBQ** building; **KVQ** preservation/evolution (P-TEXT, P-SEM, P-EPI); **KUQ** utilization.
- Controller and candidate sessions remain separate. Research corpus, evaluator references, scoring and experimental records are owned by `dlm-research`.
- Install through Semantier Market / Hermes plugin installation as `chris-han/semantier-skills/plugins/skfef` when the catalog release is published. Use the existing Knowledge Formation Agent for the measured native treatment. Windows native installation/real inference acceptance must be reported separately from portable tests.

Source: the Semantier SKFEF Tender v1 and preservation diagnostic research. Historical scores are not a legal qualification or generalized model ranking.

## Portable Tender Law benchmark

Use `skfef_dataset` to list the catalog, install `skfef-tender-law` version `1.0.0`, and replay its retained assessments offline. Installation verifies the archive size and SHA-256, verifies each member, and extracts into the active Hermes profile. Download the ZIP using the password-protected Feishu browser link, then pass the downloaded file to the installer. The catalog is in [datasets.json](datasets.json).

On a desktop with the plugin enabled, the Semantier CLI exposes the same operations without a model:

```text
hermes skfef list
hermes skfef install skfef-tender-law 1.0.0 --archive /path/to/skfef-tender-law-1.0.0.zip
hermes skfef replay skfef-tender-law 1.0.0
```

On the Windows acceptance MSIX, use `semantier-agent-acceptance.exe` in place of `hermes`.
