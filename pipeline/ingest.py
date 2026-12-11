"""Week 2 extension point for idempotent monthly docket ingestion.

Scheduled for Week 2 (Milestone: one month loaded end to end by Day 9,
all twelve months loaded by Day 13). See docs/design/WAREHOUSE_DESIGN.md and
docs/requirements/REQUIREMENTS.md (R1-R3) for the planned contract.
"""

from pathlib import Path


def get_ingestion_contract() -> dict[str, str]:
    """Return metadata describing the planned Week 2 ingestion interface."""
    return {
        "stage": "ingest",
        "status": "not_implemented_week1_placeholder",
        "target_milestone": "Week 2",
        "requirements": "R1, R2, R3 (idempotent monthly load and run logging)",
    }


def ingest_month(source_path: Path, month_label: str) -> None:
    """Ingest a single monthly CSV export into staging (Week 2 implementation)."""
    raise NotImplementedError(
        "Week 2 deliverable: monthly docket ingestion is not yet implemented "
        f"(requested month={month_label}, source={source_path})."
    )
