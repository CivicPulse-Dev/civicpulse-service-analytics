# Contributing to CivicPulse

All work in `https://github.com/CivicPulse-Dev/civicpulse-service-analytics` follows LogicVeda's collaborative engineering and individual attribution rules across the three active contributors (Shailendra Dande, G Kula Theja, and Sulav Singh Thakuri).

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
5. Obtain at least one independent teammate review (from a contributor other than the PR author) and ensure GitHub Actions CI passes before merging. Note: if the repository is temporarily private on a GitHub Free organization plan, GitHub-enforced branch protection rules may be unavailable until public or upgraded—follow this policy strictly by team discipline.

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
