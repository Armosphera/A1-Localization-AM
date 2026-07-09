#!/usr/bin/env python3
"""Validate Armenian Software / Armsoft daily journal exports in CSV, XML, or XLSX.

This is the v0.4 multi-format CLI. It wraps libs/a1_finance_import and keeps
source-system files outside Odoo until they pass validation.
"""
from __future__ import annotations

from a1_finance_import.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
