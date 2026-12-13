"""Release checks that require neither Docker nor cloud credentials."""

import json
import subprocess
from pathlib import Path

import pytest
import yaml

from scripts.render_aks import manifests

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("image", ["example.azurecr.io/diamond-api:main", "bad", ""])
def test_rejects_mutable_image(image):
    with pytest.raises(ValueError):
        manifests(image)


def test_release_routes_only_to_ready_private_pods():
    image = "example.azurecr.io/diamond-api@sha256:" + "a" * 64
    deployment, service = manifests(image)
    pod = deployment["spec"]["template"]
    api = pod["spec"]["containers"][0]
    assert api["image"] == image
    assert api["readinessProbe"]["httpGet"]["path"] == "/health"
    assert api["livenessProbe"]["httpGet"]["path"] == "/live"
    assert pod["spec"]["securityContext"]["runAsNonRoot"]
    assert service["spec"]["selector"] == pod["metadata"]["labels"]
    assert service["spec"]["type"] == "ClusterIP"
    assert deployment["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0
    assert {"name": "DIAMOND_MODEL_BUNDLE", "value": "/models/champion"} in api["env"]
    assert (
        "COPY --chmod=0444 model.json model.joblib /models/champion/"
        in (ROOT / "docker/release.Dockerfile").read_text()
    )


def test_deploy_requires_explicit_main_dispatch_and_checks():
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    job = workflow["jobs"]["deploy"]
    assert job["needs"] == "verify"
    assert job["environment"] == "production"
    assert "inputs.deploy" in job["if"] and "refs/heads/main" in job["if"]
    assert job["permissions"]["id-token"] == "write"
    subprocess.run(["bash", "-n", "scripts/deploy_aks.sh"], cwd=ROOT, check=True)


def test_reference_metrics():
    metrics = json.loads((ROOT / "models/metrics.json").read_text())
    assert metrics["n_test"] == 10755
    for key, expected in (
        ("mae", 279.29262903257705),
        ("rmse", 524.9243546483148),
        ("r2", 0.982563973914643),
    ):
        assert metrics[key] == pytest.approx(expected, rel=0, abs=1e-6)
