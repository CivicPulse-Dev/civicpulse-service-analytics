"""Make sure the public dashboard only ever uses a synthetic database."""

import subprocess
import sys
import time
from pathlib import Path

from pipeline.synthetic_dev_db import is_verified_synthetic_dev_database

ROOT = Path(__file__).resolve().parent.parent


def ensure_synthetic_database(db_path, attempts=3, wait_seconds=2):
    """Build the synthetic database if needed. Return True only if verified."""
    command = [sys.executable, "-m", "pipeline.synthetic_dev_db", "--output", str(db_path)]
    for _ in range(attempts):
        if is_verified_synthetic_dev_database(db_path):
            return True
        try:
            subprocess.run(command, cwd=ROOT, check=True)
        except (subprocess.CalledProcessError, OSError):
            # Another visitor may be building it right now, so wait and recheck.
            time.sleep(wait_seconds)
    return is_verified_synthetic_dev_database(db_path)


