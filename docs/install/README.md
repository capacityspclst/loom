# Installing Posterra

This guide walks you through installing Posterra from nothing to a working agent, one step at a time. Pick the page that matches where you are installing, follow it top to bottom, then go to [First steps](first-steps.md).

## Choose your path

| You have | Follow | Time | Cluster |
|---|---|---|---|
| A laptop or workstation (macOS or Linux, 16 GB+ RAM) | [Laptop or workstation](local.md) | 20 to 40 min | k3d, created for you |
| An NVIDIA DGX Spark with a free GPU | [DGX Spark](dgx-spark.md#a-spark-with-a-free-gpu) | 1 to 2 h (model download) | k3s, installed for you |
| A DGX Spark that already runs a vLLM server | [DGX Spark](dgx-spark.md#a-spark-that-already-runs-vllm) | 20 to 40 min | k3d, created for you |
| AKS or another Kubernetes cluster your organisation runs | [Kubernetes (enterprise)](kubernetes.md) | half a day | yours |

Not sure? Start with the laptop guide. Everything you learn there carries over: every path installs the same Helm chart, and only the values file changes.

## What you end up with

```mermaid
flowchart LR
    B([Your browser]) --> T[Ingress<br/>Traefik or your controller]
    T --> A[auth.&lt;domain&gt;<br/>Keycloak sign-in]
    T --> S[studio.&lt;domain&gt;<br/>Posterra Studio]
    T --> C[console.&lt;domain&gt;<br/>Admin console]
    T --> G[gateway.&lt;domain&gt;<br/>AI gateway]
    T --> L[traces.&lt;domain&gt;<br/>Langfuse]
    G --> M[(Models<br/>Ollama · vLLM · cloud)]
```

One Kubernetes namespace (`loom`) holds about 20 pods: sign-in, Studio, the console and its API, the gateway, traces, observability and the databases. Every URL is `<service>.<base domain>`. On a laptop the base domain is `loom.localtest.me`, a public name that always points at your own machine, so there is nothing to configure in DNS.

## The pages in this guide

1. [Laptop or workstation](local.md): the quickest way to try Posterra.
2. [DGX Spark](dgx-spark.md): local GPU models, or sharing a Spark that already serves a model.
3. [Kubernetes (enterprise)](kubernetes.md): your own cluster, TLS, Entra ID, managed databases.
4. [First steps](first-steps.md): sign in, check health, add people, connect a cloud model, build and publish a first agent.
5. [Upgrade, back up and remove](upgrade-and-remove.md).
6. [Troubleshooting](troubleshooting.md): the problems people actually hit, and the fix for each.

The reference for every profile and setting stays in [deploy/README.md](../../deploy/README.md).
