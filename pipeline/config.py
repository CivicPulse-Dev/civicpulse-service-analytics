"""Central configuration and metadata for the CivicPulse Phase 1 pipeline."""

from dataclasses import dataclass
from pathlib import Path

APP_NAME = "CivicPulse"
PROJECT_TITLE = "Phase 1: Data Foundation and Service Analytics"
RELEASE_VERSION = "v1.0.0"

REQUIRED_PYTHON_VERSION: tuple[int, int] = (3, 11)
CORE_DEPENDENCIES: tuple[str, ...] = (
    "duckdb",
    "pandas",
    "pyarrow",
    "pandera",
    "streamlit",
)

DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class WorkspacePaths:
    """Resolved workspace directory paths for the Phase 1 data pipeline."""

    project_root: Path
    data_dir: Path
    raw_dir: Path
    clean_dir: Path
    quarantine_dir: Path
    warehouse_dir: Path
    sql_dir: Path

    @classmethod
    def from_root(cls, project_root: Path | None = None) -> "WorkspacePaths":
        """Build workspace paths rooted at ``project_root``."""
        root = (project_root or DEFAULT_PROJECT_ROOT).resolve()
        data_dir = root / "data"
        return cls(
            project_root=root,
            data_dir=data_dir,
            raw_dir=data_dir / "raw",
            clean_dir=data_dir / "clean",
            quarantine_dir=data_dir / "quarantine",
            warehouse_dir=data_dir / "warehouse",
            sql_dir=root / "sql",
        )

    def required_data_dirs(self) -> tuple[tuple[str, Path], ...]:
        """Return named data directories required by the pipeline."""
        return (
            ("data/raw", self.raw_dir),
            ("data/clean", self.clean_dir),
            ("data/quarantine", self.quarantine_dir),
            ("data/warehouse", self.warehouse_dir),
        )
