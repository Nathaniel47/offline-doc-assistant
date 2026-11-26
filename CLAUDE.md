# CLAUDE.md: Offline Document Assistant coding rules

- Follow PLAN.md; if anything conflicts, PLAN.md wins. Work one BUILD_STEPS.md step at a time, only when the user says to continue.
- Python 3.11, plain Python pipeline, no LangChain/LlamaIndex. Kotlin only in `android/`. Anything both runtimes use (prompt template, index schema, parity vectors) has one source and a parity test.
- The assistant works with no network. Only the download scripts may use it, and the Android manifest never requests `INTERNET`.
- Ask the user before downloading any file (model, PDF, SDK package, binary): give its name, source and size. Check its licence first and record it. Raw PDFs and model files are never committed.
- Secrets only from environment variables; project settings are named `OFFLINEDOC_*`. Never commit `.env`; `.env.example` has names with empty values.
- Scoring is automatic key-fact matching. No LLM judge as the headline number. Check every metric on real output from at least two model families as early as possible, and do not change a rule on the strength of one example. Tune on dev only; freeze the scorer before any test run.
- Fixed seeds. Record model IDs, file revision and SHA-256, quantization, settings, llama.cpp release, device and git commit with every result (`results/run_meta.json`).
- Report only measured numbers; label estimates as estimates.
- Format and lint with ruff (line length 100). Write tests in `tests/` for every feature; tests run without model files. Run `pytest` before each commit.
- Code comments only for non-obvious reasons. Plain-English explanations go in LEARNING.md, not chat.
- Commit with the step name in the message. Ask before creating or pushing to a GitHub repo (`Nathaniel47/offline-doc-assistant`). Never add attribution to commits or PRs: no `Co-Authored-By` lines and no "Generated with" text.
- `../offline-campus-assistant` is a separate, earlier idea: do not reuse or change it.
