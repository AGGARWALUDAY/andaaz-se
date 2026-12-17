"""Conservative pre-action frame selection on the source clock."""
from bisect import bisect_right
import re
import subprocess


PTS = re.compile(r"\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:([\d.eE+-]+)")
CUE_LOOKBACK_MS = 2_000


def detect_cuts(source):
    """Return timestamps of the first frames detected after hard cuts."""
    result = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(source), "-map", "0:v:0",
         "-vf", r"scale=320:-2,select=gt(scene\,0.25),showinfo", "-an", "-f", "null", "-"],
        capture_output=True, text=True, check=True, timeout=90,
    )
    return sorted({round(float(timestamp) * 1000) for timestamp in PTS.findall(result.stderr)})


def batch_frames(samples, cuts):
    return {key: {"id": key, "timestamp_ms": ms, "shot": f"shot-{bisect_right(cuts, ms)}"}
            for key, ms, _ in samples}


def cue_allowed(action, candidate):
    if candidate is None or action["shot"] != candidate["shot"]:
        return False
    gap = action["timestamp_ms"] - candidate["timestamp_ms"]
    return 0 < gap <= CUE_LOOKBACK_MS
