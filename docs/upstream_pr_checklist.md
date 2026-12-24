# Upstream PR Checklist (`HKUDS/CLI-Anything`)

When ready to submit `cli-anything-altium` upstream to `HKUDS/CLI-Anything`:

- [ ] Copy `altium/agent-harness/` to `<CLI-Anything-Fork>/altium/agent-harness/`
- [ ] Copy `skills/cli-anything-altium/SKILL.md` to `<CLI-Anything-Fork>/skills/cli-anything-altium/SKILL.md`
- [ ] Verify `utils/repl_skin.py` matches `cli-anything-plugin/repl_skin.py` unmodified
- [ ] Run `pytest altium/agent-harness/cli_anything/altium/tests/test_core.py -v` (100% pass)
- [ ] Run `pytest altium/agent-harness/cli_anything/altium/tests/test_full_e2e.py -v` on Windows with AD24
- [ ] Add `altium` entry to `registry.json` and open Pull Request
