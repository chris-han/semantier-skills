# Upstream pin

- Source: `https://github.com/microsoft/SkillOpt`
- Revision: `9a4b84873939f1ccbbc90471b37b53861077d81f`
- License: MIT (`LICENSE` at the pinned revision)
- Invocation: `uv tool run --from git+https://github.com/microsoft/SkillOpt.git@<revision> skillopt-sleep run`

The adapter invokes the upstream CLI unchanged and never calls `adopt` or `schedule`.
