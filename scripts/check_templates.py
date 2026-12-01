#!/usr/bin/env python3
"""Check the starter templates (deploy/helm/loom/flows/*.json):

- every template only uses components in the default approved Studio catalog
  (platform-api/loom_platform/routers/studio.py),
- Posterra components carry the current code from deploy/helm/loom/studio/components,
  so Studio doesn't flag them as outdated (run scripts/build_templates.py),
- links survive loading in Studio: a link from a node whose outputs share one
  handle must come from the node's selected output, or Studio drops it.
"""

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
COMPONENTS = ROOT / "deploy/helm/loom/studio/components"
LOOM_FILES = {
    "ext:loom:LoomModelComponent@extra": "loom_model.py",
    "ext:loom:LoomKnowledgeComponent@extra": "loom_knowledge.py",
    "ext:loom:LoomAgentCallComponent@extra": "loom_agent_call.py",
    "ext:loom:LoomConnectorComponent@extra": "loom_connector.py",
}


def problems(flow: dict) -> list[str]:
    out = []
    nodes = {n["id"]: n for n in flow["data"]["nodes"]}
    for n in nodes.values():
        name = LOOM_FILES.get(n["data"].get("type", ""))
        if name and n["data"]["node"]["template"]["code"]["value"] != (COMPONENTS / name).read_text():
            out.append(f"{n['id']} has outdated code for {name}")
    for e in flow["data"]["edges"]:
        src = nodes[e["source"]]["data"]
        outputs = src["node"].get("outputs") or []
        name = e["data"]["sourceHandle"]["name"]
        shared = len(outputs) > 1 and not any(o.get("group_outputs") for o in outputs)
        selected = src.get("selected_output") or (outputs[0]["name"] if outputs else None)
        if shared and name != selected:
            out.append(f"link {e['source']}.{name} -> {e['target']} is dropped by Studio (selected output: {selected})")
    return out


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
    elif issues := problems(flow):
        print(f"{path.name}: " + "; ".join(issues))
        failed = True
    else:
        print(f"{path.name}: ok ({len(used)} components)")
sys.exit(1 if failed else 0)
