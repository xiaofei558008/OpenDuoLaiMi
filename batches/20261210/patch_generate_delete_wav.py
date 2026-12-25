#!/usr/bin/env python3
"""Patch 03_generate_pop.py to delete wav after mp3/opus encode to save disk."""
from pathlib import Path
p = Path("/root/autodl-tmp/opendoremi-autodl-pipeline/scripts/03_generate_pop.py")
t = p.read_text(encoding="utf-8")
needle = """        encode_audio(
            wav,
            mp3,
            opus,
            cfg[\"generate\"].get(\"encode_mp3_bitrate\", \"320k\"),
            cfg[\"generate\"].get(\"encode_opus_bitrate\", \"128k\"),
        )
"""
insert = needle + "        try:\n            wav.unlink(missing_ok=True)\n        except Exception:\n            pass\n"
if "wav.unlink" in t:
    print("already patched")
else:
    if needle not in t:
        raise SystemExit("needle not found")
    p.write_text(t.replace(needle, insert, 1), encoding="utf-8")
    print("patched ok")
