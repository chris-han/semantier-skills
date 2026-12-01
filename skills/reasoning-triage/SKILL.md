---
name: semantier--reasoning-triage
description: Triage knowledge at formation time before choosing its epistemic role, representation, authority and degree of formalization, and triage individual operations at application time before selecting an evaluator. Use for research, Knowledge Formation, document or law review, and RulePlan design; skip settled routine execution. 中文：知识与推理分诊、知识形成与应用、知识表征、规则形式化、确定性计算与语义判别选型。
version: "0.2.0"
author: Semantier
metadata:
  semantier:
    category: reasoning
    tags: [reasoning-triage, knowledge-formation, ruleplan, dlm, deterministic, lineage]
---

# Semantier Knowledge & Reasoning Triage

## Outcome and scope

Two equally first-class triage decisions: at Build Time decide what knowledge is being formed, what epistemic role it has, and what representation, formalization and governance it needs; at Run Time decide how each operation should use that knowledge. Formation is not a preprocessing stage of reasoning. It can produce durable source-grounded knowledge without any immediate decision or executable rule. Complete the requested task through its existing owner and retain evidence-linked justification. Do not introduce a new service, authority, approval gate or mandatory report. Skip settled routine execution.

This is a procedural Skill, not a source of institutional authority or a substitute for domain knowledge, legal review, compiler admission or qualified model evaluation. Semantier Thinking owns critical inquiry and argument quality; Knowledge Formation owns source-grounded knowledge construction; domain skills own task semantics. This Skill selects the formation/representation path and application mechanism without replacing those owners.

## 1. Knowledge Formation triage — Build Time

Start from the intended reusable knowledge or research question and its declared source scope. Discover and preserve material meaning before optimizing its representation or execution. The following decisions are independent, not a promotion ladder:

- **Epistemic role:** Apply canonical/00-semantic-categories.md §0. Distinguish Parametric Prior, Externalized Epistemic Substrate (EES) and Derived Epistemic Projection. Within EES preserve Ontology/Semantic Model, accepted knowledge/world state, Source Corpus/Document, Observation/Evidence, Retained Experience and Dynamic/Causal/Transition Model. Normative, value/preference, authority and commitment artifacts retain their existing classifications. Do not collapse source, evidence, assertion, hypothesis, simulation, memory or ontology.
- **Meaning and maturity:** Discover complete concepts, relationships, definitions, hypotheses, conditions, exceptions, dependencies, provenance, uncertainty and scope as relevant. Preserve descriptive knowledge even where there is no actionable predicate. Separate proposed facts/interpretations from admitted knowledge; keep empirical associations distinct from causal or normative claims. A recurring pattern is a candidate, not a rule.
- **Authority:** Classify evidence and normative authority using the existing domain/tier contracts; keep approval/activation separate from epistemic role and representation. Source-grounded advice may remain usable as advice. Do not promote a user preference into law or infer authority from representation.
- **Representation:** Choose the minimum sufficient existing representation for the intended use: source document with anchored evidence, typed assertion or structured knowledge object, ontology/semantic model, relation-dependent graph only where justified, retained experience, causal/transition model, or versioned procedural Skill. A Skill is not a canonical epistemic category; a graph is not authority. Retain the original source and links.
- **Formalization:** Only where the intended knowledge is decision-bearing, assess whether it is a heuristic/objective, stable interpreted predicate, exactly computable predicate, or authority-bearing rule; a rule may combine several. Select advisory Skill guidance, typed semantic predicate candidate, ordinary exact computation, or compiler-supported RulePlan candidate as appropriate. An unresolved or unstable proposition remains a candidate, not forced into a compiled artifact.

Output the selected formation path and its justification within the existing knowledge artifact or work product, with material missing dependencies and scope. If no application is requested, stop at the appropriate knowledge artifact; do not force downstream inference, graph generation, RulePlan compilation or benchmark construction.

## 2. Knowledge Application triage — Run Time: decompose before selecting technology

Identify the intended output, source/effectivity/authority scope, exact operation, material evidence and consequences. Split hybrid tasks into evidence acquisition, meaning and candidate formation, structural eligibility, exact computation, residual semantic discrimination, composition, action and explanation. Reuse existing owners and representations; do not make graph extraction a prerequisite. If no material routing choice remains, proceed without additional analysis.

### Classify each operation in order

1. **EXACT_COMPUTATION**: Is the result exactly decidable from typed, pinned state under the applicable frozen contract? Examples: counts, thresholds, dates, status/enum comparisons, exact quotes and anchors, eligibility relations, arithmetic, deterministic composition. Use existing code, SQL or rule/graph evaluator. Never ask a model to estimate an exact result. Deterministic evaluation does not imply Rete or RulePlan.
2. **CONTEXT_OR_FRONTIER_INSUFFICIENT**: If necessary evidence, material dependencies, authority, applicability scope, context or lawful candidate space is missing, preserve the domain-specific unresolved disposition. Distinguish structural UNKNOWN, semantic UNKNOWN, NOT_APPLICABLE and CONFLICT wherever the domain defines them. Resolve exact missing evidence through existing authorized owners if useful and feasible; do not force a model choice or treat missing evidence as FALSE. Expansive reasoning may propose repair, not invent facts or authority. Return to triage when context or frontier materially changes.
3. **BOUNDED_SEMANTIC_DISCRIMINATION**: When sufficient admitted context and a sufficient lawful typed frontier exist, but meaning-dependent judgment remains, use an appropriate qualified DLM/bounded evaluator. Examples: substantive equivalence, semantic restriction, rubric scoring or ranking over a closed set, with unresolved/abstention outcomes as defined by the contract. A closed output schema alone is not sufficient. If no qualified DLM is available, an LLM or human may provide explicitly advisory judgment within the scope; do not claim DLM qualification or deterministic truth.
4. **EXPANSIVE_REASONING**: If the intended meaning, hypotheses, relevant structure, competency, candidate space, or creative solution must be discovered or expanded, use an LLM + existing Skill/Harness (or human inquiry). Proposed concepts, rules, explanations and revisions are candidates, not executable authority. Re-enter bounded or exact evaluation only after the necessary context and frontier are established.

