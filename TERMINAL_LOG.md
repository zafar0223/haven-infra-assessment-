# B0 — Kubernetes Troubleshooting Terminal Log

## Before fixes — Original pod description

```text
$ kubectl -n haven describe pod -l app=photo-api
Name:             photo-api-68c4695654-kdsjp
Namespace:        haven
Priority:         0
Service Account:  photo-api
Node:             haven-control-plane/172.18.0.2
Start Time:       Mon, 21 Dec 2026 03:23:29 +0000
Labels:           app=photo-api
                  pod-template-hash=68c4695654
Annotations:      <none>
Status:           Running
IP:               10.244.0.5
IPs:
  IP:           10.244.0.5
Controlled By:  ReplicaSet/photo-api-68c4695654
Containers:
  photo-api:
    Container ID:   containerd://d314d7fd4183c96e43f4982575a9f59dd52ae0b4a11576051f232ba15ab317d6
    Image:          haven/photo-api:dev
    Image ID:       docker.io/library/import-2026-12-21@sha256:45d270dcc24969c6f390ae850f2b7c8ef1ba43f0907bde979f7a646cc6b8e900
    Port:           8080/TCP
    Host Port:      0/TCP
    State:          Running
      Started:      Mon, 21 Dec 2026 03:24:12 +0000
    Last State:     Terminated
      Reason:       Error
      Exit Code:    137
      Started:      Mon, 21 Dec 2026 03:23:30 +0000
      Finished:     Mon, 21 Dec 2026 03:24:12 +0000
    Ready:          False
    Restart Count:  1
    Liveness:       http-get http://:8080/health delay=5s timeout=1s period=5s #success=1 #failure=3
    Readiness:      http-get http://:8080/health delay=0s timeout=1s period=5s #success=1 #failure=3
    Environment:    <none>
    Mounts:
      /var/run/secrets/kubernetes.io/serviceaccount from kube-api-access-pjmk5 (ro)
Conditions:
  Type              Status
  Initialized       True 
  Ready             False 
  ContainersReady   False 
  PodScheduled      True 
Volumes:
  kube-api-access-pjmk5:
    Type:                    Projected (a volume that contains injected data from multiple sources)
    TokenExpirationSeconds:  3607
    ConfigMapName:           kube-root-ca.crt
    ConfigMapOptional:       <nil>
    DownwardAPI:             true
QoS Class:                   BestEffort
Node-Selectors:              <none>
Tolerations:                 node.kubernetes.io/not-ready:NoExecute op=Exists for 300s
                             node.kubernetes.io/unreachable:NoExecute op=Exists for 300s
Events:
  Type     Reason     Age                 From               Message
  ----     ------     ----                ----               -------
  Normal   Scheduled  77s                 default-scheduler  Successfully assigned haven/photo-api-68c4695654-kdsjp to haven-control-plane
  Warning  Unhealthy  63s (x3 over 71s)   kubelet            Liveness probe failed: HTTP probe failed with statuscode: 404
  Normal   Killing    63s                 kubelet            Container photo-api failed liveness probe, will be restarted
  Normal   Pulled     34s (x2 over 76s)   kubelet            Container image "haven/photo-api:dev" already present on machine
  Normal   Created    34s (x2 over 76s)   kubelet            Created container photo-api
  Normal   Started    34s (x2 over 76s)   kubelet            Started container photo-api
  Warning  Unhealthy  34s                 kubelet            Readiness probe failed: Get "http://10.244.0.5:8080/health": dial tcp 10.244.0.5:8080: connect: connection refused
  Warning  Unhealthy  29s (x14 over 75s)  kubelet            Readiness probe failed: HTTP probe failed with statuscode: 404
```

## After fixes — Corrected pod description

```text
$ kubectl -n haven describe pod -l app=photo-api
Name:             photo-api-56f8f877dc-z4bbs
Namespace:        haven
Priority:         0
Service Account:  photo-api
Node:             haven-control-plane/172.18.0.2
Start Time:       Mon, 21 Dec 2026 03:36:44 +0000
Labels:           app=photo-api
                  pod-template-hash=56f8f877dc
Annotations:      <none>
Status:           Running
IP:               10.244.0.6
IPs:
  IP:           10.244.0.6
Controlled By:  ReplicaSet/photo-api-56f8f877dc
Containers:
  photo-api:
    Container ID:   containerd://b4f41d23ef0352ea4d656a32041b1062ba27337f87c4734947d898f19b45ec3f
    Image:          haven/photo-api:dev
    Image ID:       docker.io/library/import-2026-12-21@sha256:45d270dcc24969c6f390ae850f2b7c8ef1ba43f0907bde979f7a646cc6b8e900
    Port:           8080/TCP
    Host Port:      0/TCP
    State:          Running
      Started:      Mon, 21 Dec 2026 03:36:45 +0000
    Ready:          True
    Restart Count:  0
    Liveness:       http-get http://:8080/healthz delay=5s timeout=1s period=5s #success=1 #failure=3
    Readiness:      http-get http://:8080/ready delay=0s timeout=1s period=5s #success=1 #failure=3
    Environment:    <none>
    Mounts:
      /var/run/secrets/kubernetes.io/serviceaccount from kube-api-access-5fpf5 (ro)
Conditions:
  Type              Status
  Initialized       True 
  Ready             True 
  ContainersReady   True 
  PodScheduled      True 
Volumes:
  kube-api-access-5fpf5:
    Type:                    Projected (a volume that contains injected data from multiple sources)
    TokenExpirationSeconds:  3607
    ConfigMapName:           kube-root-ca.crt
    ConfigMapOptional:       <nil>
    DownwardAPI:             true
QoS Class:                   BestEffort
Node-Selectors:              <none>
Tolerations:                 node.kubernetes.io/not-ready:NoExecute op=Exists for 300s
                             node.kubernetes.io/unreachable:NoExecute op=Exists for 300s
Events:
  Type    Reason     Age    From               Message
  ----    ------     ----   ----               -------
  Normal  Scheduled  2m27s  default-scheduler  Successfully assigned haven/photo-api-56f8f877dc-z4bbs to haven-control-plane
  Normal  Pulled     2m26s  kubelet            Container image "haven/photo-api:dev" already present on machine
  Normal  Created    2m26s  kubelet            Created container photo-api
  Normal  Started    2m26s  kubelet            Started container photo-api
```
