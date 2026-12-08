# Contributing to CivicPulse

All work in `civicpulse-service-analytics` follows LogicVeda's collaborative engineering and individual attribution rules.

## Branching and Pull Requests

1. Protect `main`; **never commit directly to `main`**.
2. Create a short-lived task branch from `main` using your own GitHub account:
   - `task/week1-project-setup`
   - `task/data-ingestion`
   - `task/data-validation`
   - `task/warehouse`
   - `task/metrics`
   - `task/dashboard-reporting`
3. Make small, meaningful commits reflecting your own work. Never impersonate another contributor, rewrite shared history, or force-push `main`.
4. Open a pull request using [.github/pull_request_template.md](.github/pull_request_template.md).
5. Obtain at least one teammate review and ensure CI passes before merging.

## Verification Before Opening a Pull Request

Run locally inside `.venv`:

```bash
python --version
python -m pip check
python -m pipeline
python -m pytest -q
git status
```

## Data Privacy Checklist

Before staging or pushing any commit, verify with `git status` and `git diff --cached`:

- No raw client exports, `.zip` archives, or confidential PDFs are staged.
- No personal data (`CONSUMER_NAME`, `CONTACT`) appears in fixtures, tests, logs, or docs.
- Automated tests pass using synthetic non-PII fixtures only.
