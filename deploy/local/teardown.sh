#!/usr/bin/env bash
# Remove the local Posterra install.
#   ./deploy/local/teardown.sh           # remove Posterra, keep its data
#   ./deploy/local/teardown.sh --purge   # also delete the data
#
# k3d: deletes the k3d cluster; data stays in ~/.loom/storage unless --purge.
# k3s (DGX Spark): uninstalls the Posterra release; volumes stay unless --purge
#   (which deletes the namespace and its volumes). k3s itself stays installed;
#   remove it with /usr/local/bin/k3s-uninstall.sh if you want it gone.
# Models pulled into Ollama on the host are never touched.
set -euo pipefail
CLUSTER_NAME="${CLUSTER_NAME:-loom}"
NAMESPACE="${NAMESPACE:-loom}"
RELEASE="${RELEASE:-loom}"
LOOM_DATA_DIR="${LOOM_DATA_DIR:-$HOME/.loom/storage}"
PURGE=0; [[ "${1:-}" == "--purge" ]] && PURGE=1

confirm() { read -r -p "$1 [y/N] " a; [[ "$a" =~ ^[Yy]$ ]]; }

if command -v k3d >/dev/null 2>&1 && k3d cluster list "$CLUSTER_NAME" >/dev/null 2>&1; then
  k3d cluster delete "$CLUSTER_NAME"
  if [[ $PURGE == 1 ]] && confirm "Delete all Posterra data in $LOOM_DATA_DIR?"; then
    # Volumes were written by container users; docker removes them without sudo.
    docker run --rm -v "$LOOM_DATA_DIR:/data" docker.io/library/busybox:1.37 sh -c 'rm -rf /data/*'
    rmdir "$LOOM_DATA_DIR" 2>/dev/null || true
    echo "Data deleted."
  else
    echo "Data kept in $LOOM_DATA_DIR (a new bootstrap reuses it)."
  fi
elif command -v k3s >/dev/null 2>&1; then
  export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/loom-k3s.yaml}"
  helm uninstall "$RELEASE" -n "$NAMESPACE" || true
  if [[ $PURGE == 1 ]] && confirm "Delete namespace $NAMESPACE with all Posterra data and downloaded models?"; then
    kubectl delete namespace "$NAMESPACE"
    echo "Data deleted."
  else
    echo "Volumes and the loom-secrets Secret kept in namespace $NAMESPACE (a new bootstrap reuses them)."
  fi
else
  echo "No Posterra cluster found."
fi
