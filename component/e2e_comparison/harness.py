"""Whole-system E2E harness: run Claude Code (headless) through each system over the task
manifest, score deterministically, and account REAL billed cost.

Per (system, task): clean fixture checkout -> `claude -p --output-format json` with the
system's wiring -> run success_cmd / match result regex + git-diff constraints -> record
real total_cost_usd (cost_source=actual_billed) + usage + turns + latency. Hard $-cap bounds
spend. No production behavior changed (per-run --settings only). No faking: a system whose
wiring can't be verified is recorded not_run with the reason.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CLAUDE = os.environ.get("CLAUDE_CODE_EXECPATH", "claude")
RTK_CURRENT = HERE.parent / ".cache" / "bin" / "rtk_current"
RTK_V076 = HERE.parent / ".cache" / "bin" / "rtk-v0.7.6"


# --- deterministic fixtures (tiny self-contained git repos) ------------------

def _write(repo: Path, files: dict):
    repo.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(content)


def ensure_fixture(fixture: str) -> Path:
    base = HERE / "fixtures" / fixture
    if base.exists():
        return base
    if fixture == "bugfix_divzero":
        _write(base, {
            "calc.py": "def average(nums):\n    return sum(nums) / len(nums)\n",
            "test_calc.py": ("from calc import average\n\n"
                             "def test_basic():\n    assert average([2, 4]) == 3\n\n"
                             "def test_empty():\n    assert average([]) == 0\n"),
        })
    elif fixture == "nav_define":
        _write(base, {
            "billing.py": "def compute_total(items):\n    return sum(i['price'] for i in items)\n",
            "util.py": "def helper():\n    return 1\n",
            "models.py": "class Order:\n    pass\n",
        })
    elif fixture == "logfact_fatal":
        lines = [f"2026-06-28T10:00:{i%60:02d}Z INFO svc ok {i}" for i in range(400)]
        lines[211] = "2026-06-28T10:05:00Z FATAL db lost error_code=E_SHARD_4711 shard=7"
        _write(base, {"big.log": "\n".join(lines) + "\n"})
    elif fixture == "feature_slugify":
        _write(base, {
            "text.py": "# Implement slugify(s) here.\n",
            "test_text.py": ("from text import slugify\n\n"
                             "def test_basic():\n    assert slugify('Hello World!') == 'hello-world'\n\n"
                             "def test_trim():\n    assert slugify('  Foo_Bar  ') == 'foo-bar'\n\n"
                             "def test_multi():\n    assert slugify('a---b__c') == 'a-b-c'\n"),
        })
    elif fixture == "refactor_extract":
        _write(base, {
            "orders.py": (
                "def create_order(order):\n"
                "    if not order.get('id'):\n        raise ValueError('missing id')\n"
                "    if order.get('qty', 0) <= 0:\n        raise ValueError('bad qty')\n"
                "    return {'status': 'created', **order}\n\n"
                "def update_order(order):\n"
                "    if not order.get('id'):\n        raise ValueError('missing id')\n"
                "    if order.get('qty', 0) <= 0:\n        raise ValueError('bad qty')\n"
                "    return {'status': 'updated', **order}\n"),
            "test_orders.py": (
                "import pytest\nfrom orders import create_order, update_order\n\n"
                "def test_create():\n    assert create_order({'id': 1, 'qty': 2})['status'] == 'created'\n\n"
                "def test_update():\n    assert update_order({'id': 1, 'qty': 2})['status'] == 'updated'\n\n"
                "def test_missing_id():\n    with pytest.raises(ValueError):\n        create_order({'qty': 1})\n\n"
                "def test_bad_qty():\n    with pytest.raises(ValueError):\n        update_order({'id': 1, 'qty': 0})\n"),
        })
    elif fixture == "regress_bisect":
        _write(base, {
            "stats.py": ("def mean(xs):\n    return sum(xs) / len(xs)\n\n"
                         "def median(xs):\n    s = sorted(xs)\n    return s[len(s) // 2]\n"),
            "test_stats.py": ("from stats import mean, median\n\n"
                              "def test_mean():\n    assert mean([2, 4, 6]) == 4\n\n"
                              "def test_median_odd():\n    assert median([3, 1, 2]) == 2\n\n"
                              "def test_median_even():\n    assert median([1, 2, 3, 4]) == 2.5\n"),
        })
    elif fixture == "retrieval_repo":
        _write(base, {
            "config/loader.py": "def parse_config(path):\n    return {}\n",
            "app/main.py": "def run():\n    return 0\n",
            "utils/io.py": "def read_file(p):\n    return open(p).read()\n",
            "models/order.py": "class Order:\n    pass\n",
            "handlers/api.py": "def handle(req):\n    return {}\n",
        })
    else:
        base.mkdir(parents=True, exist_ok=True)
        _write(base, {"README.md": f"fixture {fixture} (stub)\n"})
    return base


def prepare_workdir(fixture: str, dest: Path) -> Path:
    src = ensure_fixture(fixture)
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)
    env = {**os.environ, "GIT_AUTHOR_NAME": "bench", "GIT_AUTHOR_EMAIL": "b@b",
           "GIT_COMMITTER_NAME": "bench", "GIT_COMMITTER_EMAIL": "b@b"}
    for cmd in (["git", "init", "-q"], ["git", "add", "-A"], ["git", "commit", "-qm", "base"]):
        subprocess.run(cmd, cwd=dest, env=env, capture_output=True)
    return dest


# --- per-system wiring -------------------------------------------------------

def configure_system(system: str, workproj: Path) -> tuple[dict, dict, bool, str]:
    """Returns (settings_dict, extra_env, ok, reason)."""
    base_settings = {"permissions": {"defaultMode": "acceptEdits"}}
    if system == "baseline_claude":
        return base_settings, {}, True, ""
    if system in ("rtk_current", "rtk_v076"):
        binp = RTK_CURRENT if system == "rtk_current" else RTK_V076
        if not binp.exists():
            return base_settings, {}, False, f"{binp} not built"
        # Use the REAL product install to get the canonical hook wiring, into an isolated HOME,
        # then rewrite the hardcoded binary path to THIS version's binary (the installer pins
        # ~/go/bin/rtk, not the binary that ran it — so version isolation needs the
        # rewrite). Keep the real HOME for the claude run (claude needs its own auth); the hook
        # binary writes stats to ~/.rtk, used downstream to prove the hook fired.
        ihome = workproj.parent / (workproj.name + "_ihome")
        ihome.mkdir(parents=True, exist_ok=True)
        inst = subprocess.run([str(binp), "install", "--agent", "claude-code", "-y"],
                              cwd=str(ihome), capture_output=True, text=True,
                              env={**os.environ, "HOME": str(ihome)})
        sfile = ihome / ".claude" / "settings.json"
        if not sfile.exists():
            return base_settings, {}, False, (f"rtk install produced no settings "
                                              f"(rc={inst.returncode}): {(inst.stdout + inst.stderr)[:160]}")
        txt = re.sub(r'"[^"]*?/rtk hook"', f'"{binp} hook"', sfile.read_text())
        try:
            s = json.loads(txt)
        except Exception as e:
            return base_settings, {}, False, f"settings parse: {e}"
        s.setdefault("permissions", {})["defaultMode"] = "acceptEdits"
        return s, {}, True, f"rtk hooks wired to {binp.name}"
    if system == "headroom_027":
        # Black-box product path: route Claude Code's model calls through `headroom proxy`
        # via ANTHROPIC_BASE_URL (Headroom's own documented Claude Code integration). The
        # driver starts the proxy and exports HEADROOM_PROXY_URL; baseline settings (no hooks).
        url = os.environ.get("HEADROOM_PROXY_URL")
        if not url:
            return base_settings, {}, False, "headroom proxy not running (HEADROOM_PROXY_URL unset)"
        return base_settings, {"ANTHROPIC_BASE_URL": url}, True, f"headroom proxy at {url}"
    return base_settings, {}, False, f"unknown system {system}"


# --- run + score -------------------------------------------------------------

def run_claude(instruction: str, workdir: Path, settings: dict, env_extra: dict,
               model: str, timeout: int) -> dict:
    # Write settings OUTSIDE the workdir so it never pollutes the scored git status.
    settings_path = workdir.parent / (workdir.name + "_settings.json")
    settings_path.write_text(json.dumps(settings))
    cmd = [CLAUDE, "-p", instruction, "--output-format", "json", "--add-dir", str(workdir),
           "--model", model, "--max-turns", "12", "--permission-mode", "acceptEdits",
           "--dangerously-skip-permissions", "--settings", str(settings_path)]
    t0 = time.perf_counter()
    try:
        p = subprocess.run(cmd, cwd=str(workdir), capture_output=True, text=True,
                           timeout=timeout, stdin=subprocess.DEVNULL,
                           env={**os.environ, **env_extra})
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "timeout", "wall_s": time.perf_counter() - t0}
    wall = time.perf_counter() - t0
    try:
        data = json.loads(p.stdout)
    except Exception:
        return {"ok": False, "error": f"no json (rc={p.returncode}): {p.stderr[-200:]}", "wall_s": wall}
    data["_wall_s"] = wall
    return {"ok": True, "data": data}


def changed_files(workdir: Path) -> list[str]:
    out = subprocess.run(["git", "status", "--porcelain"], cwd=str(workdir),
                         capture_output=True, text=True).stdout
    files = [ln[3:].strip() for ln in out.splitlines() if ln.strip()]
    # Ignore harness artifacts (never part of the task's allowed/forbidden set).
    return [f for f in files if not f.startswith("_") and not f.startswith(".claude")]


VENV_BIN = str(HERE.parent / ".cache" / "venv" / "bin")


def score(task: dict, workdir: Path, result_text: str) -> tuple[bool, str]:
    changed = changed_files(workdir)
    forbidden = task.get("forbidden_files", [])
    allowed = set(task.get("allowed_files", []))
    if forbidden == ["*"] and changed:
        return False, "unrelated_edits"
    for c in changed:
        if c in (task.get("forbidden_files") or []):
            return False, "forbidden_file_changed"
        if allowed and c not in allowed:
            return False, "out_of_scope_edit"
    if task.get("success_cmd"):
        cmd = task["success_cmd"]
        # Run the scorer with a python that has pytest (.cache/venv) on PATH.
        env = {**os.environ, "PATH": VENV_BIN + ":" + os.environ.get("PATH", "")}
        r = subprocess.run(cmd, cwd=str(workdir), shell=True, capture_output=True, text=True,
                           timeout=120, env=env)
        if r.returncode != int(task.get("expected_exit", 0)):
            return False, "tests_failed"
        if task.get("expected") and task["expected"] not in (r.stdout + r.stderr):
            return False, "expected_output_missing"
        return True, "ok"
    if task.get("success_regex"):
        if re.search(task["success_regex"], result_text or ""):
            return True, "ok"
        return False, "wrong_answer"
    return False, "no_scorer"
