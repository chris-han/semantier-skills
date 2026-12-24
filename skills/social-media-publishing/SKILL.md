---
name: semantier--social-media-publishing
description: Prepare a user-authorized Word article as one nonpublic, verified draft in the selected social publishing account; compare the exact artifact and reopened draft. Never publish or send.
version: "0.1.1"
metadata:
  hermes:
    tags: [publishing, evidence, browser]
    category: productivity
---

# Social media draft preparation

Use only when the user wants a specific document prepared for a selected publishing account. A channel recipe supplies the site-specific procedure. The user remains the publication decision-maker. Only the WeChat Official Account draft recipe is contemplated here; no publication, scheduling, group-send, account switching or login automation.

## Bind one request

- Resolve the exact existing signed session, workspace/project, artifact reference, revision, hash, byte length and authorized destination through the existing owners. The user's confirmed account name is not proof that an arbitrary browser page is that account.
- Use the currently selected eligible Embedded Browser guest, with its native target/session/profile lease. Inspect the actual page and existing draft listing independently. Stop on an unbound target or competing write. Do not use a separate browser, copy login state, select an arbitrary filesystem path or infer permission from a website.
- Use reviewed channel instructions in [README.md](README.md). The draft_contract.py module expresses pure equality, next-step and readback checks for owner-attested inputs. It cannot authenticate input, reserve execution, transmit a file or establish success on its own.

## Prepare, reserve, verify

Before any external effect, verify the installed signed native tool path actually offers all of the following operations under its current authorized owner. A source/component test is not sufficient. Reconcile the current native account's independent listing read-only by the exact approved article title before opening a new editor. A matching draft, competing editor, missing scope or unknown provenance means stop/reconcile; do not create another.

1. Use `drive_preview: pin_word` read-only with `word_source`: the user-confirmed target account, project-relative .docx path, exact approved SHA-256 and byte length. Retain the returned `word_input` unchanged. Never invent artifact/task revisions, use native absolute paths, or derive authorization from the model.
2. Only with the full qualified signed path and exact fresh target selected, use `import_word` with that pin. Follow the existing one-shot native approval for the exact import (once or deny); no generic selector, click, paste, external browser, or file path. A delivered input or auto-populated composer is not a saved draft.
3. Run `verify_word_preview` with the same pin. It must compare the actual title, complete normalized body, headings, table, and essential images with the source. If anything is unsupported, ambiguous or lost, stop before save. Require the actual verified same-account editor and separate one-shot authorization/reservation, then `save_word_draft` at most once. Never publish, group-send or schedule.
4. Whether save reports success or its outcome is uncertain, use only read-only reconciliation: `open_word_draft_listing` (a visible same-account native link), `observe_word_draft_listing` (one uniquely matching durable draft), `open_verified_word_draft` (the exact observed native link), and `verify_word_draft_readback` (cold original-versus-draft comparison). Each uses that same `word_input`. Do not fabricate links, identities or receipt evidence. If the exact link/list is missing or ambiguous, return SAVE_UNKNOWN/PARTIAL; no second dispatch, new attempt, or manual fallback.

Return the actual scoped durable draft identity, verified article title/revision and readback witness only if observed. Retain sensitive URLs and account evidence only inside the authorized evidence boundary. Publication remains a human decision outside this Skill.

## Capability availability

A development source recipe is not a production upload capability. The complete candidate remains off by default until real signed isolated DEV qualification and governed release acceptance. Do not enable or ask for a hidden qualification flag, invent permissions, or activate a write merely because this Skill is found. If the current signed selected-target FileX/native owner cannot provide the full independently qualified chain with its actual one-shot reservation, **stop before any import or other external state effect**.
