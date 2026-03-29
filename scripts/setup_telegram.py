"""Thin wrapper: delegates to `scout setup-telegram` Click subcommand."""

import subprocess
import sys

if __name__ == "__main__":
    sys.exit(subprocess.call(["scout", "setup-telegram"] + sys.argv[1:]))
