# Kubernetes homework – two-tier web application with Nginx, Python, HPA and Helm

| | |
|---|---|
| Student (Neptun) | **FXR1BI** |
| Namespace | `fxr1bi` |
| Python image | [`hunor645/python-homework`](https://hub.docker.com/r/hunor645/python-homework) tags `1.0`, `2.0` |
| Backend Service port (RandomPort-1) | `8081` |
| Frontend NodePort (RandomPort-2) | `31237` |
| Helm chart / release | chart `fxr1bihw` in `helm/webapp`, release `webapp` |
| Cluster | course cluster, Kubernetes v1.30.14, 1 control plane + 4 workers, metrics-server installed |

All terminal outputs referenced below are in [`docs/outputs/`](docs/outputs), screenshots in [`docs/screenshots/`](docs/screenshots).

## Repository layout

```
kubernetes-homework/
├── python-app/                 Flask backend + load generator (one image, two modes)
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── nginx/                      Nginx reverse-proxy config and HTML page
│   ├── index.html
│   └── nginx.conf
├── k8s/                        Plain Kubernetes manifests (used before Helm)
├── helm/webapp/                Helm chart (all resources, configurable via values.yaml)
│   ├── Chart.yaml
│   ├── values.yaml
│   ├── files/index.html
│   ├── templates/
│   └── README.md
├── docs/outputs/               Terminal outputs of the experiments
├── docs/screenshots/           Screenshots
├── deploy.sh                   Install-or-upgrade script (Helm)
├── README.md
└── README.txt                  Fault-tolerance explanations (assignment part 7.3)
```

---

## 1. Application overview

| Component | Kubernetes objects | Role |
|---|---|---|
| **Nginx frontend** | Deployment `nginx-frontend` (1 replica), NodePort Service `nginx-frontend`, ConfigMap `nginx-config` | Serves the HTML page on `/` and reverse-proxies `/api/*` and `/health` to the backend |
| **Python backend** | Deployment `python-backend` (2–5 replicas), ClusterIP Service `python-backend`, HPA `python-hpa` | Flask API served by gunicorn (1 worker, 8 threads) |
| **Load generator** | Deployment `python-load-generator` (1 replica), ConfigMap `load-generator-config` | Same image as the backend, `APP_MODE=load-generator`; sends concurrent `/api/compute` requests to the backend Service |

Backend endpoints:

| Endpoint | Response |
|---|---|
| `/api/message` | `{"message": "Hello from Python!", "application": "Kubernetes homework"}` (`Hello from Python 2.0!` in image 2.0) |
| `/api/info` | `{"hostname": "<pod name>", "version": "<APP_VERSION>"}` – hostname from `socket.gethostname()` |
| `/api/compute?seconds=N` | Counts prime numbers for N seconds (default 5, capped at 15) and returns `hostname`, `execution_time`, `calculation`, `result` |
| `/health` | HTTP 200 `{"status": "ok"}`, used by the readiness and liveness probes |

## 2. Architecture

```mermaid
flowchart TB
    client["Browser / curl<br/>http://&lt;node-ip&gt;:31237"]

    subgraph ns["namespace: fxr1bi"]
        direction TB
        nsvc["Service nginx-frontend<br/>NodePort 80 → 31237"]
        nginx["Deployment nginx-frontend<br/>1 replica · nginx:1.27"]
        ncm[("ConfigMap nginx-config<br/>nginx.conf + index.html")]

        psvc["Service python-backend<br/>ClusterIP :8081 → 5000"]
        py["Deployment python-backend<br/>2–5 replicas · APP_MODE=server"]
        hpa["HPA python-hpa<br/>CPU 50%, min 2, max 5"]

        lg["Deployment python-load-generator<br/>1 replica · APP_MODE=load-generator"]
        lcm[("ConfigMap load-generator-config")]
    end

    client --> nsvc --> nginx
    ncm -. mounted as files .-> nginx
    nginx -- "http://python-backend:8081 (Service DNS)" --> psvc
    lg -- "http://python-backend:8081/api/compute" --> psvc
    lcm -. envFrom .-> lg
    psvc --> py
    hpa -. scales .-> py
```

- Nginx and the load generator reach the backend only through the Service DNS name `python-backend` (same namespace). No Pod IP is used anywhere.
- The load generator talks to the backend Service directly, independently of Nginx.
- The node IPs (`10.254.x.x`) are only reachable from the jump host. For the browser screenshots an SSH tunnel was used:
  `ssh -i kulcs.pem -N -L 8080:10.254.0.88:31237 kube@130.127.132.222` → `http://localhost:8080`.

## 3. Docker image creation

The Dockerfile (`python-app/Dockerfile`) uses the official `python:3.12-slim` image, installs `requirements.txt` (Flask, gunicorn, requests) in a separate cached layer, copies `app.py`, runs as a non-root user and exposes port 5000.

The mode is selected with the `APP_MODE` environment variable (default `server`):

| `APP_MODE` | Behaviour |
|---|---|
| `server` | `exec gunicorn -b 0.0.0.0:5000 --workers 1 --threads 8 app:app` |
| `load-generator` | Reads `BACKEND_URL`, `REQUEST_INTERVAL`, `COMPUTE_DURATION`, `CONCURRENT_REQUESTS` from the environment and runs the request loop forever |

Build, test and push (PowerShell on the workstation; the jump host has no Docker):

```powershell
cd python-app
docker build -t hunor645/python-homework:1.0 .
docker run --rm -p 5000:5000 hunor645/python-homework:1.0
curl.exe http://localhost:5000/api/info
curl.exe "http://localhost:5000/api/compute?seconds=100"   # -> execution_time 15.0 (cap works)
docker push hunor645/python-homework:1.0
```

Version 2.0 (changed `/api/message`) was built and pushed the same way with tag `2.0`. `latest` is not used.

## 4. Kubernetes deployment (plain manifests)

The `k8s/` directory contains the manifests used before Helm:

| File | Resource |
|---|---|
| `namespace.yaml` | Namespace `fxr1bi` |
| `python-deployment.yaml` | Deployment `python-backend`: 2 replicas, port 5000, `APP_MODE=server`, readiness and liveness probes on `/health`, CPU 100m/500m, memory 128Mi/256Mi, rolling update with `maxUnavailable: 0` |
| `python-service.yaml` | ClusterIP Service `python-backend`, port 8081 → 5000 |
| `python-hpa.yaml` | HPA `python-hpa` (autoscaling/v2) |
| `nginx-configmap.yaml` | ConfigMap `nginx-config` (`nginx.conf`, `index.html`) |
| `nginx-deployment.yaml` | Deployment `nginx-frontend`: official `nginx:1.27`, CPU 50m/250m, memory 64Mi/128Mi; the ConfigMap is mounted to `/etc/nginx/conf.d/default.conf` and `/usr/share/nginx/html/index.html` |
| `nginx-service.yaml` | NodePort Service `nginx-frontend`, 80 → 80, nodePort 31237 |
| `load-generator-configmap.yaml` | ConfigMap `load-generator-config` |
| `load-generator-deployment.yaml` | Deployment `python-load-generator`: same image, `APP_MODE=load-generator`, `envFrom` the ConfigMap, CPU 50m/200m, memory 64Mi/128Mi |

> The files in `k8s/` reflect the state **after** the update experiment of assignment part 8.2 (image `2.0`, HTML page version 2). The Helm chart starts again from image `1.0` as required.

Deployment (on the jump host):

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/python-deployment.yaml -f k8s/python-service.yaml -f k8s/python-hpa.yaml
kubectl apply -f k8s/nginx-configmap.yaml -f k8s/nginx-deployment.yaml -f k8s/nginx-service.yaml
kubectl apply -f k8s/load-generator-configmap.yaml -f k8s/load-generator-deployment.yaml
kubectl get all -n fxr1bi
```

Before switching to Helm, the namespace was deleted (`kubectl delete namespace fxr1bi`), because Helm refuses to adopt resources it did not create.

## 5. Load generation

The load generator uses `requests` and a `ThreadPoolExecutor`. In every batch it sends `CONCURRENT_REQUESTS` parallel `GET $BACKEND_URL/api/compute?seconds=$COMPUTE_DURATION` requests, waits for all of them, logs status code, backend hostname and execution time (or the connection error), then sleeps `REQUEST_INTERVAL` seconds, forever.

| Parameter (ConfigMap key) | Meaning | Initial value |
|---|---|---|
| `BACKEND_URL` | Backend Service URL | `http://python-backend:8081` |
| `REQUEST_INTERVAL` | Pause between batches, seconds | `1` |
| `COMPUTE_DURATION` | `seconds` parameter of each request | `5` |
| `CONCURRENT_REQUESTS` | Parallel requests per batch | `3` |

Environment variables from a ConfigMap are read only when the container starts. With plain manifests, every change was followed by `kubectl rollout restart deployment/python-load-generator -n fxr1bi`. The first log line of the new Pod shows the values in use, for example:

```
INFO Load generator: url=http://python-backend:8081 interval=20.0 duration=1.0 concurrency=1
```

### Experiments

| Experiment | DURATION / CONCURRENT / INTERVAL | Measured HPA target | Backend replicas | Output |
|---|---|---|---|---|
| Low | 1 / 1 / 20 | `15%/50%` | 2 | [`07-low-load.txt`](docs/outputs/07-low-load.txt) |
| Medium | 2 / 2 / 20 | `60%/50%`, backends at 69m and 52m | 2 → 3 | [`08-medium-load.txt`](docs/outputs/08-medium-load.txt) |
| High | 10 / 10 / 1 | `323%/50%`, backends at 393–472m | 5 (maximum) | [`10-high-load.txt`](docs/outputs/10-high-load.txt) |

Why these values: one running `/api/compute` request keeps a backend at its 500m limit, which is 500% of its 100m request. The average has to stay below 50m per Pod (50% of the request) for the HPA not to scale, so the low and medium experiments use short, infrequent requests.

## 6. Resource management

| Component | CPU request | CPU limit | Memory request | Memory limit |
|---|---|---|---|---|
| Python backend | 100m | 500m | 128Mi | 256Mi |
| Nginx frontend | 50m | 250m | 64Mi | 128Mi |
| Load generator | 50m | 200m | 64Mi | 128Mi |

Monitoring commands: `kubectl top pods -n fxr1bi`, `kubectl top nodes` ([`06-top-idle.txt`](docs/outputs/06-top-idle.txt), [`10-high-load.txt`](docs/outputs/10-high-load.txt), [`11-top-nodes.txt`](docs/outputs/11-top-nodes.txt)).

Under high load:

```
NAME                                     CPU(cores)   MEMORY(bytes)
nginx-frontend-7977fdbc78-trvgk          1m           7Mi
python-backend-5ff756c77b-dfmhg          411m         38Mi
python-backend-5ff756c77b-sxrj9          404m         38Mi
python-backend-5ff756c77b-tl69v          393m         38Mi
python-backend-5ff756c77b-xxt6w          472m         38Mi
python-load-generator-5897955797-pt29g   2m           30Mi
```

**1. What is the difference between CPU requests and CPU limits?**
The request is the amount of CPU reserved for the container. The scheduler places a Pod only on a node that still has that much unreserved CPU, and under contention the container is guaranteed at least that share. The limit is the maximum the container may use; it is enforced by the kernel (CFS quota).

**2. What happens when a container tries to consume more CPU than its limit?**
It is throttled: within every 100 ms period it may run only for its quota (50 ms for 500m) and then waits. The container keeps running but slower. It is not killed. This is visible above: the backends stay at or below about 500m even though the prime calculation would use a full core.

**3. What happens when a container exceeds its memory limit?**
Memory cannot be throttled, so the kernel OOM killer terminates the process. The container status becomes `OOMKilled` and the kubelet restarts it according to the `restartPolicy`, which can lead to `CrashLoopBackOff` if it keeps happening.

**4. Why are CPU requests important for HPA?**
The HPA's `Utilization` target is a percentage of the request: utilization = actual usage / request. Without a CPU request the HPA cannot compute utilization and reports `<unknown>`. The request also decides how sensitive scaling is: with a 100m request, 50% means 50m per Pod.

**5. Which component should consume most of the CPU during the high-load experiment?**
The Python backend, because it performs the calculation. In the measurement the backends used 393–472m each, while the load generator used 2m (it mostly waits for responses) and Nginx 1m (it is not on the load generator's path at all).

## 7. Horizontal Pod Autoscaler

`k8s/python-hpa.yaml` (and the Helm template `python-hpa.yaml`): `autoscaling/v2`, target Deployment `python-backend`, `minReplicas: 2`, `maxReplicas: 5`, CPU `averageUtilization: 50`.

The HPA computes `desiredReplicas = ceil(currentReplicas × currentUtilization / targetUtilization)`, then clamps the result to [2, 5]. For example, with 2 replicas at 323%: `ceil(2 × 323 / 50) = 13`, clamped to **5**. A 10% tolerance prevents scaling for small deviations, and scale-down waits for a 5-minute stabilization window so that the replica count does not oscillate.

| Experiment | What happened | Evidence |
|---|---|---|
| A – minimum replicas | Low load: `cpu: 15%/50%`, 2 replicas | [`07-low-load.txt`](docs/outputs/07-low-load.txt) |
| B – scale up | Medium load: 2 → 3. High load: 3 → 4 → 5, and it stopped at 5 although the formula asked for more (`cpu: 323%/50%`, `REPLICAS 5`). Repeated with the Helm release, watched every 15 s: 2 replicas at `1%`, then `297%` → **4** replicas 15 s later → **5** replicas after another 15 s, and it stayed at 5 for the rest of the run at 297–406% | [`10-high-load.txt`](docs/outputs/10-high-load.txt), [`09b-hpa-scale-up-watch.txt`](docs/outputs/09b-hpa-scale-up-watch.txt), screenshots 04 and 04b |
| C – scale down | After switching back to low load, the CPU dropped to a few percent within about a minute (`363% → 38% → 4%`) while the replica count stayed at 5 for the stabilization window, then went back to 2 | [`09-hpa-watch.txt`](docs/outputs/09-hpa-watch.txt), [`12-hpa-describe.txt`](docs/outputs/12-hpa-describe.txt), screenshots 05 and 06 |

HPA events (`kubectl describe hpa python-hpa -n fxr1bi`):

```
New size: 3; reason: cpu resource utilization (percentage of request) above target
New size: 4; reason: cpu resource utilization (percentage of request) above target
New size: 5; reason: cpu resource utilization (percentage of request) above target
New size: 4; reason: All metrics below target
New size: 3; reason: All metrics below target
New size: 2; reason: All metrics below target
```

Final condition: `ScalingLimited True TooFewReplicas – the desired replica count is less than the minimum replica count`. At low load the HPA would go below 2, but `minReplicas` keeps it at 2.

## 8. Fault tolerance

### Python backend Pod deleted ([`13-python-recovery.txt`](docs/outputs/13-python-recovery.txt), [`14-python-during-delete.txt`](docs/outputs/14-python-during-delete.txt))

```bash
kubectl delete pod python-backend-5ff756c77b-4jh2b -n fxr1bi
```

- The ReplicaSet immediately created a replacement (`twzg7`): `Pending → ContainerCreating → 0/1 Running → 1/1 Running` in about 11 seconds.
- 15 requests to `/api/info` through Nginx were sent during the replacement, one per second. **All 15 succeeded.** They were served by the remaining Pod (`xxt6w`) until the new Pod became ready, then by both.
- The HPA stayed at `REPLICAS 2` the whole time.
- The test was run twice with the same result (`tl69v → 4jh2b`, `4jh2b → twzg7`).

An earlier attempt happened during an HPA scale-down (5 → 3). There the replacement Pod was removed again after 14 seconds, because when a ReplicaSet scales down it deletes the newest Pods first. This shows that the ReplicaSet always works towards the desired count set by the HPA.

### Nginx Pod deleted ([`15-nginx-recovery.txt`](docs/outputs/15-nginx-recovery.txt), [`16-nginx-during-delete.txt`](docs/outputs/16-nginx-during-delete.txt))

```
14:33:55 HTTP 200
14:33:56 HTTP 000
14:33:57 HTTP 000
14:34:00 HTTP 000
14:34:01 HTTP 200   <- replacement Pod ready
...
```

Nginx runs with one replica, so there was a gap of about 4 seconds until the replacement Pod was ready. With 2 or more replicas there would be no gap, exactly as with the backend.

### Self-healing observed after the Helm reinstall

After `helm uninstall` and an immediate reinstall, the new Nginx Pod restarted twice:

```
[emerg] host not found in upstream "python-backend" in /etc/nginx/conf.d/default.conf:12
```

Nginx resolves the `proxy_pass` host name once at startup. Right after the reinstall the cluster DNS (CoreDNS) still returned its cached negative answer for `python-backend`, so Nginx exited. The kubelet restarted the container, and once the name resolved, the Pod became ready without manual intervention. A `resolver` directive with a variable in `proxy_pass` would avoid the restarts by resolving per request.

### Explanations

The answers to the 7.3 questions are also in [`README.txt`](README.txt).

- **Deployment:** declares the desired state of an application (Pod template, replica count, update strategy) and manages ReplicaSets to reach it. On a template change it creates a new ReplicaSet and performs a rolling update.
- **ReplicaSet:** keeps exactly the desired number of Pods matching its selector running. It creates Pods when there are too few and deletes them when there are too many.
- **Service:** gives a stable virtual IP and DNS name (`python-backend`) in front of a changing set of Pods selected by label, and load-balances between the ready ones. Pods leave the endpoint list when deleted or not ready and join when their readiness probe passes.
- **Why deleting a Pod does not break the application:** Pods are disposable. The ReplicaSet notices the missing Pod and creates a new one. In the meantime the Service sends traffic only to the remaining ready Pods, and clients use the Service name rather than Pod IPs.
- **HPA replica count when a Python Pod is deleted:** it does not change. The HPA sets `spec.replicas` of the Deployment based on CPU metrics; deleting a Pod does not modify that value, so the ReplicaSet simply restores the same number of Pods.

## Configuration and application updates (assignment part 8)

| Update | Steps | Result |
|---|---|---|
| **Nginx HTML (8.1)** | Changed `Frontend page version: 1` → `2` in the ConfigMap, `kubectl apply`, `kubectl rollout restart deployment/nginx-frontend` | The new page was served without rebuilding any image. Before: version 1 ([`01-frontend.txt`](docs/outputs/01-frontend.txt), screenshot 02). After: version 2 ([`18-html-after.txt`](docs/outputs/18-html-after.txt), screenshot 01). `17-html-before.txt` also shows version 2, because the commands were run a second time and the file was overwritten |
| **Python 1.0 → 2.0 (8.2)** | Changed the `/api/message` text, built and pushed `hunor645/python-homework:2.0`, changed the image tag and `APP_VERSION` in the Deployment, `kubectl apply` | Rolling update: each new Pod became `1/1` before an old one was terminated (`maxUnavailable: 0`). During 40 one-per-second requests, `1.0` and `2.0` answers were mixed and none failed. The ReplicaSet changed from `5ff756c77b` to `d9458bb68`, the rollout history shows revisions 1 and 2, and `/api/message` returns `Hello from Python 2.0!` ([`19`](docs/outputs/19-rolling-pods.txt)–[`22`](docs/outputs/22-message-v2.txt)) |
| **Load-generator config (8.3)** | `kubectl patch configmap load-generator-config ...`, `kubectl rollout restart deployment/python-load-generator` | The new values appeared in the first log line of the new Pod, and the CPU usage and HPA replica count changed accordingly (section 5) |

About the ConfigMap mount: ConfigMap volumes without `subPath` are refreshed by the kubelet in running Pods within about a minute, so the HTML file would eventually change by itself. Nginx reads its configuration only at startup, though. The restart makes both changes effective immediately.

## 9. Helm

### Chart

`helm/webapp` (chart name `fxr1bihw`) contains every application resource: the backend Deployment, Service and HPA, the Nginx Deployment, NodePort Service and ConfigMap, and the load-generator Deployment and ConfigMap. The namespace is not part of the chart; it is created with `--create-namespace`.

Everything important is set in `values.yaml`: image repository and tag, replica counts, all requests and limits, HPA min/max/target, Service port, NodePort, and the load-generator parameters. Some design choices:

- The backend and the load generator take their image from the same value (`python.image`), so they cannot diverge. `APP_VERSION` is set from the image tag.
- The `nginx-frontend` and `python-load-generator` Deployments carry a `checksum/config` annotation with the hash of their ConfigMap. When `helm upgrade` changes the configuration, the hash changes and the Pods restart automatically. No manual `rollout restart` is needed.
- The Nginx `proxy_pass` port is rendered from `python.service.port`, so changing the Service port in one place updates Nginx and the load generator too.

### `deploy.sh`

1. Checks that `helm` is installed (exits with an error otherwise).
2. Runs `helm lint`.
3. If `helm status webapp -n fxr1bi` succeeds, runs `helm upgrade`. Otherwise runs `helm install --create-namespace`.
4. Uses namespace `fxr1bi` and release `webapp` (overridable with the `NAMESPACE` and `RELEASE` variables), with `--wait`.
5. Prints `helm status` and `kubectl get all,configmap,hpa`.

On the jump host Helm v3.16.3 was installed into the project directory only (`~/fxr1bi-hw/bin`), because the account is shared.

### Commands and results

| Step | Command | Result | Output |
|---|---|---|---|
| A. Validate | `helm lint ./helm/webapp` | `1 chart(s) linted, 0 chart(s) failed` (only `[INFO] icon is recommended`) | [`24`](docs/outputs/24-helm-lint.txt) |
| B. Render | `helm template webapp ./helm/webapp --namespace fxr1bi` | 8 resources: 2 ConfigMaps, 2 Services, 3 Deployments, 1 HPA | [`25`](docs/outputs/25-helm-template.yaml) |
| C. Install | `./deploy.sh` | `release does not exist -> install`, `STATUS: deployed`, `REVISION: 1`, namespace created | [`26`](docs/outputs/26-helm-install.txt) |
| D. Inspect | `helm list`, `helm status`, `helm get values` | Release `webapp`, chart `fxr1bihw-1.0.0`. `USER-SUPPLIED VALUES: null`, because no `--set` or `-f` was used; `--all` shows the effective values | [`27`](docs/outputs/27-helm-inspect.txt) |
| E. Upgrade | `requestInterval: 1 → 5` in `values.yaml`, `./deploy.sh` | `-> upgrade`, `REVISION: 2`; the ConfigMap has `REQUEST_INTERVAL = 5`; a new load-generator Pod started automatically and logged `interval=5.0` | [`28`](docs/outputs/28-helm-upgrade.txt), [`29`](docs/outputs/29-helm-upgrade-check.txt) |
| F. Uninstall | `helm uninstall webapp -n fxr1bi` | All 8 chart resources and the release history were removed; only `kube-root-ca.crt` (created by Kubernetes in every namespace) remained. The namespace stayed `Active`, because it was created by `--create-namespace` and is not part of the release; deleting it would need `kubectl delete namespace fxr1bi` | [`30`](docs/outputs/30-helm-uninstall.txt) |
| Reinstall | `./deploy.sh` | `-> install`, `REVISION: 1` again | [`31`](docs/outputs/31-helm-reinstall.txt) |

Upgrade check output:

```
REVISION  STATUS      CHART           DESCRIPTION
1         superseded  fxr1bihw-1.0.0  Install complete
2         deployed    fxr1bihw-1.0.0  Upgrade complete
ConfigMap REQUEST_INTERVAL = 5
INFO Load generator: url=http://python-backend:8081 interval=5.0 duration=5.0 concurrency=3
```

Other useful commands:

```bash
helm upgrade webapp ./helm/webapp -n fxr1bi --reuse-values --set loadGenerator.replicas=0   # stop the load
helm upgrade webapp ./helm/webapp -n fxr1bi --reuse-values --set python.image.tag=2.0       # new backend version
helm rollback webapp 1 -n fxr1bi
```

## 10. Test results

| # | Test | Expected | Result | Evidence |
|---|---|---|---|---|
| 1 | Access the frontend | HTML page | ✅ | [`01-frontend.txt`](docs/outputs/01-frontend.txt), screenshots 01 and 02 |
| 2 | `/api/message` | JSON from Python | ✅ | [`02-message.txt`](docs/outputs/02-message.txt) |
| 3 | `/api/info` repeatedly | Different hostnames | ✅ `sxrj9` and `xxt6w` alternate | [`03-info.txt`](docs/outputs/03-info.txt), screenshot 03 |
| 4 | `/api/compute` | CPU-intensive calculation | ✅ `execution_time 3.0` | [`04-compute.txt`](docs/outputs/04-compute.txt) |
| 5 | Backend replicas | At least 2 | ✅ 2 endpoints behind the Service | [`05-endpoints.txt`](docs/outputs/05-endpoints.txt) |
| 6 | Resource metrics | CPU and memory available | ✅ | [`06-top-idle.txt`](docs/outputs/06-top-idle.txt), [`11-top-nodes.txt`](docs/outputs/11-top-nodes.txt) |
| 7 | Increase load | CPU rises | ✅ 1m → 52–69m → 393–472m | [`07`](docs/outputs/07-low-load.txt), [`08`](docs/outputs/08-medium-load.txt), [`10`](docs/outputs/10-high-load.txt), screenshot 04 |
| 8 | HPA scale up | Up to 5 | ✅ 2 → 3 → 4 → 5 (and 2 → 4 → 5 in 30 s with the Helm release), not above 5 | [`09b`](docs/outputs/09b-hpa-scale-up-watch.txt), [`10`](docs/outputs/10-high-load.txt), [`12`](docs/outputs/12-hpa-describe.txt), screenshots 04 and 04b |
| 9 | Reduce load | Back to 2 | ✅ `New size: 2; reason: All metrics below target` | [`09`](docs/outputs/09-hpa-watch.txt), [`12`](docs/outputs/12-hpa-describe.txt), screenshots 05 and 06 |
| 10 | Delete a Python Pod | Replacement created | ✅ about 11 s, 0 of 15 requests failed | [`13`](docs/outputs/13-python-recovery.txt), [`14`](docs/outputs/14-python-during-delete.txt), screenshots 07 and 08 |
| 11 | Delete the Nginx Pod | Replacement created | ✅ about 4 s gap (single replica) | [`15`](docs/outputs/15-nginx-recovery.txt), [`16`](docs/outputs/16-nginx-during-delete.txt), screenshot 09 |
| 12 | Change a ConfigMap | New configuration effective | ✅ HTML version 1 → 2; load-generator values in the logs | [`01`](docs/outputs/01-frontend.txt), [`18`](docs/outputs/18-html-after.txt), [`29`](docs/outputs/29-helm-upgrade-check.txt), screenshots 01 and 02 |
| 13 | Upgrade the Python image | Rolling update | ✅ 1.0 → 2.0 with no failed request | [`19`](docs/outputs/19-rolling-pods.txt)–[`22`](docs/outputs/22-message-v2.txt), screenshots 10 and 11 |
| 14 | Deploy with Helm | All resources installed | ✅ | [`26`](docs/outputs/26-helm-install.txt), screenshot 12 |
| 15 | Upgrade with Helm | Configuration applied | ✅ revision 2, `interval=5.0` | [`28`](docs/outputs/28-helm-upgrade.txt), [`29`](docs/outputs/29-helm-upgrade-check.txt), screenshots 13 and 14 |
| 16 | Uninstall with Helm | Release removed | ✅ namespace kept, redeploy works | [`30`](docs/outputs/30-helm-uninstall.txt), [`31`](docs/outputs/31-helm-reinstall.txt), screenshot 15 |

Note on [`23-images.txt`](docs/outputs/23-images.txt): it was captured right after `kubectl apply` of the load-generator Deployment, before its new Pod had started, so the load generator still shows tag `1.0` there. In the Helm chart, both Deployments use the same `python.image` value.

### Screenshots

**01 – Working Nginx frontend, page version 2 after the ConfigMap update (through the SSH tunnel)**
![01](docs/screenshots/01-frontend-v2.png)

**02 – Frontend version 1, "Get message" answered by the Python backend through Nginx**
![02](docs/screenshots/02-frontend-v1-message.png)

**03 – `/api/info` through Nginx: three different backend hostnames (`tl69v`, `xxt6w`, `sxrj9`)**
![03](docs/screenshots/03-info-hostnames.png)

**04 – High load: HPA `323%/50%` with 5 replicas (the maximum), backends at 393–472m CPU, load generator at 2m, `kubectl top nodes`**
![04](docs/screenshots/04-hpa-high-load-5-replicas.png)

**04b – Scale-up process (Helm release, high load set with `helm upgrade --set`): 2 replicas → 4 → 5 within 30 seconds, never above 5**
![04b](docs/screenshots/04b-hpa-scale-up-watch.png)

**05 – Scale down, first phase: the CPU drops from 363% to a few percent while the HPA keeps 5 replicas for the stabilization window**
![05](docs/screenshots/05-hpa-scale-down-cpu-drop.png)

**06 – Back to 2 replicas (`cpu: 1%/50%`, `REPLICAS 2`), Python Pod deletion test with uninterrupted responses**
![06](docs/screenshots/06-hpa-back-to-2.png)

**07 – Python Pod recovery (`kubectl get pods -w`): `Terminating` → new Pod `Pending` → `ContainerCreating` → `1/1 Running`; the `New size: 2` HPA event at the top**
![07](docs/screenshots/07-python-pod-recovery-watch.png)

**08 – Second Python Pod deletion: all 15 requests answered, replacement `twzg7`, HPA still 2**
![08](docs/screenshots/08-python-pod-delete-requests.png)

**09 – Nginx Pod deletion: about 4 seconds of `HTTP 000`, then `HTTP 200` again**
![09](docs/screenshots/09-nginx-pod-delete.png)

**10 – Rolling update 1.0 → 2.0: answers from old and new Pods mixed, no failed request**
![10](docs/screenshots/10-rolling-update.png)

**11 – Rolling update finished: rollout history revisions 1 and 2, `Hello from Python 2.0!`**
![11](docs/screenshots/11-rolling-update-result.png)

**12 – `./deploy.sh` first run: install, revision 1, all resources created**
![12](docs/screenshots/12-helm-install.png)

**13 – `./deploy.sh` after changing `requestInterval` to 5: upgrade, revision 2, new load-generator Pod started automatically**
![13](docs/screenshots/13-helm-upgrade.png)

**14 – Upgrade check: `helm history`, ConfigMap `REQUEST_INTERVAL = 5`, load-generator log `interval=5.0`**
![14](docs/screenshots/14-helm-upgrade-check.png)

**15 – Reinstall with `./deploy.sh` after `helm uninstall`: install, revision 1 again**
![15](docs/screenshots/15-helm-reinstall.png)

**16 – Nginx self-healing after the reinstall: `host not found in upstream "python-backend"` in the previous container's log**
![16](docs/screenshots/16-nginx-self-heal-log.png)
