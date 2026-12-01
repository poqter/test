"""Refresh packaged calendar assets while retaining independent static URLs."""
import argparse
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]
CALENDAR = ROOT / "modules/activity/calendar_view"
FONT = "LINESeedKR-Bd.woff2"


def asset_pairs():
    for destination in (ROOT / "static" / FONT, CALENDAR / FONT):
        yield ROOT / "modules/shared/fonts" / FONT, destination
    for size in (192, 512):
        yield ROOT / "static" / f"calendar-icon-{size}.png", CALENDAR / f"pwa/calendar/brand-{size}.png"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Report differing copies without writing")
    args = parser.parse_args()
    for source, destination in asset_pairs():
        if args.check:
            if not destination.is_file() or source.read_bytes() != destination.read_bytes():
                raise SystemExit(f"Packaged asset differs: {destination.relative_to(ROOT)}")
        else:
            copyfile(source, destination)
