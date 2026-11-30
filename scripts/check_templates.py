#!/usr/bin/env python3
"""Check that every starter template only uses components in the default
approved Studio catalog (platform-api/loom_platform/routers/studio.py)."""

from __future__ import annotations

import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
studio = ast.parse((ROOT / "platform-api/loom_platform/routers/studio.py").read_text())
catalog = next(
    ast.literal_eval(node.value)
    for node in ast.walk(studio)
    if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", "") == "DEFAULT_CATALOG"
)
allowed = set(catalog["components"])
failed = False
for path in sorted((ROOT / "deploy/helm/loom/flows").glob("*.json")):
    flow = json.loads(path.read_text())
    used = {n["data"]["type"] for n in flow["data"]["nodes"] if n.get("type") == "genericNode"}
    bad = sorted(t for t in used if t not in allowed and not t.startswith("ext:loom:"))
    key = flow["name"].lower().replace(" ", "_")
    if bad:
        print(f"{path.name}: not in the approved catalog: {', '.join(bad)}")
        failed = True
    elif key not in catalog["templates"]:
        print(f"{path.name}: template {key} is not approved by default")
        failed = True
    else:
        print(f"{path.name}: ok ({len(used)} components)")
sys.exit(1 if failed else 0)
