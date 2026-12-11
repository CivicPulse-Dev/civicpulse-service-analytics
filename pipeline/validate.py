"""Week 2 extension point for structured docket validation and quarantine.

Scheduled for Week 2 using Pandera schemas and explicit reason codes.
See docs/design/DATA_QUALITY_RULES.md and docs/requirements/REQUIREMENTS.md (R4-R7) for the
proposed validation rules and quarantine contract.
"""

from pathlib import Path


def get_validation_contract() -> dict[str, str]:
    """Return metadata describing the planned Week 2 validation interface."""
    return {
        "stage": "validate",
        "status": "not_implemented_week1_placeholder",
        "target_milestone": "Week 2",
        "requirements": "R4, R5, R6, R7 (Pandera checks, reason codes, row reconciliation)",
    }


def validate_month(staged_path: Path, quarantine_dir: Path) -> None:
    """Validate staged docket records and route failures to quarantine (Week 2)."""
    raise NotImplementedError(
        "Week 2 deliverable: docket validation and quarantine are not yet implemented "
        f"(staged_path={staged_path}, quarantine_dir={quarantine_dir})."
    )
