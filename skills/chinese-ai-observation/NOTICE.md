# Third-party notices and changes

The Semantier contributors adapted the files below on 2026-12-23 for a local DEVELOPMENT observation skill. The maintained runtime supplies all browser and identity capabilities. The source references describe the derivation of the modified selectors, state transitions and fixture contrasts. The Python record format, managed-tool call builder, scoped evidence capture and Runtime handoff are Semantier work.

## OpenCLI

[OpenCLI](https://github.com/jackwener/opencli/tree/b5f7624f6fe6b77e13ea64216cb700a00c59b48d) by the OpenCLI contributors, revision `b5f7624f6fe6b77e13ea64216cb700a00c59b48d`, [Apache License 2.0](licenses/opencli.txt). The pinned tree has no separate upstream NOTICE file. All paths below are relative to `clis/`.

| Sources and tested behavior | Modified portions |
| --- | --- |
| `doubao/chat-ui.js` (`chatStateScript`, `readChatState`), `submit.js` (`requireReady`, `submitDoubao`), `ask.js` (`askDoubao`), `utils.js` (verification checks) | `scripts/page.js` and `scripts/observe.py` retain visible composer, mode, send hit testing, reply action bar, fresh turn and stable response checks. Ignore provisional routes. Preserve marker occurrences. |
| `yuanbao/shared.js` (`parseYuanbaoSessionId`, `getYuanbaoMessageBubbles`, `sendYuanbaoMessage`), `ask.js` (`getYuanbaoInternetSearchState`, `pickLatestYuanbaoAssistantCandidate`, `updateStableState`) | Adapted rendered agent path, editor and response checks. Require the exact prompt and its assistant, with no alternate submit key. |
| `deepseek/submission.js` (`composer`, `clickAndConfirm`, `pairedReply`, `waitForResponse`), `utils.js` (`guardDeepSeekDraft`, `getVisibleMessages`), `ask.js` | Adapted turn and completion checks with the current sibling action bar, independently visible search panel and saved confirmation. |
| `qwen/ask.js` (`getBaselineChatAnchor`), `utils.js` (`getComposer`, `sendMessage`, `normalizeWaitAnchor`, `findAssistantAfterPrompt`, `waitForAnswer`) | Domestic product editor, model display, request anchor and prompt binding. Keep login controls intact. |
| `kimi/chat.js` (`readKimiTurns`, `isKimiGenerating`, `sendKimiMessage`), `_utils.js` (`clickBySvgNameScript`), `ui.js` | Visible conversation, editor, send icon, end controls and transient content checks. Limit interaction to the current composer. |

`tests/test_observe.py` and `tests/dom_cases.js` adapt the fixture cases in `doubao/{ask,chat-ui,draft}.test.js`, `yuanbao/{ask,shared}.test.js`, `deepseek/{ask,submission,utils}.test.js`, `qwen/{ask,utils}.test.js` and `kimi/kimi.test.js` to synthetic local documents and controlled state sequences. The adaptation removes the source command runner, extension, transport, model switching, browser/profile management, network shortcuts and implicit retries.

## Citation handling

- [yao-geo-skills](https://github.com/yaojingang/yao-geo-skills/tree/c90ecd774f3d03c5e63f105ec3255cac0ae2ce6c), revision `c90ecd774f3d03c5e63f105ec3255cac0ae2ce6c`, copyright 2026 Yao, [MIT notice](licenses/yao-geo-skills.txt). The normalization and matching in `skills/yao-deepseek-crawler/scripts/geo-deepseek-browser-direct.mjs` (`normalizeReference`, `collectBrowserReferences`) and `skills/yao-doubao-crawler/scripts/analyze_doubao_results.py` (`normalize_ref`) informed `citations` and exact answer rechecks. Use rendered links from the same turn. No batch or crawler entry point is used.
- [chat-share-skill](https://github.com/OpenGHz/chat-share-skill/tree/3ec9e2b75f9bc1174e5d85058c5ad16163fbf238), revision `3ec9e2b75f9bc1174e5d85058c5ad16163fbf238`, copyright 2026 Haizhou Ge, [MIT notice](licenses/chat-share-skill.txt). Adapted the marker and context association in `scripts/fetch_share.py` (`parse_deepseek`, `parse_kimi`) to displayed labels and unambiguous visible targets. No transport, token use or assumptions about private result indices.
- [geo-monitor](https://github.com/eric1981/geo-monitor/tree/d4bb0b48407de06eb9fbb40a2f63c3d8cdd5a5f7), revision `d4bb0b48407de06eb9fbb40a2f63c3d8cdd5a5f7`, was a comparison source. The README mentions MIT but the reviewed revision lacks redistribution notices. No code or fixtures were copied.
