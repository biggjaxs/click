"""Make Roxxe seat codes (for now, until the website hands them out after payment).

All codes from one run share a batch, so they belong to one company: the employee codes find the Roxxe of the
manager who typed a manager code from the same batch.

    python3 tools/make_seat_codes.py --managers 1 --employees 3
    python3 tools/make_seat_codes.py --batch K7QX --employees 2     (more codes for the same company)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pi-hub"))
from app import team  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--managers", type=int, default=1)
ap.add_argument("--employees", type=int, default=3)
ap.add_argument("--batch", default="", help="4 letters/digits from an earlier run, to add codes to that company")
a = ap.parse_args()
first = team.make_seat("manager" if a.managers else "employee", a.batch or None)
batch = team.verify_seat(first)["group"]
codes = [first] + [team.make_seat("manager", batch) for _ in range(max(0, a.managers - 1))] \
    + [team.make_seat("employee", batch) for _ in range(a.employees - (0 if a.managers else 1))]
print(f"Batch {batch}")
for c in codes:
    print(f"  {c}   {team.verify_seat(c)['seat']}")
