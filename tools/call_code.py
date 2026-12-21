"""For the founder: the call code to read out at the end of a company's kickoff call.

Usage (from the click folder):
    python3 tools/call_code.py SWEETCRU-7K3Q-9XPA
The owner types this code in their Academy, which marks the kickoff call done.
"""
import hashlib
import re
import sys

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # the same as pi-hub/app/team.py


def call_code(join_code: str) -> str:
    norm = re.sub(r"[^A-Z0-9]", "", join_code.upper())
    h = hashlib.sha256(("roxxe-kickoff|" + norm).encode()).digest()
    return "".join(ALPHABET[b % len(ALPHABET)] for b in h[:6])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(call_code(sys.argv[1]))
