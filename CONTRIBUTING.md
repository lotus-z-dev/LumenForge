# Contributing to LumenForge

Thank you for auditing, testing, and improving **LumenForge**!

## Ownership & License Agreement for Shared Commits

All code in this repository is governed by the [LICENSE](LICENSE) file (*LumenForge Source-Available Noncommercial & Domestic Use License v1.0*):

1. **Domestic Noncommercial Use Only:** LumenForge is open for auditing, personal home use, and noncommercial sharing. Any commercial use requires prior written authorization from `lotus-z-dev`.
2. **Commit Ownership Assignment:** By submitting or sharing any commit, pull request, patch, or documentation improvement with this project, you agree that all rights, title, and ownership of the resulting Contribution belong exclusively to `lotus-z-dev` as detailed in Section 4 of [LICENSE](LICENSE).

## Quality & Security Standards

- **Minimum Third-Party Dependencies:** Do not add external pip or npm packages unless strictly impossible to achieve with standard library APIs. Keep `"requirements": []` in `manifest.json`.
- **Code & Documentation Language:** All code, docstrings, comments, and engineering documentation must be written in English (bilingual user guides welcome in `README.fr.md` and `docs/GUIDE_UTILISATEUR.fr.md`).
- **Zero Leaks:** Zero secrets, tokens, fabric IDs, private hostnames, or personal entity IDs may appear in any commit.
- **Verification Before PR:** Run:
  - `python3 -m unittest discover -s tests -v`
  - `node --check www/lumen-dsp-core.js && node --check www/lumen-dsp-worklet.js && node --check www/ai-music-lights-card.js`
  - `node --test tests/test_card_dsp.mjs`
  - `python3 benchmarks/run_baseline.py && python3 benchmarks/lumen_bench.py`

## Responsible Security Disclosures

If you discover a security vulnerability, please contact `lotus-z-dev` privately rather than publishing exploit details in a public issue.
