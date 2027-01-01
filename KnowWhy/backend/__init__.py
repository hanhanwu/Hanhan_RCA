"""Local operator bridge to the retail RCA packages."""

import os
import sys
from pathlib import Path

UI = Path(__file__).resolve().parents[1]
RCA = UI.parent / "RCA_v2"
STORE = RCA / "retail-store"
ENV = RCA / "environments"
STATE = UI / ".operator"
WORK = RCA / "output/working"
ARCHIVE = RCA / "output/2026-12-30T05-49-09.388520Z"
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
sys.path[:0] = [str(STORE), str(ENV)]
