---
name: skillopt_sleep
description: Use when explicitly optimizing one selected procedural skill with reviewed matched evaluation tasks.
---

# SkillOpt-Sleep

Use `skillopt_sleep_optimize` only for a bounded, explicit optimization request. Supply an exact
`SKILL.md` and a reviewed `skillopt_sleep.tasks.v1` file with frozen train/validation tasks.

- `closed_semantic` admits only procedural candidates to native pending review.
- `open_discovery` returns semantic hypotheses as separate, unadmitted evidence; it never writes them as skills.
- Never invoke upstream `adopt` or `schedule`. A successful run stages exact bytes through Hermes native
  `skill_manage`; Semantier Learning remains responsible for import, assessment, admission and activation.
- Treat no improvement as a valid terminal result. Do not retry automatically.

