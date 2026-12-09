"""Test-wide configuration: repository import path and the hypothesis profile.

Property tests here write real files, so the default 200 ms per-example deadline
measures disk latency and fails under load. The deadline is disabled for every
profile: the properties assert invariants, not timings.
"""

from __future__ import annotations

import sys
from pathlib import Path

from hypothesis import settings

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

settings.register_profile("sonda", deadline=None)
settings.load_profile("sonda")
