# fxr1bihw Helm chart

Deploys the complete two-tier homework application into one namespace:

| Template | Resource |
|---|---|
| `python-deployment.yaml` | Deployment `python-backend` (APP_MODE=server) |
| `python-service.yaml` | ClusterIP Service `python-backend` |
| `python-hpa.yaml` | HPA `python-hpa` (autoscaling/v2, CPU) |
| `nginx-configmap.yaml` | ConfigMap `nginx-config` (nginx.conf + index.html from `files/`) |
| `nginx-deployment.yaml` | Deployment `nginx-frontend` (official nginx image) |
| `nginx-service.yaml` | NodePort Service `nginx-frontend` |
| `load-generator-configmap.yaml` | ConfigMap `load-generator-config` |
| `load-generator-deployment.yaml` | Deployment `python-load-generator` (same image, APP_MODE=load-generator) |

The namespace is **not** part of the chart; it is created with `--create-namespace`.

## Install / upgrade / uninstall

```bash
helm lint ./helm/webapp
helm template webapp ./helm/webapp --namespace fxr1bi
./deploy.sh                                   # install or upgrade
helm upgrade webapp ./helm/webapp -n fxr1bi --set loadGenerator.config.requestInterval=5
helm uninstall webapp -n fxr1bi
```

## Main values

| Key | Default |
|---|---|
| `python.image.repository` / `python.image.tag` | `hunor645/python-homework` / `1.0` |
| `python.replicas` | `2` |
| `python.service.port` | `8081` |
| `python.resources` | requests 100m / 128Mi, limits 500m / 256Mi |
| `hpa.minReplicas` / `hpa.maxReplicas` / `hpa.targetCPUUtilizationPercentage` | `2` / `5` / `50` |
| `nginx.replicas` | `1` |
| `nginx.service.nodePort` | `31237` |
| `nginx.resources` | requests 50m / 64Mi, limits 250m / 128Mi |
| `loadGenerator.replicas` | `1` |
| `loadGenerator.resources` | requests 50m / 64Mi, limits 200m / 128Mi |
| `loadGenerator.config.requestInterval` | `1` |
| `loadGenerator.config.computeDuration` | `5` |
| `loadGenerator.config.concurrentRequests` | `3` |

Both Deployments that read a ConfigMap (`nginx-frontend`, `python-load-generator`) carry a
`checksum/config` annotation, so `helm upgrade` restarts them automatically when the configuration changes.

`files/index.html` is a copy of `../../nginx/index.html` (Helm can only read files inside the chart directory).
