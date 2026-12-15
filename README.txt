Fault tolerance and application recovery - FXR1BI (namespace fxr1bi)
=====================================================================

Experiments (details and outputs: README.md section 8, docs/outputs/13-16)

- Python backend: a backend Pod was deleted with kubectl delete pod. The ReplicaSet
  created a replacement Pod immediately; it was Ready (1/1) after about 11 seconds.
  15 requests to /api/info through Nginx were sent during this time and all 15 succeeded,
  served by the remaining Pod until the new one became Ready. The HPA stayed at 2 replicas.
- Nginx frontend: the single Nginx Pod was deleted. A replacement Pod was created and the
  frontend answered HTTP 200 again after a gap of about 4 seconds (there is only one replica).

What is the role of a Deployment?
  A Deployment declares the desired state of an application: the Pod template, the number
  of replicas and the update strategy. It manages ReplicaSets to reach that state. When the
  template changes (for example a new image tag), it creates a new ReplicaSet and performs a
  rolling update from the old one to the new one, and it can roll back to a previous revision.

What is the role of a ReplicaSet?
  A ReplicaSet keeps exactly the desired number of Pods that match its label selector running.
  If there are fewer (a Pod was deleted, crashed or its node failed), it creates new Pods from
  the template; if there are more, it deletes some.

What is the role of a Service?
  A Service gives a stable virtual IP address and DNS name (here python-backend:8081 and
  nginx-frontend:80) in front of a changing set of Pods selected by label, and load-balances
  traffic between them. Only Pods that pass their readiness probe are in its endpoint list,
  so clients never need to know individual Pod IPs.

Why does deleting a Pod not permanently break the application?
  Pods are disposable. The ReplicaSet notices that the actual number of Pods is lower than
  the desired number and immediately creates a replacement. Meanwhile the Service removes the
  deleted Pod from its endpoints and sends requests only to the remaining ready Pods. Clients
  (Nginx, the load generator) use the Service name, not Pod IPs, so they are not affected.
  With a single replica (Nginx) there is a short gap until the new Pod is ready; with two or
  more replicas (the backend) there is no interruption at all.

What happens to the HPA replica count when a Python Pod is deleted?
  It does not change. The HPA sets spec.replicas of the python-backend Deployment based on the
  CPU utilization. Deleting a Pod does not change that value, so the ReplicaSet simply restores
  the same number of Pods (2 in the experiment). Only a change in CPU utilization makes the
  HPA change the replica count.
