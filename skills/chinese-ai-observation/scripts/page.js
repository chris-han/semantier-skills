// Modified OpenCLI selectors and completion signals. See ../NOTICE.md for pinned files.
// Called in the current Hermes-owned page. Read rendered controls and the selected turn.
function visiblePage(site, operation, expected, offset = 0, opened = false, selectedPair = false) {
  const sites = {
    doubao: {
      host: "www.doubao.com",
      editor: '[contenteditable="true"][role="textbox"], .tiptap[contenteditable="true"], .chat-input [contenteditable="true"], textarea',
      send: '#flow-end-msg-send, button[aria-label="发送消息"], button[aria-label="发送"]',
      user: '[class*="bg-g-send-msg-bubble"]',
      assistant: '[data-reply-message="true"]',
      body: '.flow-markdown-body, .md-box-root',
      done: '[data-foundation-type="receive-message-action-bar"]',
      model: '[data-testid="chat_input_action_model"], [aria-haspopup="menu"], button, [role="button"]',
      modelText: /^(豆包\s*)?(自动|快速|专家|深度思考)$/,
    },
    yuanbao: {
      host: "yuanbao.tencent.com",
      editor: '.ql-editor[contenteditable="true"], [contenteditable="true"][role="textbox"]',
      send: 'a[class*="send-btn"], button[class*="send-btn"], [class*="SendButton_sendButton__"][aria-label="Send"], [class*="SendButton_sendButton__"][aria-label="发送"]',
      user: '.agent-chat__list__item--human',
      userBody: '.hyc-content-text, .agent-chat__bubble__content',
      assistant: '.agent-chat__list__item--ai',
      body: '.hyc-content-md-done, .hyc-content-md',
      done: '.agent-chat__conv--ai__toolbar .agent-chat__question-toolbar__copy-wrapper, .agent-chat__toolbar [class*="ToolbarCopy_copyIconWrap"]',
      model: '[dt-button-id="model_switch"], button',
      modelText: /^(Instant|DeepSeek(?:[-\w. ]*)?|元宝|混元|深度思考|快速|Deep Thinking|Hunyuan(?:[-\w. ]*)?)$/i,
      search: '[dt-button-id="internet_search"]',
    },
    deepseek: {
      host: "chat.deepseek.com",
      editor: 'textarea[placeholder*="DeepSeek"]',
      send: 'button.ds-button--primary, [role="button"].ds-button--primary.ds-button--circle, div.ds-icon-button[role="button"]:not(.ds-toggle-button)',
      user: '.ds-message[data-message-author-role="user"], .ds-message[data-role="user"]',
      assistant: '.ds-message',
      body: '.ds-markdown',
      done: '[data-testid="copy-button"], [aria-label*="复制"], [aria-label*="Copy"], .ds-flex [role="button"]',
      model: '[data-testid="model-selector"]',
      search: '.ds-toggle-button',
    },
    qianwen: {
      host: "www.qianwen.com",
      editor: '[role="textbox"][contenteditable="true"]',
      send: 'button[aria-label="发送消息"]',
      user: '[data-chat-question-wrap]',
      assistant: '[data-chat-answers-wrap]',
      body: '#qk-markdown-react, [class*="markdown"]',
      done: '[aria-label*="复制"], [title*="复制"], [data-testid="copy-button"], [class*="actionBar"], [class*="reference-wrap-"]',
      model: '[aria-haspopup="dialog"], button, [role="button"]',
      modelText: /^Qwen[-\s]/i,
    },
    kimi: {
      host: "www.kimi.com",
      editor: '[contenteditable="true"][role="textbox"]',
      send: '.send-button-container:not(.stop), button[aria-label="发送"]',
      user: '.chat-content-item-user, .segment-user',
      userBody: '.user-content__text',
      assistant: '.chat-content-item-assistant, .segment-assistant, .chat-content-item-kimi, .segment-kimi',
      body: '.markdown, .markdown-body, .paragraph',
      done: 'svg[name="Refresh"], svg[name="Like"], svg[name="Copy"]',
      model: '.current-model .model-name, [class*="model-selector"], [class*="model-select"]',
    },
  };
  const cfg = sites[site];
  const surface = location.origin;
  const path = location.pathname.replace(/\/+$/, "") || "/";
  if (!cfg || surface !== "https://" + cfg.host) return {surface, path: ""};
  if (!document.body) return {surface, path, editorCount: 0};
  const visible = node => {
    if (!node || node.closest('[hidden], [inert], [aria-hidden="true"]')) return false;
    const style = getComputedStyle(node);
    const box = node.getBoundingClientRect();
    return style.display !== "none" && style.visibility !== "hidden" && style.opacity !== "0"
      && box.width > 0 && box.height > 0;
  };
  const all = (selector, root = document) => selector ? [...root.querySelectorAll(selector)].filter(visible) : [];
  const text = node => (node?.innerText || "").trim();
  const unique = nodes => nodes.length === 1 ? nodes[0] : null;
  const challenge = all('[id*="captcha" i], iframe[title*="captcha" i], [class*="captcha" i]').some(n => n.offsetWidth > 20)
    || /完成安全验证|请完成人机验证|拖动滑块|verify you are human/i.test(document.body.innerText);
  const editors = all(cfg.editor);
  const editor = unique(editors);
  const login = all('input[autocomplete="one-time-code"], input[type="tel"], input[autocomplete="current-password"]').length > 0
    || all('[role="dialog"], [role="alert-biz-modal"], [class*="login-modal"], [class*="login-container"]')
      .some(n => /登录|登入|log in|sign in|扫码|验证码/i.test(text(n)) || n.querySelector("iframe"))
    || (!editor && /扫码登录|登录后继续|扫码使用|Scan with Wechat to login|Log in with password/i.test(document.body.innerText));
  if (challenge || login) return {surface, path, challenge, login};
  let draft = (editor?.value ?? text(editor)).trim();
  if (site === "qianwen" && editor?.matches("[data-slate-editor]")) {
    // Slate renders guidance and empty spans inside the editable element.
    const copy = editor.cloneNode(true);
    copy.querySelectorAll("[data-slate-placeholder]").forEach(n => n.remove());
    copy.querySelectorAll("[data-slate-zero-width]").forEach(n => {
      if (!n.textContent.replace(/[\uFEFF\u200B]/g, "").trim()) n.remove();
    });
    draft = copy.textContent.trim();
  }
  const labels = [...new Set(all(cfg.model).map(text).filter(t => t && t.length <= 60 && (!cfg.modelText || cfg.modelText.test(t))))];
  const model = unique(labels);
  const toggle = unique(all(cfg.search).filter(e => site !== "deepseek" || /搜索|Search/.test(text(e))));
  let search = toggle?.getAttribute("aria-pressed") ?? null;
  if (site === "yuanbao" && toggle) {
    search = toggle.getAttribute("dt-internet-search") === "openInternetSearch"
      || toggle.className.includes("index_v2_active__") ? "on" : "off";
  }
  const generating = all('[data-streaming="true"], [data-testid="stop-button"], [aria-label*="停止生成"], [aria-label="Stop generating"], .send-button-container.stop, svg[name="Stop"]').length > 0;
  const point = node => {
    if (!node || node.matches(':disabled, [aria-disabled="true"], [aria-busy="true"], [class*="disabled"]')) return null;
    const rect = node.getBoundingClientRect();
    const x = Math.round(rect.x + rect.width / 2), y = Math.round(rect.y + rect.height / 2);
    return node.contains(document.elementFromPoint(x, y)) ? {x, y} : null;
  };
  let controls = all(cfg.send);
  let form = editor?.closest('form, [role="form"], [data-testid="chat_input"], .chat-input');
  if (site === "deepseek" && editor) {
    form ||= editor.parentElement;
    while (form && form !== document.body && !form.querySelector(cfg.send)) form = form.parentElement;
    controls = form && form !== document.body ? controls.filter(c => form.contains(c) && c.querySelector("svg")) : [];
    const primary = controls.filter(c => c.matches('.ds-button--primary'));
    if (primary.length) controls = primary;
  } else if (site === "kimi" && editor) {
    // The action area is a sibling of .chat-input on the current Kimi surface.
    controls = controls.filter(c => c.querySelector('svg[name="Send"]') || c.getAttribute("aria-label")==="发送");
    form = editor.parentElement;
    while (form && form !== document.body && !controls.some(c => form.contains(c))) form = form.parentElement;
    controls = form && form !== document.body && !form.querySelector(".chat-content-list, .message-list")
      ? controls.filter(c => form.contains(c)) : [];
  } else if (form) controls = controls.filter(c => form.contains(c));
  const attachments = !!all('[data-attachment-id], [class*="upload-preview"], img[src^="blob:"]', form || editor?.parentElement || document).length;
  const state = {surface, path, editorCount: editors.length, draft, attachments, model, search, generating,
    send: point(unique(controls)), turns: [], known: []};
  const root = site === "kimi" ? document.querySelector(".chat-content-list, .message-list, .chat-content") : document;
  const nodes = root ? [...root.querySelectorAll(cfg.user + "," + cfg.assistant)] : [];
  let rows = nodes.filter(n => visible(n) && !nodes.some(other => other !== n && other.contains(n)));
  const turnId = (row, role, i) => {
    let id = row.closest("[data-message-id]")?.getAttribute("data-message-id")
      || row.getAttribute("data-msg-id") || row.getAttribute("data-turn-id");
    if (site === "doubao" && role === "assistant") {
      id ||= row.querySelector("[data-message-id]")?.getAttribute("data-message-id");
    }
    if (site === "qianwen") {
      for (let owner = row; owner && owner !== document.body; owner = owner.parentElement) {
        const anchors = [...owner.querySelectorAll("[data-req-id]")];
        if (anchors.length === 1) {
          id = anchors[0].getAttribute("data-req-id");
          break;
        }
      }
    }
    // No cross-conversation use of a position. The caller pins the new route and single pair.
    return role + ":" + (id || "position-" + i);
  };
  state.existing = nodes.length > 0;
  if (operation === "focus" && !nodes.length && !draft && !attachments && !generating && point(editor)) {
    editor.focus();
    state.focused = document.activeElement === editor;
  }
  if (operation === "baseline" || operation === "focus" || operation === "ready") {
    state.focused = !!editor && document.activeElement === editor;
    // Keep unrelated user drafts out of receipts.
    state.draft = !draft ? "" : draft === expected ? expected : "(occupied)";
    return state;
  }
  if (selectedPair) {
    // Only the explicitly selected, adjacent pair. Never capture other exchanges.
    if (site !== "doubao") return state;
    const selected = unique(rows.filter(n => n.matches(cfg.user) && text(n) === expected));
    if (!selected) return state;
    const index = rows.indexOf(selected);
    rows = rows.slice(index, index+2);
  }
  if (rows.length < 1 || rows.length > 2) return state;
  const user = rows[0];
  const isUser = row => row.matches(cfg.user) || (site === "deepseek" && !row.querySelector(".ds-markdown")
    && row.classList.length > 2 && !row.hasAttribute("data-message-author-role") && !row.hasAttribute("data-role"));
  if (!isUser(user)) return state;
  const prompt = text(all(cfg.userBody, user)[0] || user);
  if (prompt !== expected) return state;
  const parent = turnId(user, "user", 0);
  state.turns.push({role: "user", id: parent, text: prompt});
  const reply = rows[1];
  if (!reply || isUser(reply) || !reply.matches(cfg.assistant)) return state;
  const bodies = all(cfg.body, reply).filter(n =>
    !n.closest('.toolcall-container, [data-thinking="true"], [class*="reasoning-content"], [class*="thinking-content"], [class*="source-panel"]'));
  const outer = bodies.filter(n => !bodies.some(other => other !== n && other.contains(n)));
  const answer = outer.map(text).filter(Boolean).join("\n");
  state.interrupted = /已停止生成|回答已中断|生成已中断|生成失败|响应已停止|生成出错|generation (stopped|interrupted)/i.test(text(reply));
  // DeepSeek renders its final action bar beside the message in a one-turn wrapper.
  const footer = site === "deepseek" && reply.parentElement.querySelectorAll(".ds-message").length === 1
    && !reply.parentElement.contains(user)
    && all(".ds-flex .ds-button[role=button]", reply.parentElement)
      .filter(el => !reply.contains(el) && (reply.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING))
      .length >= 2;
  const assistant = {
    id: turnId(reply, "assistant", 1), role: "assistant", parent, text: answer,
    done: (footer || !!all(cfg.done, reply).length) && !state.generating && !state.interrupted,
  };
  state.turns.push(assistant);
  if (!assistant.done || !answer) return state;
  const markers = [], panel = [];
  const markerSelector = (site === "doubao" ? '[data-message-reference], '
    : site === "qianwen" ? '[class*="options-item-"], '
    : site === "yuanbao" ? ".hyc-common-markdown__ref-list__item, .hyc-common-markdown__url-link__trigger, " : "") + 'a[href], sup, [role="doc-noteref"], [data-citation-id], [class*="citation-mark"], [class*="reference-index"]';
  const outsideBody = el => !outer.some(body => body.contains(el));
  const label = node => text(node) || node.getAttribute("aria-label") || node.title || "";
  const refs = all('[aria-controls], button, [role="button"]', reply)
    .filter(n => /^(?:[共已]?\s*\d+\s*[个篇条]?\s*)?(参考资料|参考来源|来源|引用|sources?|references?)(?:\s*[\(（]?\d+[\)）]?)?$/i.test(label(n)));
  if (site === "deepseek") {
    for (const item of all(":scope > div", reply)) {
      if (/^\d+\s*(?:web pages?|个网页|篇资料|条结果)$/i.test(label(item))
          && !refs.includes(item) && outsideBody(item)) refs.push(item);
    }
  }
  if (site === "kimi") {
    for (const item of all(".ref-action", reply)) {
      if (/^(?:References?|参考资料|引用|来源)$/i.test(label(item)) && !refs.includes(item) && outsideBody(item)) refs.push(item);
    }
  }
  if (site === "qianwen") {
    for (const item of all('[class*="reference-wrap-"]', reply)) {
      if (/^\d+\s*篇来源$/.test(label(item)) && !refs.includes(item) && outsideBody(item)) refs.push(item);
    }
  }
  if (site === "yuanbao") {
    for (const item of all('[class*="ToolbarSearchGuid_searchGuidTool"]', reply)) {
      if (/^(?:Sources|References|来源|参考资料|\d+篇来源)$/i.test(label(item)) && !refs.includes(item)) refs.push(item);
    }
  }
  const ref = unique(refs);
  let panels = all('[data-source-panel], [class*="source-panel"], [class*="reference-list"], [class*="citation-list"]', reply);
  const controlled = ref && document.getElementById(ref.getAttribute("aria-controls"));
  if (visible(controlled) && !panels.includes(controlled)) panels.push(controlled);
  let sourceScroller = null;
  if (site === "deepseek" && opened && ref && !panels.length) {
    // Only after activating this reply's footer. Match the advertised count, heading and list.
    const advertised = Number(label(ref).match(/^\d+/)?.[0]);
    const lists = all(".ds-scroll-area").filter(n =>
      !n.contains(reply) && !n.closest('aside, nav, [role=navigation]')
      && all("a[href]", n).length === advertised
      && all("[role=heading], h2, h3", n.parentElement).some(h =>
        /^(?:search results|搜索结果|参考资料)$/i.test(text(h)) || (/web pages?|个网页|条结果/i.test(text(h))
        && Number(text(h).match(/\d+/)?.[0]) === advertised)));
    sourceScroller = unique(lists);
    if (sourceScroller) panels.push(sourceScroller);
  }
  if (site === "kimi" && opened && ref && !panels.length) {
    sourceScroller = unique(all(".side-console .side-panel__content").filter(n =>
      !n.contains(reply) && all(".sites a.site-item[href]", n).length > 0));
    if (sourceScroller) panels.push(sourceScroller);
  }
  if (site === "qianwen" && opened && ref && !panels.length) {
    const advertised = Number(label(ref).match(/^\d+/)?.[0]);
    sourceScroller = unique(all('[class*="deep-think-source-"] [class*="list-"]').filter(n =>
      !n.contains(reply) && all('[class*="source-item-"]', n).length === advertised));
    if (sourceScroller) panels.push(sourceScroller);
  }
  if (site === "yuanbao" && opened && ref && !panels.length) {
    const drawer = unique(all(".agent-dialogue-references"));
    const count = Number(text(drawer?.querySelector(".agent-dialogue-references__header-txt")).match(/\d+/)?.[0]);
    const list = drawer && unique(all(".agent-dialogue-references__list",drawer));
    if (list && count && all(".agent-dialogue-references__item",list).length===count) {
      sourceScroller = list;
      panels.push(list);
    }
  }
  panels = panels.filter(n => !panels.some(other => other !== n && other.contains(n)));
  const badges = [];
  for (const [i, body] of outer.entries()) {
    const candidates = all(markerSelector, body).filter(n => !panels.some(p => p.contains(n)));
    for (const el of candidates.filter(n => !candidates.some(other => other !== n && other.contains(n)))) {
      const link = el.matches("a[href]") ? el : unique(all("a[href]", el));
      let raw = label(el);
      if (!raw && site === "kimi" && el.matches(".pua-ref-cite-tag")) {
        const generated = getComputedStyle(el, "::before").content;
        if (generated.startsWith('"') && generated.endsWith('"')) raw = generated.slice(1,-1);
      }
      const marker = site === "deepseek" && el.querySelector(".ds-markdown-cite") ? raw.replace(/^-\s*(?=\d+$)/, "") : raw;
      const context = text(el.closest("p, li, td, blockquote, .qk-md-paragraph, .paragraph, .ybc-p") || el.parentElement) || answer;
      let url = link && !link.getAttribute("href").startsWith("#") ? link.href : "";
      const entry = {marker, title: link?.title || text(link) || marker, url, context, locator: "body:" + i + ":marker:" + markers.length};
      if (site==="yuanbao" && el.matches(".hyc-common-markdown__url-link__trigger") && /^https?:\/\/[^\s…]+$/.test(marker)) {
        entry.url = marker;
        entry.url_origin = "displayed_text";
      }
      if (site==="doubao" && el.matches("[data-message-reference]")) {
        entry.badge_kind = "source_label";
        entry.badge = badges.length;
        badges.push(el);
      }
      if (site==="yuanbao" && el.matches(".hyc-common-markdown__ref-list__item")) {
        entry.badge = badges.length;
        badges.push(el);
      }
      markers.push(entry);
    }
  }
  const referenceCard = row => {
    const title = text(row.querySelector(".hyc-common-markdown__ref_card-title"));
    const source = text(row.querySelector(".hyc-common-markdown__ref_card-foot"));
    return {title,source,context:text(row),url:unique(all("a[href]",row))?.href || ""};
  };
  if (site==="doubao" && badges[offset] && operation.startsWith("badge")) {
    const element = badges[offset];
    if (operation==="badgeReveal") element.scrollIntoView({block:"center",behavior:"instant"});
    state.badgePoint=point(element);
    const pop=unique(all('[role="tooltip"]').filter(n=>n.querySelector('[class*="footer-website"]')));
    if (pop && element.matches(":hover")) {
      const title=text(unique(all('[class*="title-"]',pop)));
      const source=text(unique(all('[class*="footer-website"]',pop)));
      const target=element.getAttribute("data-copy-href");
      const b=pop.getBoundingClientRect();
      if (title && source && source===text(element) && source===element.getAttribute("data-copy-label")
          && b.left>=0 && b.top>=0 && b.right<=innerWidth+1 && b.bottom<=innerHeight+1) {
        const safe = target && /^https?:\/\//.test(target) && !/[?#@]/.test(target);
        const item={source,title,context:text(pop),url:safe ? new URL(target).href : "",withheld:!!target&&!safe};
        state.card={item,current:1,total:1,next:null,
          clip:{x:b.left+scrollX,y:b.top+scrollY,width:b.width,height:b.height,scale:1}};
      }
    }
  }
  if (site === "yuanbao" && badges[offset] && operation.startsWith("badge")) {
    if (operation === "badgeReveal") badges[offset].scrollIntoView({block:"center",behavior:"instant"});
    state.badgePoint = point(badges[offset]);
    const popup = unique(all(".hyc-common-markdown__ref-list__tip"));
    if (popup) {
      const header = popup.querySelector(".hyc-common-markdown__ref-list__header");
      const card = unique(all(".hyc-common-markdown__ref_card",popup));
      const counter = text(header).match(/^(\d+)\s*\/\s*(\d+)$/);
      const next = header && unique(all("button", header).filter(n => n.querySelector(".icon-arrow-right")));
      const b = popup.getBoundingClientRect();
      if (card && (!header || counter) && b.left>=0 && b.top>=0 && b.right<=innerWidth && b.bottom<=innerHeight) {
        state.card = {item:referenceCard(card), current:counter? Number(counter[1]):1,
          total:counter? Number(counter[2]):1, next:point(next),
          clip:{x:b.left+scrollX, y:b.top+scrollY,width:b.width,height:b.height,scale:1}};
      }
    }
  }
  for (const p of panels) {
    if (site === "yuanbao" && sourceScroller === p) {
      for (const row of all(".agent-dialogue-references__item",p)) {
        panel.push({...referenceCard(row),marker:"",locator:"panel:"+panel.length});
      }
      continue;
    }
    if (site === "qianwen" && sourceScroller === p) {
      for (const row of all('[class*="source-item-"]', p)) {
        const marker = text(unique(all('[class*="index-"]', row)));
        const title = text(unique(all('[class*="title-"]', row)));
        const source = text(unique(all('[class*="name-"]', row)));
        const link = unique(all("a[href]", row));
        panel.push({marker, title, url:link?.href || "", context:text(row), source, locator:"panel:" + panel.length});
      }
      continue;
    }
    const links = all("a[href]", p);
    for (const link of links) {
      const row = link.closest("li, [role=listitem], [data-source-row]") || link;
      const number = text(row.querySelector("sup, [class*=index], [data-source-index]"))
        || text(row).match(/^(?:\[\d+\]|【\d+】|\d+(?=\s))/)?.[0] || "";
      const parts = text(row).split(/\n+/).map(s => s.trim()).filter(Boolean);
      const position = site === "deepseek" ? parts.findIndex(s => /^\d+$/.test(s)) : -1;
      panel.push({marker: position >= 0 ? parts[position] : number,
                  title: position >= 0 ? parts[position + 1] || "" : site === "kimi" ? parts[0] || "" : label(link),
                  url: link.href, context: text(row), locator: "panel:" + panel.length});
    }
  }
  state.markers = markers;
  state.panel = panel;
  if (operation === "showSources" && ref && outsideBody(ref) && !ref.closest('a, form')) {
    ref.scrollIntoView({block:"center", behavior:"instant"});
  }
  state.panelPoint = panels.length === 0 && refs.length === 1 && outsideBody(ref)
    && !ref.closest('a, form') && ref.getAttribute("aria-expanded") !== "true" ? point(ref) : null;
  state.panelUnavailable = (refs.length > 0 || panels.length > 0) && panel.length === 0;
  state.separatePanel = !!sourceScroller;
  if (sourceScroller && (operation === "revealPanel" || operation === "clipPanel")) {
    if (operation === "revealPanel") sourceScroller.scrollTo({top:offset, behavior:"instant"});
    const box = sourceScroller.getBoundingClientRect();
    const x = Math.max(0,box.x), y = Math.max(0,box.y);
    const w = Math.min(innerWidth,box.right)-x, h = Math.min(innerHeight,box.bottom)-y;
    if (w > 0 && h > 0) state.clip = {x:x+scrollX, y:y+scrollY, width:w, height:h, scale:1};
    state.next = sourceScroller.scrollTop + h < sourceScroller.scrollHeight-1
      ? Math.floor(sourceScroller.scrollTop + h - 35) : null;
  }
  if (operation === "reveal" || operation === "clip") {
    // Frame only the selected consecutive Q/A (or its associated panel), excluding navigation/history.
    const boxes = [user, reply, ...(sourceScroller ? [] : panels)].map(n => n.getBoundingClientRect());
    const left = Math.min(...boxes.map(n => n.left));
    const top = Math.min(...boxes.map(n => n.top));
    const right = Math.max(...boxes.map(n => n.right));
    const bottom = Math.max(...[user, ...outer, ...(sourceScroller ? [] : panels)].map(n => n.getBoundingClientRect().bottom));
    if (operation === "reveal") {
      let parent = reply.parentElement;
      while (parent && parent !== document.body && !(parent.scrollHeight > parent.clientHeight
        && /(auto|scroll)/.test(getComputedStyle(parent).overflowY))) parent = parent.parentElement;
      const scroller = parent && parent !== document.body ? parent : document.scrollingElement;
      scroller.scrollBy({top: top + offset - scroller.getBoundingClientRect().top - 10, behavior: "instant"});
    }
    let y = Math.max(0, top), end = Math.min(innerHeight, bottom);
    let x = Math.max(0, left), edge = Math.min(innerWidth, right);
    for (let node = reply.parentElement; node && node !== document.body; node = node.parentElement) {
      if (/(auto|scroll|hidden)/.test(getComputedStyle(node).overflowY)) {
        const rect = node.getBoundingClientRect();
        y = Math.max(y, rect.top); end = Math.min(end, rect.bottom);
      }
    }
    // A sticky composer can conceal the final lines even inside the scroller's rectangle.
    if (editor && !reply.contains(editor)) {
      const box = editor.getBoundingClientRect();
      if (box.top > y + 80 && box.left < edge && box.right > x) end = Math.min(end, box.top - 24);
    }
    if (edge > x && end > y) state.clip = {x:x+scrollX, y:y+scrollY, width:edge-x, height:end-y, scale:1};
    state.next = end < bottom - 1 ? Math.floor(end - top - 30) : null;
  }
  return state;
}
