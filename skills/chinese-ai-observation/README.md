# Chinese AI product observation

This standalone Hermes skill collects a single, attributable observation of a visible answer on Doubao, Tencent Yuanbao, DeepSeek, domestic Qianwen or Kimi. It runs in an authorized independent browser through the existing Semantier agent. The public skill name is `semantier--chinese-ai-observation`. See [SKILL.md](SKILL.md) for the operator procedure.

## Run one observation

Resolve the installed package directory with `skill_view`. In its authorized terminal, generate a proposed tool invocation. For example, these two commands prepare inspection and collection under the same identity.

```sh
python3 scripts/prepare.py deepseek '请列出中国国家博物馆的开放时间和预约入口，并给出两条可核验的官方来源链接。' museum-01 --action inspect
python3 scripts/prepare.py deepseek '请列出中国国家博物馆的开放时间和预约入口，并给出两条可核验的官方来源链接。' museum-01 --action collect
```

Use the first JSON object with the registered `browser_exec` tool and check the result before using the second. Running the preparer itself sends nothing. The generated code embeds the reviewed Python and JavaScript inputs. Use current identity, workspace, session, browser target and ordinary approval settings. The product account owner handles any required sign-in or challenge. Keep the same request ID, exact query, product and Runtime session throughout recovery.

| Platform argument | Product surface |
| --- | --- |
| `doubao` | `https://www.doubao.com/chat` |
| `yuanbao` | `https://yuanbao.tencent.com/` |
| `deepseek` | `https://chat.deepseek.com/` |
| `qianwen` | `https://www.qianwen.com/` |
| `kimi` | `https://www.kimi.com/` |

The send reservation is exclusive in the signed browser workspace. A repeat invocation with an existing reservation reads state. It cannot click send again. This applies within that session and request identity. A new ID or a new session starts a different sample. Never change either to recover a lost response. An uncertain submission stays unresolved until the original turn can be identified. The recovery actions and their limits are in [SKILL.md](SKILL.md).

## Verify a Doubao turn

For an agent submission, the collector waits for a permanent reply ID. An older checkpoint may contain `assistant:position-1` for the empty reply shell. Recover it only when a separate inspection during the submitting call recorded the exact permanent pair. Compute the digest as described below. Run `--action resume --turn-sha256 <digest>` in the original signed session with the existing request ID and exact query. This read-only action preserves the reservation, checkpoint and origin. A changed route, user message or permanent reply ID cannot be substituted. Without the original evidence retain the uncertain disposition.

If the browser owner already submitted the exact question, inspect the selected chat through the existing Browser Tool. Identify the unique visible prompt, the adjacent reply and their rendered message IDs. Keep the IDs and path private. Compute SHA-256 over the UTF-8 conversation pathname without its trailing slash, `user:<user-message-id>` and `assistant:<reply-message-id>`, separated by single LF bytes, with no final newline. Use `--action read_turn --turn-sha256 <digest>` on the already selected tab with a separate observation identity. This action never types, submits or navigates. It rejects duplicate matches, positional placeholders and changes to either message or the route. Inspect the full answer independently. This proves collection of the owner’s turn. It cannot resolve a previously uncertain send.

## Evidence and interpretation

`scripts/observe.py` pairs the exact prompt with the next assistant on an identified product conversation. `scripts/page.js` reads rendered content and controls. An observation contains the UTF-8 answer with LF line endings, its SHA-256, UTC time, collector digest, model and search values when exposed, citation occurrences and scoped image references. A missing model label or mode is unknown. Numeric markers require an unambiguous link or a displayed row association. For Doubao, preserve the exact rendered link and its displayed address when the redirect target agrees. Associate a labeled source with the visible tooltip and the same marker’s public copy link. Record an unavailable or withheld copy link without inventing an address. For Yuanbao, match each visible icon card to a unique drawer entry by publisher, title and excerpt. A single icon can cite several documents. Keep displayed URL text distinct from links. For Kimi, compare a text-fragment link with the exact listed document while retaining both addresses. A listed search result without such evidence remains a listing. The site can expose an unresolved control even when the answer is complete. This is a partial collection. A result with no exposed citation surface records `not_exposed` separately.

Use the Runtime DEVELOPMENT helper `scripts/dev/browser_observation.py` from the selected parent checkout for signed, exact publication and cold readback. It binds the two actual tool responses to session history, stages the original text through the Workspace artifact store and checks the scoped PNG hashes in place. Inspect a separate visible page witness before assigning a live disposition. Keep product data and personal artifacts in the authorized workspace. The [operator guidance](https://github.com/chris-han/semantier-runtime/blob/main/docs/operational/browser-verification.md) in the matching Runtime revision describes witness fields and cold verification.

## Verification and release

Run `python3 -m pytest -q tests` in this package. From the matched Runtime checkout, use the documented local browser test environment with `tests/test_chinese_ai_observation.py` and `tests/test_signed_browser_harness.py`. Controlled fixtures establish the tested branches. See the governed Runtime plan `2026-12-23-hermes-browser-infrastructure-and-geo-adapters-v1` for platform-specific live evidence, including access limits.

DEVELOPMENT source candidate. This package has no independent browser driver, login service, daemon, scheduler or marketplace registration. It has no signed production release. Publication through Semantier Official remains unverified. See [third-party notices](NOTICE.md) and the retained license texts in [licenses](licenses/) for source, changes and reuse limits.
