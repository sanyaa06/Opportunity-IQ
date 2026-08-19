"""Root entry point for Naukri pipeline verification script."""
import os
import sys
from pathlib import Path

# Add opportunity-iq directory to python path and import main
root_dir = Path(__file__).resolve().parent
opp_iq_dir = root_dir / "opportunity-iq"
if str(opp_iq_dir) not in sys.path:
    sys.path.insert(0, str(opp_iq_dir))

from scripts.verify_naukri_pipeline import main

if __name__ == "__main__":
    main()
