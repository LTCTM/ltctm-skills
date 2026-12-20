"""Make the skill script importable and keep test timestamps in UTC+08:00."""

import os
import sys
from pathlib import Path

os.environ.setdefault("EVIDENCE_CACHE_TZ", "Asia/Shanghai")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
