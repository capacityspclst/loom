"""Platform health: every component, pods, and node CPU/memory (unified memory on a DGX Spark)."""

from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any

import httpx
from fastapi import APIRouter, Depends

from ..adapters.kube import KubeError
from ..auth import Principal, require_admin
from ..config import Settings, get_settings
from ..deps import adapters

router = APIRouter(prefix="/api/health", tags=["health"])

_UNITS = {"Ki": 1024, "Mi": 1024**2, "Gi": 1024**3, "Ti": 1024**4, "K": 1000, "M": 1000**2, "G": 1000**3}


def parse_bytes(q: str | None) -> int:
    if not q:
        return 0
    m = re.match(r"^([0-9.]+)([A-Za-z]*)$", q)
    if not m:
        return 0
    return int(float(m.group(1)) * _UNITS.get(m.group(2), 1))


def parse_cpu(q: str | None) -> float:
    """CPU quantity in cores."""
    if not q:
        return 0.0
    if q.endswith("n"):
        return int(q[:-1]) / 1e9
    if q.endswith("u"):
        return int(q[:-1]) / 1e6
    if q.endswith("m"):
        return int(q[:-1]) / 1000
    return float(q)


async def _probe(target: dict[str, Any]) -> dict[str, Any]:
    started = time.monotonic()
    out = {"name": target["name"], "kind": target.get("kind", ""), "status": "down", "detail": "", "latency_ms": None}
    try:
        async with httpx.AsyncClient(timeout=5) as c:
            r = await c.get(target["url"])
        out["latency_ms"] = round((time.monotonic() - started) * 1000)
        if r.status_code < 400:
            out["status"] = "up"
            if target.get("kind") == "ollama":
                out["detail"] = f"Ollama {r.json().get('version', '')}"
        else:
            out["detail"] = f"HTTP {r.status_code}"
    except Exception as exc:  # noqa: BLE001
        out["detail"] = exc.__class__.__name__
    return out


@router.get("")
async def health(settings: Settings = Depends(get_settings), _: Principal = Depends(require_admin)) -> dict[str, Any]:
    targets = json.loads(settings.health_targets or "[]")
    probes = await asyncio.gather(*(_probe(t) for t in targets))
    kube = adapters().kube
    nodes_out: list[dict[str, Any]] = []
    pods_out: list[dict[str, Any]] = []
    workloads: dict[str, dict[str, Any]] = {}
    error = ""
    if kube.available:
        try:
            nodes, node_metrics, pods, pod_metrics, deps, sts = await asyncio.gather(
                kube.nodes(),
                kube.node_metrics(),
                kube.pods(),
                kube.pod_metrics(),
                kube.deployments(),
                kube.statefulsets(),
            )
            usage = {m["metadata"]["name"]: m.get("usage", {}) for m in node_metrics}
            for n in nodes:
                name = n["metadata"]["name"]
                cap = n["status"].get("capacity", {})
                alloc = n["status"].get("allocatable", {})
                info = n["status"].get("nodeInfo", {})
                u = usage.get(name, {})
                gpu_cap = int(cap.get(settings.gpu_resource, 0) or 0)
                nodes_out.append(
                    {
                        "name": name,
                        "ready": any(
                            c["type"] == "Ready" and c["status"] == "True" for c in n["status"].get("conditions", [])
                        ),
                        "arch": info.get("architecture"),
                        "kubelet": info.get("kubeletVersion"),
                        "os": info.get("osImage"),
                        "cpu_cores": parse_cpu(cap.get("cpu")),
                        "cpu_used_cores": round(parse_cpu(u.get("cpu")), 2) if u else None,
                        "memory_bytes": parse_bytes(cap.get("memory")),
                        "memory_allocatable_bytes": parse_bytes(alloc.get("memory")),
                        "memory_used_bytes": parse_bytes(u.get("memory")) if u else None,
                        "gpus": gpu_cap,
                    }
                )
            pmem = {
                m["metadata"]["name"]: sum(
                    parse_bytes(c.get("usage", {}).get("memory")) for c in m.get("containers", [])
                )
                for m in pod_metrics
            }
            for p in pods:
                meta, st = p["metadata"], p.get("status", {})
                cs = st.get("containerStatuses") or []
                waiting = next(
                    (
                        (c.get("state") or {}).get("waiting", {}).get("reason")
                        for c in cs
                        if (c.get("state") or {}).get("waiting")
                    ),
                    None,
                )
                pods_out.append(
                    {
                        "name": meta["name"],
                        "component": meta.get("labels", {}).get("app.kubernetes.io/component", ""),
                        "phase": st.get("phase"),
                        "ready": bool(cs) and all(c.get("ready") for c in cs),
                        "restarts": sum(c.get("restartCount", 0) for c in cs),
                        "reason": waiting or "",
                        "memory_bytes": pmem.get(meta["name"]),
                        "images": sorted({c.get("image", "") for c in p.get("spec", {}).get("containers", [])}),
                        "started": st.get("startTime"),
                    }
                )
            for w in [*deps, *sts]:
                comp = w["metadata"].get("labels", {}).get("app.kubernetes.io/component", w["metadata"]["name"])
                want = w["spec"].get("replicas", 1)
                ready = w.get("status", {}).get("readyReplicas", 0) or 0
                image = (w["spec"]["template"]["spec"]["containers"] or [{}])[0].get("image", "")
                workloads[comp] = {
                    "component": comp,
                    "name": w["metadata"]["name"],
                    "ready": ready,
                    "desired": want,
                    "image": image,
                    "version": image.rsplit(":", 1)[-1] if ":" in image else "",
                }
        except KubeError as exc:
            error = str(exc)
    return {
        "components": probes,
        "workloads": sorted(workloads.values(), key=lambda w: w["component"]),
        "nodes": nodes_out,
        "pods": sorted(pods_out, key=lambda p: p["name"]),
        "kubernetes": {"available": kube.available, "error": error, "namespace": settings.namespace},
    }
