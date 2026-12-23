---
name: semantier--chinese-ai-observation
description: Observe one authorized Doubao, Tencent Yuanbao, DeepSeek, domestic Qianwen or Kimi answer and distinguish inline citations from source-panel listings.
version: "0.1.1"
metadata:
  hermes:
    tags: [browser, evidence, citations]
    category: research
---

# Chinese AI product observation

Use for a bounded, attributable sample from a selected product's visible chat. This skill operates in the current signed Workspace session with Hermes `browser_exec`. Use an authorized independent browser target. Leave the product's model and search settings unchanged. Sign-in and interactive challenges belong to the browser owner. If verification appears after a send, the script holds the original tab for up to 110 seconds without interacting with the challenge. Let the owner work in that tab. Stop on any remaining access block and retain the request.

## Prepare

1. Resolve the package directory with `skill_view`. Inspect `scripts/prepare.py`, `scripts/observe.py` and `scripts/page.js`. In the governed terminal run the preparer from that package directory with a platform, the exact question, a fresh request ID and `--action inspect`. See [examples](README.md). The preparer prints arguments for the registered tool. The terminal does no browsing.
2. Pass the reviewed object to `browser_exec` with the same named target and signed session for the request. Use normal tool policies and approval. A ready composer is a precondition, not evidence of an answer. Stop on an existing draft, attachment or active conversation.
3. With the authorized question and unchanged request identity, prepare `--action collect` and use the same tool. This action may send one external message. Record the tool call and returned receipt reference.

## Recover and check

- `resume` observes a reservation. On a fresh owned tab it can reopen the already confirmed product route. `review` takes an additional read of the bound answer and preserves the original observation. Both actions leave the composer untouched.
- Doubao can show a reply shell before assigning its message ID. If an older checkpoint retained that placeholder, use `resume --turn-sha256 <digest>` only with the original submitting session's independent evidence of both permanent IDs and the exact route. Keep the checkpoint intact. A later text match cannot supply a missing identity.
  <!-- runtime-owner: TOOL; invariant-class: EXPLAINED_AND_ENFORCED; enforced-by: scripts/observe.py::bind -->
- `finish_draft` is for an authorized request whose send control was unavailable. It requires a matching unsent event and the unchanged exact draft. The script rejects an unbound draft. `pause` is a DEVELOPMENT exercise that submits once and stops after confirmation.
- Treat a lost result or unclear send as uncertain. Recheck the visible turn and receipt. Preserve the original reservation. If the sending call could not bind a conversation, matching text in a later chat is insufficient. A deliberate new sample requires its own authorized identity.
- For a Doubao turn already submitted by the browser owner, use a separate **read-only** observation. Pin the visible conversation and both message IDs as described in [README.md](README.md). Choose `read_turn` with that digest on the same page. Preserve the origin as `owner_submitted`. Keep any earlier uncertain agent requests separate.
  <!-- runtime-owner: TOOL; invariant-class: EXPLAINED_AND_ENFORCED; enforced-by: scripts/observe.py::observe -->
- Compare the whole answer, markers, destinations and associated source rows with a separate visible-page inspection. Report incomplete evidence. Keep `inline_cited`, `listed_source` and `unresolved` distinct. Use `not_exposed` for an inspected completed turn without a visible citation surface.
- Return the collection status, scope, UTC observation time, answer digest and governed artifact references. Keep credentials, private navigation data, unrelated history and raw screenshots inside the authorized boundary. A model answer is an observation of the product and requires separate factual review before downstream use.
