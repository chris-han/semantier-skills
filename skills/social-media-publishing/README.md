# Social media publishing — draft-only development package

Channel-neutral skill and a WeChat Official Account procedure. It is meant
for the existing General Chat or Side Chat tool selection. GEO may later
consume the same skill and receipt; no GEO route or independent agent.

See [SKILL.md](SKILL.md) for the agent procedure. Publication of this
DEVELOPMENT source candidate through Semantier Official remains unverified.

## WeChat Word import

1. In the current native Embedded Browser, confirm the user-authorized
   account. Read its draft listing independent of the composer and reconcile
   possible matches before allowing a new draft request.
2. Resolve the exact owner-authorized Word artifact with current project,
   revision, media type, bytes and hash. Identify the native Word import
   control in the actual visible editor. Use only the target-bound file
   input owned by the native browser and the existing artifact/operation
   owners. Once one draft may exist, reconcile before further actions.
3. Compare preview including complete body and source-linked content.
   Reserve one save in the existing operation owner and click only the
   separate native draft save control. Preserve a durable identity, if
   returned; otherwise observe the listing. Never group-send or publish.
4. Independently reload the authorized listing, open the exact draft, and
   compare all meaningful witnesses; no second save for verification.

The skill does not implement site selectors or create a browser controller.
draft_contract.py is an internal, pure check for attested inputs from
existing signed owners. It does not itself establish auth, journal an effect,
or grant arbitrary file access. Do not run a live transfer until the native
owner has been verified with exact artifact and target pinning. Existing
browser/operation owners must implement atomic reservation/readback;
the model cannot create its own authorization or receipt. Unknown outcomes
never justify a new request ID.

## Development checks

From the package directory run:

    python3 -B -m unittest discover -s tests -q

These tests establish isolated deterministic contract behavior (denials,
changed bytes/target, replay and readback). They are not signed Desktop/WeChat
integration, native import or production release evidence.

Only procedural design ideas from reviewed public sources were used. No
third-party procedure or runtime copied. No added dependency, credential,
browser runtime, API draft path, external scheduler or publication code.
See the governed Runtime plan
docs/plans/2026-12-23-social-media-publishing-skill-wechat-word-draft-uat-v1.md
for actual live acceptance and dependency disposition.


### Native owner qualification

The native Skill name is `semantier--social-media-publishing`. The complete reviewed managed-native route has separate owner-issued `pin_word`, `import_word`, `verify_word_preview`, `save_word_draft`, `open_word_draft_listing`, `observe_word_draft_listing`, `open_verified_word_draft`, and `verify_word_draft_readback` actions. The exact signed project/task/byte pin and live selected guest must be maintained throughout. Preflight account/listing inspection is read-only; actual listing observation/readback receipts are distinct after a potential save. Separate native once/deny controls and durable owner reservations govern import and save; a lost acknowledgement is read-only reconciliation. Do not substitute generic controls, an unrelated browser or API.

The candidate defaults disabled. A temporary, explicit isolated DEVELOPMENT qualification gate is not a release license or user setup requirement. Its disposition belongs to the governed feature pack after full signed product acceptance; normal owner/scope/one-shot approval must govern any released capability. Do not request hidden environment changes or treat source/component qualification as a real platform draft.

Do not store credentials, session URLs, or actual user draft data in this source package.
