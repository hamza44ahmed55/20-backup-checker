#!/usr/bin/env python3
"""Run the checker: python3 run_backup_check.py snapshot|check|duplicates"""

import sys

from backupcheck.cli import main

if __name__ == "__main__":
    sys.exit(main())
