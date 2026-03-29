"""Thin wrapper: delegates to `scout scan` Click subcommand."""

import subprocess
import sys

if __name__ == "__main__":
    sys.exit(subprocess.call(["scout", "scan"] + sys.argv[1:]))
