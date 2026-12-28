"""Kontroller av .github/workflows/release.yml, utan att köra en riktig release.

Jobbet signerar firmware som varje lampa startar, så det får inte gå att
smuggla in kommandon via versionen, och det får inte bero på rörliga taggar.

    uv run --with pytest==9.2.0 --with pyyaml==6.0.5 pytest tools/test_release_workflow.py
"""
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

WORKFLOW = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "release.yml"
EXPR = re.compile(r"\$\{\{\s*(.*?)\s*\}\}")


def steps():
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]["release"]["steps"]


def step(name):
    return next(s for s in steps() if s.get("name") == name)


def render(text, ctx):
    """Gör som GitHub: ersätt ${{ x }} med värdet som ren text."""
    return EXPR.sub(lambda m: ctx.get(m.group(1), ""), text)


def run_version_step(tmp_path, event, version="", ref_name=""):
    s = step("Bestäm version")
    ctx = {"github.event_name": event, "inputs.version": version}
    out = tmp_path / "github_output"
    out.touch()
    env = {k: render(str(v), ctx) for k, v in s.get("env", {}).items()}
    env.update(PATH=os.environ["PATH"], GITHUB_EVENT_NAME=event,
               GITHUB_REF_NAME=ref_name, GITHUB_OUTPUT=str(out))
    proc = subprocess.run(["bash", "-e", "-c", render(s["run"], ctx)],
                          cwd=tmp_path, env=env, capture_output=True, text=True)
    return proc, out.read_text()


def test_no_expressions_in_run_scripts():
    for s in steps():
        if "run" in s:
            assert not EXPR.search(s["run"]), f"${{{{ }}}} i run-skriptet för {s.get('name')!r}; använd env"


def test_actions_pinned_to_commit_sha():
    for s in steps():
        if "uses" in s:
            assert re.fullmatch(r"[^@]+@[0-9a-f]{40}", s["uses"]), s["uses"]


def test_pip_packages_pinned_exactly():
    pkgs = [p.strip("\"'") for s in steps() if "pip install" in s.get("run", "")
            for p in s["run"].split("pip install", 1)[1].split() if not p.startswith("-")]
    assert any(p.startswith("platformio==") for p in pkgs), pkgs
    for p in pkgs:
        assert re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][0-9A-Za-z.]*", p), p


@pytest.mark.parametrize("payload", [
    '1.0.0";touch pwned;"',
    "1.0.0';touch pwned;'",
    "1.0.0$(touch pwned)",
    "1.0.0`touch pwned`",
    '1.0.0"\ntouch pwned\n"',
])
def test_dispatch_input_cannot_run_commands(tmp_path, payload):
    proc, output = run_version_step(tmp_path, "workflow_dispatch", version=payload)
    assert not (tmp_path / "pwned").exists(), "versionen kördes som kod"
    assert proc.returncode != 0
    assert "Ogiltig version" in proc.stdout
    assert output == ""


@pytest.mark.parametrize("version", ["1.2.3", "1.3.0-rc1", "1.3.0-beta.2"])
def test_dispatch_accepts_valid_version(tmp_path, version):
    proc, output = run_version_step(tmp_path, "workflow_dispatch", version=version)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert output == f"version={version}\ntag=v{version}\n"


@pytest.mark.parametrize("version", ["", "v1.2.3", "1.2", "1.2.3 "])
def test_dispatch_rejects_invalid_version(tmp_path, version):
    proc, output = run_version_step(tmp_path, "workflow_dispatch", version=version)
    assert proc.returncode != 0
    assert output == ""


def test_tag_push_uses_ref_name(tmp_path):
    proc, output = run_version_step(tmp_path, "push", ref_name="v1.2.3")
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert output == "version=1.2.3\ntag=v1.2.3\n"
