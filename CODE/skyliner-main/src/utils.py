import logging
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)

def parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if ts is None:
        return None
    try:
        if ts.endswith("Z"):
            ts = ts.replace("Z", "+00:00")
        if "." in ts:
            main, rest = ts.split(".", 1)
            frac, tz = rest[:6], rest[6:]
            ts = f"{main}.{frac}{tz}"
        return datetime.fromisoformat(ts)
    except Exception as e:
        logger.warning(f"Could not parse timestamp: {ts} - {e}")
        return None