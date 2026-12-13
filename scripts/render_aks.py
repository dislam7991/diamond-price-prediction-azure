"""Bind a private AKS deployment to one immutable Azure Container Registry image."""

import re
import sys
from pathlib import Path

import yaml


def manifests(image: str) -> list[dict]:
    if not re.fullmatch(r"[a-z0-9-]+\.azurecr\.io/diamond-api@sha256:[a-f0-9]{64}", image):
        raise ValueError("Expected the diamond-api image digest from Azure Container Registry")
    source = Path(__file__).resolve().parents[1] / "k8s/api.yaml"
    deployment, service = yaml.safe_load_all(source.read_text())
    deployment["spec"]["template"]["spec"]["containers"][0]["image"] = image
    return [deployment, service]


if __name__ == "__main__":
    yaml.safe_dump_all(manifests(sys.argv[1]), sys.stdout, sort_keys=False)
