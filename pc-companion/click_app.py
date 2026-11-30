"""Entry point for the packaged Roxxe app (Roxxe.app / Roxxe.exe)."""
import sys

from companion.app import main

if __name__ == "__main__":
    sys.exit(main())
