# WeChat Article Generation

v0.6.0 uses the visible Semantier Desktop browser for two workflows.

- **External discovery.** Search public-account articles in WeRead or another accessible index. Capture the query, original link, publisher, publication date, visible text and source status. Deduplicate by WeChat article identity. Apply date, account and keyword filters to the observed candidate pool. Relevance and measured popularity have separate sort definitions.
- **Authorized analytics.** Read the selected account’s published-article and analytics pages in WeChat Official Accounts. Use exact readership, observed completion and a comparable same-account historical baseline for reader-acceptance qualification.

The plugin keeps the existing `wechat_article_browser_status` and `wechat_article_evidence_check` tools. Browser interaction uses native `desktop_preview` and `drive_preview`. Sign in to WeRead through the visible QR prompt when required. Missing or incomparable metrics yield `FORMAT_EVIDENCE_INSUFFICIENT`. The skill can still derive provisional narrative candidates and rule-linked editorial suggestions.

The [reference implementation](https://github.com/jayhigh425/wechat-article-search-skill) informs the query configuration, original-link retention, deduplication and retrieval status. Install the exact package through Semantier Marketplace and enable it for the intended Agent Profile.
