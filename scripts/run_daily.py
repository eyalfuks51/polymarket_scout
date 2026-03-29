"""Thin wrapper: delegates to `scout run-daily` Click subcommand."""

import subprocess
import sys

if __name__ == "__main__":
    sys.exit(subprocess.call(["scout", "run-daily"] + sys.argv[1:]))
