// Adapted OpenCLI composer, streaming, and answer pairing fixtures. See ../NOTICE.md.
// Executed by the Runtime integration test in an owned blank document.
function domCases(read) {
  if (document.location.href !== "about:blank") throw Error("Fixture needs an owned blank tab");
  const query = "Hello world";
  const content = '<p>Answer with <a href="https://example.org/a">source</a> and <sup>[2]</sup></p>';
  const panel = '<section data-source-panel><p><a href="https://example.org/b">[2] Official</a></p><p><a href="https://example.org/c">Listing</a></p></section>';
  const props = {
    doubao: [
      '<div class="tiptap" contenteditable="true"></div><button id="flow-end-msg-send">发送</button>',
      '<div class="bg-g-send-msg-bubble" data-message-id="u">Hello world</div>',
      '<div data-reply-message="true" data-message-id="r"><div class="flow-markdown-body">BODY</div><div data-foundation-type="receive-message-action-bar">Done</div>PANEL</div>',
    ],
    yuanbao: [
      '<div class="ql-editor" contenteditable="true"></div><div class="SendButton_sendButton__example" role="button" aria-label="Send">Send</div>',
      '<div class="agent-chat__list__item--human"><div class="hyc-content-text">Hello world</div></div>',
      '<div class="agent-chat__list__item--ai"><div class="hyc-content-md-done">BODY</div><div class="agent-chat__conv--ai__toolbar"><div class="agent-chat__question-toolbar__copy-wrapper">Copy</div></div>PANEL</div>',
    ],
    deepseek: [
      '<form><textarea placeholder="DeepSeek"></textarea><div class="ds-button ds-button--primary ds-button--circle" role="button"><svg width="20" height="20"></svg></div></form>',
      '<div class="ds-message" data-message-author-role="user">Hello world</div>',
      '<section><div class="ds-message" data-role="assistant"><div data-thinking="true"><div class="ds-markdown">Thinking</div></div><div class="ds-markdown ds-assistant-message-main-content">BODY</div>PANEL</div><div class="ds-flex"><div class="ds-flex"><button role="button" class="ds-button">Copy</button><button class="ds-button" role="button">Like</button></div></div></section>',
    ],
    qianwen: [
      '<div data-slate-editor role="textbox" contenteditable="true"><p><span data-slate-placeholder>Ask anything</span><span data-slate-zero-width="z">&#65279;</span></p></div><button aria-label="发送消息">发送</button>',
      '<div data-chat-question-wrap>Hello world</div>',
      '<div data-chat-answers-wrap><div id="qk-markdown-react">BODY</div><div class="reference-wrap-example">2篇来源</div>PANEL</div>',
    ],
    kimi: [
      '<section><div class="chat-input"><div role="textbox" contenteditable="true"></div></div><div class="right-area"><div class="send-button-container"><svg name="Send" width="24" height="24"></svg></div></div></section>',
      '<div class="chat-content-item-user"><span class="user-content__text">Hello world</span><div>Edit Copy Share</div></div>',
      '<div class="chat-content-item-assistant"><div class="segment-content"><div class="segment-content-box"><div class="process-flow"><button>Thought status</button><div class="toolcall-container"><div class="markdown">Search</div></div><div class="is-body-text"><div class="markdown">BODY</div></div></div></div><svg name="Like" width="20" height="20"></svg>PANEL</div></div>',
    ],
  };
  const results = {};
  for (const [site, [editor, question, answer]] of Object.entries(props)) {
    const inspect = (op="turn") => read(site, op, query);
    const render = html => {
      document.body.innerHTML = '<aside><a href="https://example.org/unrelated">Unrelated</a></aside>'
        + '<main class="chat-content-list">' + html + '</main>' + editor;
    };
    render("");
    const empty = inspect("baseline");
    const focused = inspect("focus").focused;
    const input = document.activeElement;
    if (input.tagName === "TEXTAREA") input.value = "Old draft";
    else input.textContent = "Old draft";
    const draft = inspect("baseline").draft;
    const reply = answer.replace("BODY", content).replace("PANEL", panel);
    render(question + reply);
    const done = inspect();
    if (site==="doubao") {
      render(question.replace("Hello world","Earlier")+reply.replace("Answer with","Earlier reply")+question+reply);
      if(inspect().turns.length) throw Error("Fresh collector accepted an existing thread");
      const picked=read(site,"turn",query,0,false,true);
      if(picked.turns.length!==2 || picked.turns[0].id!=="user:u" || picked.turns[1].id!=="assistant:r"
          || !picked.turns[1].text.startsWith("Answer with"))throw Error("Selected the wrong owner pair");
      render(question+reply+question+reply);
      if(read(site,"turn",query,0,false,true).turns.length)throw Error("Ambiguous owner pair");
    }
    if (site==="yuanbao") {
      render(question+'<div class="agent-chat__list__item--ai"><div class="hyc-content-md-done">I will investigate the question.</div><div>Searching</div></div>');
      if (inspect().turns[1]?.done) throw Error("Accepted an intermediate search step");
      const body='<p>Hours <span style="display:inline-block;width:20px;height:20px;" class="hyc-common-markdown__ref-list__item"></span> '
        +'<span class="hyc-common-markdown__url-link__trigger">https://example.org/museum</span></p>';
      const tip='<div class="hyc-common-markdown__ref-list__tip" style="width:220px">'
        +'<div class="hyc-common-markdown__ref-list__header">1/2<button><span class="icon-arrow-right"></span></button></div>'
        +'<div class="hyc-common-markdown__ref_card"><div class="hyc-common-markdown__ref_card-foot">Museum</div>'
        +'<div class="hyc-common-markdown__ref_card-title">Service</div>Hours</div></div>';
      render(question+answer.replace("BODY",body).replace("PANEL","")+tip);
      const {markers,card,badgePoint}=inspect("badge");
      if (markers[0]?.badge!==0 || markers[1]?.url!=="https://example.org/museum" || !badgePoint ||
          card?.total!==2 || card.current!==1 || !card.next || card.item.title!=="Service" || card.item.source!=="Museum")
          throw Error("Invalid icon or pagination binding");
      render(question+answer.replace("BODY",body).replace("PANEL","")+tip+tip);
      if (inspect("badge").card) throw Error("Ambiguous card was accepted");
      render(question+answer.replace("BODY",body).replace("PANEL","")+tip.replace("1/2","unreadable"));
      if (inspect("badge").card) throw Error("Accepted broken pager as a single result");
    }
    render(reply + question);
    const stale = inspect().turns.length;
    render(question + reply + '<button data-streaming="true">Stop</button>');
    const streaming = inspect();
    render(question + reply + '<div role="dialog">登录后继续</div>');
    const expired = inspect();
    render(question + reply.replace("Answer with", "已停止生成"));
    const interrupted = inspect();
    results[site] = {empty, focused, draft, done, stale, streaming: streaming.generating && !streaming.turns[1]?.done,
                     expired:expired.login, interrupted:interrupted.interrupted};
  }
  document.body.replaceChildren();
  return results;
}
