#!/usr/bin/env bash
# A teljes alkalmazás telepítése vagy frissítése Helm-mel.
# Használat:  ./deploy.sh
# Felülírható: RELEASE=webapp NAMESPACE=fxr1bi ./deploy.sh
set -euo pipefail

RELEASE="${RELEASE:-webapp}"
NAMESPACE="${NAMESPACE:-fxr1bi}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHART_DIR="${SCRIPT_DIR}/helm/webapp"

# 1. Helm telepítve van?
if ! command -v helm >/dev/null 2>&1; then
  echo "HIBA: a helm nincs telepítve vagy nincs a PATH-ban." >&2
  echo "Telepítés: https://helm.sh/docs/intro/install/" >&2
  exit 1
fi
echo ">> Helm: $(helm version --short)"

# A chart ellenőrzése telepítés előtt
helm lint "${CHART_DIR}"

# 2-3. Install, ha még nincs ilyen release; upgrade, ha már van
if helm status "${RELEASE}" --namespace "${NAMESPACE}" >/dev/null 2>&1; then
  echo ">> A(z) '${RELEASE}' release már létezik a(z) '${NAMESPACE}' namespace-ben -> upgrade"
  helm upgrade "${RELEASE}" "${CHART_DIR}" \
    --namespace "${NAMESPACE}" \
    --wait --timeout 5m
else
  echo ">> A(z) '${RELEASE}' release még nem létezik -> install"
  # 4. A namespace-t a Helm hozza létre (nem a chart része)
  helm install "${RELEASE}" "${CHART_DIR}" \
    --namespace "${NAMESPACE}" \
    --create-namespace \
    --wait --timeout 5m
fi

# 5. A release állapota
echo
helm status "${RELEASE}" --namespace "${NAMESPACE}"
echo
kubectl get all,configmap,hpa --namespace "${NAMESPACE}"
