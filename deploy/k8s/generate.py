#!/usr/bin/env python3
"""Generates deploy/k8s/base/*.yaml from one service table, so every service gets identical
hardening (non-root, read-only FS, probes, resources, NetworkPolicy). Re-run after changing SERVICES."""
from pathlib import Path

import yaml

OUT = Path(__file__).parent / "base"
REGISTRY = "ghcr.io/your-org/insurance"

# name, port, language, upstream env (service-to-service), replicas/HPA
SERVICES = [
    ("auth-service", 8001, "python", {}, True),
    ("customer-service", 8002, "python", {}, False),
    ("policy-service", 8003, "python",
     {"CUSTOMER_SERVICE_URL": "http://customer-service:8002", "PREMIUM_SERVICE_URL": "http://premium-service:8004"},
     True),
    ("premium-service", 8004, "python", {}, True),
    ("payment-service", 8005, "python", {"POLICY_SERVICE_URL": "http://policy-service:8003"}, False),
    ("notification-service", 8006, "node", {}, False),
    ("document-service", 8007, "python", {"PREMIUM_SERVICE_URL": "http://premium-service:8004"}, False),
    ("assistant-service", 8009, "python", {"DOCUMENT_SERVICE_URL": "http://document-service:8007"}, True),
    ("claims-service", 8010, "python", {"POLICY_SERVICE_URL": "http://policy-service:8003"}, False),
    ("admin-service", 8008, "python",
     {"POLICY_SERVICE_URL": "http://policy-service:8003",
      "NOTIFICATION_SERVICE_URL": "http://notification-service:8006"}, False),
    ("api-gateway", 8080, "node",
     {f"{n.split('-')[0].upper()}_SERVICE_URL": f"http://{n}:{p}" for n, p in [
         ("auth-service", 8001), ("customer-service", 8002), ("policy-service", 8003), ("premium-service", 8004),
         ("payment-service", 8005), ("notification-service", 8006), ("document-service", 8007),
         ("admin-service", 8008), ("assistant-service", 8009), ("claims-service", 8010)]}, True),
    ("web", 3000, "static", {}, False),
]


def deployment(name, port, lang, upstreams):
    env = [{"name": k, "value": v} for k, v in upstreams.items()]
    env_from = [{"configMapRef": {"name": "platform-config"}}]
    if lang != "static":
        # Secret per service, created by External Secrets Operator from the cloud secret manager:
        # JWT_SECRET, DATABASE_URL (and BOOTSTRAP_ADMIN_* for auth-service)
        env_from.append({"secretRef": {"name": f"{name}-secrets"}})
    probe = {"httpGet": {"path": "/health" if lang != "static" else "/", "port": port}}
    container = {
        "name": name,
        "image": f"{REGISTRY}/{name}:latest",
        "ports": [{"containerPort": port}],
        "envFrom": env_from,
        "env": env + ([{"name": "PORT", "value": str(port)}] if lang == "node" else []),
        "readinessProbe": {**probe, "periodSeconds": 10},
        "livenessProbe": {**probe, "initialDelaySeconds": 20, "periodSeconds": 20},
        "resources": {"requests": {"cpu": "100m", "memory": "128Mi"}, "limits": {"cpu": "500m", "memory": "512Mi"}},
        "securityContext": {"allowPrivilegeEscalation": False, "readOnlyRootFilesystem": lang != "static",
                            "capabilities": {"drop": ["ALL"]}},
        "volumeMounts": [{"name": "tmp", "mountPath": "/tmp"}],
    }
    volumes = [{"name": "tmp", "emptyDir": {}}]
    # web uses nginx-unprivileged (uid 101); all images run as non-root
    pod_security = {"runAsNonRoot": True, "runAsUser": 101 if lang == "static" else 10001,
                    "seccompProfile": {"type": "RuntimeDefault"}}
    return {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {"name": name, "labels": {"app": name, "tier": tier(name)}},
        "spec": {
            "replicas": 2,
            "selector": {"matchLabels": {"app": name}},
            "template": {
                "metadata": {"labels": {"app": name, "tier": tier(name)}},
                "spec": {"securityContext": pod_security, "automountServiceAccountToken": False,
                         "containers": [container], "volumes": volumes},
            },
        },
    }


def tier(name):
    return {"api-gateway": "edge", "web": "edge"}.get(name, "backend")


def service(name, port):
    return {"apiVersion": "v1", "kind": "Service", "metadata": {"name": name},
            "spec": {"selector": {"app": name}, "ports": [{"port": port, "targetPort": port}]}}


def hpa(name):
    return {"apiVersion": "autoscaling/v2", "kind": "HorizontalPodAutoscaler", "metadata": {"name": name},
            "spec": {"scaleTargetRef": {"apiVersion": "apps/v1", "kind": "Deployment", "name": name},
                     "minReplicas": 2, "maxReplicas": 10,
                     "metrics": [{"type": "Resource", "resource": {"name": "cpu",
                                                                   "target": {"type": "Utilization",
                                                                              "averageUtilization": 70}}}]}}


def network_policies():
    return [
        {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy", "metadata": {"name": "default-deny-ingress"},
         "spec": {"podSelector": {}, "policyTypes": ["Ingress"]}},
        {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy", "metadata": {"name": "allow-edge-ingress"},
         "spec": {"podSelector": {"matchLabels": {"tier": "edge"}}, "policyTypes": ["Ingress"],
                  "ingress": [{}]}},
        {"apiVersion": "networking.k8s.io/v1", "kind": "NetworkPolicy", "metadata": {"name": "allow-backend-internal"},
         "spec": {"podSelector": {"matchLabels": {"tier": "backend"}}, "policyTypes": ["Ingress"],
                  "ingress": [{"from": [{"podSelector": {"matchLabels": {"app": "api-gateway"}}},
                                        {"podSelector": {"matchLabels": {"tier": "backend"}}}]}]}},
    ]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    resources = []
    for name, port, lang, upstreams, autoscale in SERVICES:
        docs = [deployment(name, port, lang, upstreams), service(name, port)]
        if autoscale:
            docs.append(hpa(name))
        (OUT / f"{name}.yaml").write_text(yaml.safe_dump_all(docs, sort_keys=False))
        resources.append(f"{name}.yaml")
    (OUT / "network-policies.yaml").write_text(yaml.safe_dump_all(network_policies(), sort_keys=False))
    kustomization = {
        "apiVersion": "kustomize.config.k8s.io/v1beta1",
        "kind": "Kustomization",
        "resources": ["namespace.yaml", "configmap.yaml", "ingress.yaml", "network-policies.yaml", *resources],
    }
    (OUT / "kustomization.yaml").write_text(yaml.safe_dump(kustomization, sort_keys=False))
    print(f"wrote {len(resources)} service manifests to {OUT}")


if __name__ == "__main__":
    main()