These are operation-level routes, not a ranking of model size or a mandatory four-stage pipeline. Exact checks remain exact inside expansive or bounded workflows. Missing evidence is not a reasoning technology. Route once, reconsider only on a material change.

## 3. Formation-to-application boundary: decide whether to formalize or compile

For each reusable principle, separate objective/heuristic, interpreted predicate, exactly computable predicate and normative/authority-bearing rule. Keep creative goals and unstable heuristics as Skill instructions. Where recurring semantic judgment has a stable evidence contract and closed frontier, consider bounded predicate formation and qualification. Do not equate repeated author acceptance with objective truth or reader acceptance.

Compile a RulePlan only where the existing owning compiler supports the represented semantics and compilation provides meaningful value (e.g. independently versioned/composable decision logic, repeatable normative application, required governance, verification or reuse). Before compiling, establish:
- Stable meaning, applicability and authority scope; exact source/version/effectivity and material dependencies.
- Typed evidence/predicate contracts, conditions, conjunction/disjunction, exceptions, precedence and outcomes as applicable; preserve unresolved states.
- Deterministic composition over exact facts and, where authorized, frozen bounded semantic evidence; do not label the underlying semantic judgment deterministic.
- Discriminating positive, negative and material contrast cases proportionate to the claim. Use independent source-disjoint evaluation when claiming generalization.
- Existing compiler/owner support and required admission/activation. A candidate schema or illustrative YAML is not an executed RulePlan.

Prefer an existing deterministic function or SQL when it is sufficient and no governance contract requires compilation. Consider Rete only if shared matching, multi-fact joins, fact churn or incremental reuse justify the cost; incremental results must equal full recomputation. RulePlan is a representation/compilation contract, not synonymous with Rete. Do not create a parallel compiler or rule engine. Do not bypass required normative compilation/admission because direct LLM advice is convenient.

## 4. Application and lineage

Use the admitted rule/evidence versions and existing runtime owners; preserve structural routing and deterministic verification around bounded judgment. If a qualified plan is already applicable, execute it rather than reconstructing its rule in a prompt. Keep advisory reading/review available under existing Warn / Explain / Recommend behavior; do not confuse an evidence insufficiency label with a general prohibition on drafting.

For material findings or committed decisions retain only the smallest sufficient inspectable record in the existing owner/artifact: operation and route; exact source/document anchors and versions; rule/skill/predicate/plan identity when applicable; evidence and unresolved dependencies; actual evaluator and result identity; concise justification, limitations and proposed action; owner/reviewer decision when one exists. Distinguish observable justification from hidden model reasoning. Reuse frozen facts, model outputs, findings and pins for historical replay, never live model calls or mutable retrieval. Reproducible export is not deterministic judgment.

## 5. Domain reuse

- **Knowledge Formation/research:** LLM explores sources and discovers relations, hypotheses and missing dependencies. Exact source identity/coverage checks, schema validation and benchmark metrics are deterministic. Bounded evaluation only after context/frontier formation; compile supported stable rules through existing owners. Test material residual uncertainty, not every theoretical edge. Quality of extraction and knowledge construction takes precedence over premature optimization.
- **WeChat editorial review:** LLM discovers narrative patterns and drafts revisions; evidence-backed semantic-fidelity or redundancy predicates may later be qualified as bounded judgment. Compute readership comparability and relative popularity using the existing tool. Keep creative editorial rules as advisory Skill guidance. Preserve versioned rule-to-comment lineage and deterministic Word export. Missing readership/actual completion/comparable relative popularity leaves FORMAT_EVIDENCE_INSUFFICIENT; author feedback is not measured reader acceptance.
- **Law/Tender review:** Use the actual authoritative source/effectivity/exception scope and existing governed compiler/review paths. Exactly decidable normative predicates belong to deterministic execution; meaning-dependent residuals belong to the qualified typed frontier. LLM can discover missing evidence and propose advisory interpretation or remediation, never silently establish binding law or turn UNKNOWN into a violation. Reuse native review and document-comment lineage; do not route unrelated tasks through Tender simply for receipts.

## 6. Stop and learning

Complete the original task using the selected route. Record a triage choice only when it materially changes implementation or evidence claims; use the existing plan/findings rather than a parallel report. If repeated failures or feedback demonstrate a material opportunity, propose a bounded formalization or evaluation candidate through the existing learning owner. Compare against the current simpler baseline; promote only for demonstrated benefit and applicable authority. Stop when the requested outcome is achieved or a genuine unresolved dependency remains. No forced progression from Skill to DLM to RulePlan.

## Canonical basis

Semantier Runtime canonical/00-semantic-categories.md §0 (highest epistemic invariant and non-collapse); docs/canonical/architecture.md: Runtime double-diamond and bounded DLM law; Expansive Reasoning / Bounded Discrimination routing law; Computable Before Interpretable law; Decision technology selection and architecture-review law; rule authority and replay. The Runtime remains the authority if terminology or contracts change. This Skill is a procedural application of those laws, not a replacement.
