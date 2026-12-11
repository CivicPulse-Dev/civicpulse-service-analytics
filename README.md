# CivicPulse – Vidarbha Urja Vitaran Limited (Release 1.0)

Service analytics platform for Vidarbha Urja Vitaran Limited (VUVL), Nagpur.

## Team & Role Split

Agreed during our team call on **10 December 2026** and confirmed by all members:

| Role | Responsibility & Key Files | Team Member | Status |
| :--- | :--- | :--- | :--- |
| **Loader** | Data ingestion, PII removal & deduplication (`pipeline/ingest.py`) | **G Kula theja** | Confirmed |
| **Checks** | Validation rules, quarantine logs & tests (`pipeline/validate.py`, `tests/`) | **G Kula theja** | Confirmed |
| **Warehouse** | DuckDB SQL tables & feeder fault grouping (`sql/`, `pipeline/feeder_events.py`) | **Shailendra Dande** | Confirmed |
| **Measures** | Single-source metric & SLA formulas (`metrics/definitions.py`) | **Shailendra Dande** | Confirmed |
| **Dashboard** | Live Streamlit operations dashboard (`dashboard/app.py`) | **Sulav Singh Thakuri** | Confirmed |
| **Report** | Automated SoP statements & Management Findings Report (`pipeline/reports.py`, `docs/`) | **Sulav Singh Thakuri** *(or 4th member)* | Confirmed |
