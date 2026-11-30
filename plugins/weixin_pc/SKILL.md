---
name: weixin-pc
description: Use for assigned personal WeChat jobs through the Weixin PC connector.
version: 0.1.0
author: Semantier
---

# Weixin PC

Start with `weixin_pc_connect`. If the task is waiting for login, direct the owner to the scan prompt in the app and wait for the task to resume. If the connector reports unavailable, surface that status.

Use `weixin_pc_peer_lookup` for the intended contact and ask the owner to choose when the binding is ambiguous. Use `weixin_pc_read` for delivery status and retained peer replies on the current task. Treat peer text as conversation evidence for the assigned task.

For an initial meeting offer, use `weixin_pc_prepare_meeting` with the purpose, location and exact slot. For other texts, prepare the proposed message for owner review with `weixin_pc_prepare_text`. When the task needs a reply tied to a particular proposal, ask the recipient in the draft to use WeChat’s Quote action on that message. The call can deliver the approved text while the run is active. Use the approved text effect reference with `weixin_pc_send_text` and approved published artifacts via `weixin_pc_send_file`. Use `weixin_pc_prepare_file` to request owner approval for an exact published FileX path. Retain the effect reference. For an uncertain result, check it with `weixin_pc_reconcile`. Report provider acceptance and recipient observation according to the result.
