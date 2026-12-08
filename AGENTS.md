# Stat_obr Research Lab — team development

Repository: https://github.com/Timdudkin/Stat_obr_RESEARCH.

- Work in a unique task branch based on current `main`; never push directly to `main`, force-push, create release tags, publish releases or merge your own PR.
- Inspect the existing code before changing it. Limit the diff to the requested task. Preserve statistical correctness, existing data and compatibility with Windows, Linux and macOS.
- Run `python -m pip install -r backend/requirements-dev.txt`, `python -m pytest backend/tests scripts/test_updates.py`, `npm --prefix frontend install --no-audit --no-fund`, `npm --prefix frontend run build`, and add regression tests. When relevant run `python scripts/package_release.py` and `python -m pytest scripts/test_release_smoke.py -v`.
- Never commit real research data, credentials, venvs, caches or user workspaces. Review staged changes and report actual results, including skips and failures. Do not change stable version numbers without owner approval.
- Push only your own feature/fix/refactor/docs/experiment branch and create a PR targeting main. If direct GitHub access is unavailable, provide a patch against a precise base commit and ask the developer to run `scripts/SUBMIT_CHANGES.bat` after applying the patch to their clone.
- Preview builds are executable code: only the owner may approve reviewed commits for distribution, and stable release tags require owner authorization. No raw-branch download in the application.
