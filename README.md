# Semantier Skills

Standalone GitHub-backed plugin catalog for Semantier and Hermes installation flows.

Plugin authoring guidance lives in [docs/derived/semantier-marketplace-plugin-creation-guideline.md](../docs/derived/semantier-marketplace-plugin-creation-guideline.md).

## Included Packages

- `skillopt_sleep` — `chris-han/semantier-skills/plugins/skillopt_sleep`
- `business_answers` — `chris-han/semantier-skills/plugins/business_answers`
- `skeef` — `chris-han/semantier-skills/plugins/skeef` (historical `skfef` command/tool aliases retained)

- `feishu_meeting_coordinator`
- `weixin_pc` — `chris-han/semantier-skills/plugins/weixin_pc`
- `auto_resume_screening`
- `vc_github_opportunity_radar`
- `evidence_driven_opportunity_discovery`
- `tender_review_journey`
- `resilient_public_data_collection`

## Standalone Skill Packages

Each standalone package under `skills/**/` must keep a human-facing `README.md` next to the loader-facing `SKILL.md`. The README explains scope, entry points, tests, license/attribution and verified release status; the SKILL.md remains the concise agent execution contract.

- [Chinese AI product observation](skills/chinese-ai-observation/README.md) collects one answer and its visible citations through the managed Hermes Browser Tool. DEVELOPMENT source candidate.
- [Social media publishing](skills/social-media-publishing/README.md) prepares one exact, nonpublic document draft through the existing selected native Browser. DEVELOPMENT source candidate; full live draft UAT not yet qualified.
- [Semantier Visualization Design](skills/visualization-design/README.md) guides view selection, directed argument maps, analytical charts and Asimov workbench review. Local source candidate.
- [Semantier Critical Thinking](skills/semantier-thinking/README.md) — progressive inquiry, decision, writing, ethics and organizational reasoning.
- [Semantier Creative Thinking](skills/semantier-creative-thinking/README.md) — marketing creativity, value abstraction and audience experience mapping (source candidate; scientific creativity is out of scope).
- [Semantier Knowledge & Reasoning Triage](skills/reasoning-triage/README.md) — formation-time knowledge representation, authority and formalization selection; application-time evaluator selection (source candidate).
- [Threat Intelligence and CVE](skills/security/threat-intel-cve/README.md) — software vulnerability assessment (source candidate; licensing and official release qualification outstanding).

**Distribution boundary:** `marketplace/index.json` is the legacy plugin index, not the signed standalone-skill registry. The proposed Semantier Official endpoint is `https://assets.semantier.cn/skills/v1/catalog.json`; GitHub availability does not establish a signed production release or verified HTTPS endpoint.

## Agent Profile Distributions

- [Knowledge Formation Agent](profiles/knowledge-formation/README.md) — native Hermes profile distribution with GPT-6.2-Sol preference and the quality-first Knowledge Formation skill. [Download v0.1.1 native profile archive](releases/profiles/knowledge-formation/0.1.1/README.md) for Hermes Import profile, or install from a local source checkout. Profile-type Skill Market installation is not yet supported; this release is not a live marketplace listing.

## Plugin Layout

The Feishu meeting coordinator is distributed as one plugin package. The plugin
bundles its skill metadata and helper scripts so install/uninstall does not leave
behind a separate skill source tree.

```text
plugins/
└── feishu_meeting_coordinator/
    ├── SKILL.md
    ├── plugin.yaml
    ├── scripts/
    │   └── feishu_bot_api.py
    └── ...
```

## Install Identifiers

The current Feishu meeting coordinator plugin is installable from this repository with:

```text
chris-han/semantier-skills/plugins/feishu_meeting_coordinator
```

The auto resume screening plugin is installable from this repository with:

```text
chris-han/semantier-skills/plugins/auto_resume_screening
```

The GitHub opportunity radar plugin is installable from this repository with:

```text
chris-han/semantier-skills/plugins/vc_github_opportunity_radar
```

The Evidence-Driven Opportunity Discovery plugin is installable from this repository with:

```text
chris-han/semantier-skills/plugins/evidence_driven_opportunity_discovery
```

The M&A Due Diligence plugin uses the signed Semantier development host. Its
source package includes the bounded evidence pack and a read-side Chat tool.
The host's application installation supplies the renderer.

`chris-han/semantier-skills/plugins/ma_due_diligence`

The Tender Review Journey plugin is installable from this repository with:

```text
chris-han/semantier-skills/plugins/tender_review_journey
```

The Resilient Public Data Collection plugin is installable from this repository with:

```text
chris-han/semantier-skills/plugins/resilient_public_data_collection
```

`real_company_onboarding` is a built-in shared Semantier runtime plugin. Its
source is tracked in the Semantier runtime repository at
`src/plugins/real_company_onboarding`, installed by launcher bootstrap into the
shared runtime, and is not advertised as a marketplace-installable package.

`nihaixia` is a built-in shared Semantier runtime plugin. Its source is tracked
in the Semantier runtime repository at `src/plugins/nihaixia`, installed by
launcher bootstrap into the shared runtime, and is not advertised as a
marketplace-installable package.

`automate_excel` is a built-in Semantier runtime plugin. Its source remains at
`plugins/automate_excel`, but it is installed by launcher bootstrap and is not
advertised as a marketplace-installable package.

## Marketplace URL

The following URL is for an existing **GitHub source** integration, not the cryptographically verified Semantier Official standalone-skill source. The latter requires a signed catalog and independently qualified releases.

Use this repository URL directly in a GitHub-source marketplace URL setting:

```text
https://github.com/chris-han/semantier-skills
```

The workspace marketplace search treats that GitHub repo URL as a package catalog and searches both plugin packages and skill packages.

`semantica_knowledge_graph`
