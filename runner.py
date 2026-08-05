#!/usr/bin/env python3
"""Benchmark-validation campaign runner — 4 frozen arms, strict block pairing.

Block = task × model × effort × rep. Every block runs all 4 arms sequentially
in a per-block randomized order, each from an identical fresh workdir and a
fresh fake $HOME. Blocks execute in parallel (workers). Ledger = actual billed
total_cost_usd only. Hard cap enforced before each block.

Raw materials preserved per run for the frozen analysis scripts: out.json,
gzipped transcripts, gate_trace.jsonl, stats.db savings summary, work.diff.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import gzip
import json
import os
import random
import re
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRATCH = Path(os.environ.get("BVC_SCRATCH", "/tmp/bvc-scratch")) / "bvc_runs"
SYNTH = Path(os.environ.get("BVC_SYNTH", "/tmp/bvc-synth"))
CLAUDE = os.environ.get(
    "CLAUDE_CODE_EXECPATH",
    str(Path.home() / ".vscode/extensions/anthropic.claude-code-2.1.201-linux-x64/"
        "resources/native-binary/claude"))
ENV_LOCAL = Path(os.environ.get("BVC_ENV_FILE", str(HERE / ".env.local")))
VENV_BIN = os.environ.get("BVC_VENV_BIN", str(HERE / ".cache" / "venv" / "bin"))
S1BIN = Path(os.environ.get("BVC_ARM_BIN", str(HERE / "bin")))

MODELS = {"haiku": "claude-haiku-4-5", "sonnet": "claude-sonnet-5",
          "opus": "claude-opus-4-8"}
PER_RUN_BUDGET = 4.00
HARD_CAP = 1000.0
SEED = 20260707

RTK_V076 = S1BIN / "rtk_v076"
RTK_9GATE = S1BIN / "rtk_gates_phase1_guarded"
FULL9_ENV = {
    "RTK_GATE_TRACE": "1", "RTK_QUERY_PROPAGATION": "1",
    "RTK_RETRIEVAL_RANKING": "1", "RTK_QUERY_AWARE_RANKING": "1",
    "RTK_LEXICAL_RANKING": "1", "RTK_EMBEDDING_RANKING": "1",
    "RTK_EMBEDDING_URL": "http://127.0.0.1:8876/embed",
    "RTK_TASK_FAMILY_ROUTER": "1", "RTK_TASK_FAMILY_PRESERVE": "1",
    "RTK_STRUCTURAL_RETRIEVAL": "1", "RTK_STATE_FOCUS_CACHE": "1",
}
ARMS = {
    "baseline_claude_code": {"binary": None, "env": {}},
    "rtk_v0.7.6": {"binary": RTK_V076, "env": {}},
    "observer_rtk_full_9gate_f1d7d32": {"binary": RTK_9GATE, "env": FULL9_ENV,
                                               "needs_sidecar": True},
    "headroom_v0.27.0": {"binary": None, "env": {}, "headroom": True},
}
ALLOW = ["Read", "Grep", "Glob", "Edit", "Write",
         "Bash(grep:*)", "Bash(rg:*)", "Bash(find:*)", "Bash(ls:*)", "Bash(cat:*)",
         "Bash(head:*)", "Bash(tail:*)", "Bash(wc:*)", "Bash(echo:*)", "Bash(cut:*)",
         "Bash(python:*)", "Bash(python3:*)", "Bash(pytest:*)", "Bash(sed:*)",
         "Bash(awk:*)", "Bash(sort:*)", "Bash(uniq:*)", "Bash(jq:*)", "Bash(cp:*)",
         "Bash(cmp:*)", "Bash(diff:*)", "Bash(git status:*)", "Bash(git diff:*)",
         "Bash(git log:*)", "Bash(git ls-files:*)", "Bash(sh:*)", "Bash(bash:*)"]

TASKS = {json.loads(l)["task_id"]: json.loads(l)
         for l in (HERE / "deliverables" / "FROZEN_TASK_MANIFEST.jsonl").read_text().splitlines()}
_EXP = HERE / "deliverables" / "FROZEN_TASK_MANIFEST_EXPANSION.jsonl"
if _EXP.exists():
    TASKS.update({json.loads(l)["task_id"]: json.loads(l)
                  for l in _EXP.read_text().splitlines()})
EFFORT_SLICE = ["lex_cobra_setargs", "sem_click_ansi", "log_prod_hard",
                "dbg_local_window", "dbg_multi_orders", "long_click_audit",
                "review_security", "neg_tiny_ls"]
STRESS_SLICE = ["log_prod_hard", "long_synth_incident", "dbg_multi_batch",
                "arch_click_cmdname", "ref_migrate_retry", "neg_sum_numbers"]

LOCK = threading.Lock()
SPENT = 0.0


# ---------------- settings / env ----------------

def make_settings(sysdir: Path) -> dict:
    sysdir.mkdir(parents=True, exist_ok=True)
    out = {}
    for name, spec in ARMS.items():
        s = {"permissions": {"defaultMode": "acceptEdits", "allow": ALLOW}}
        binp = spec["binary"]
        if binp is not None:
            ihome = sysdir / (re.sub(r"[^\w]", "_", name) + "_ihome")
            if ihome.exists():
                shutil.rmtree(ihome)
            ihome.mkdir(parents=True)
            subprocess.run([str(binp), "install", "--agent", "claude-code", "-y"],
                           cwd=str(ihome), capture_output=True, text=True,
                           env={**os.environ, "HOME": str(ihome)})
            sfile = ihome / ".claude" / "settings.json"
            txt = re.sub(r'"[^"]*?/rtk hook"', f'"{binp} hook"', sfile.read_text())
            s = json.loads(txt)
            s.setdefault("permissions", {})
            s["permissions"].update(defaultMode="acceptEdits", allow=ALLOW)
        p = sysdir / (re.sub(r"[^\w]", "_", name) + ".settings.json")
        p.write_text(json.dumps(s, indent=1))
        out[name] = p
    return out


def load_api_key() -> str:
    for line in ENV_LOCAL.read_text().splitlines():
        if line.startswith("ANTHROPIC_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    raise RuntimeError("no key")


def clean_env(api_key: str) -> dict:
    env = {k: v for k, v in os.environ.items()
           if not re.match(r"^(CLAUDE|ANTHROPIC|RTK)", k)}
    env["ANTHROPIC_API_KEY"] = api_key
    env["PATH"] = VENV_BIN + ":" + env.get("PATH", "")
    return env


def start_headroom(port=8799):
    hr = Path(VENV_BIN) / "headroom"
    env = {**os.environ, "HEADROOM_TELEMETRY": "off"}
    log = open(HERE / "headroom_proxy.log", "a")
    proc = subprocess.Popen([str(hr), "proxy", "--port", str(port)],
                            stdout=log, stderr=subprocess.STDOUT, env=env)
    import socket
    for _ in range(40):
        time.sleep(1)
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=2):
                return proc, f"http://127.0.0.1:{port}"
        except OSError:
            if proc.poll() is not None:
                return None, None
    proc.terminate()
    return None, None


def sidecar_ok() -> bool:
    import urllib.request
    try:
        req = urllib.request.Request("http://127.0.0.1:8876/embed",
                                     data=b'{"texts":["hc"]}', method="POST")
        return b"embeddings" in urllib.request.urlopen(req, timeout=30).read()
    except Exception:
        return False


# ---------------- workdir & judges ----------------

def repo_src(task) -> Path:
    if task["repo"] == "synth":
        return SYNTH / "base"
    return HERE / "fixtures" / "repos" / task["repo"]


def prepare_workdir(task, dest: Path, env: dict):
    shutil.copytree(repo_src(task), dest, symlinks=True)
    if task.get("overlay"):
        ov = SYNTH / "overlays" / task["overlay"]
        for f in ov.rglob("*"):
            if f.is_file():
                t = dest / f.relative_to(ov)
                t.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(f, t)
    for cmd in (["git", "init", "-q"], ["git", "add", "-A"],
                ["git", "commit", "-qm", "base"]):
        subprocess.run(cmd, cwd=dest, env=env, capture_output=True)


def changed_files(workdir: Path):
    out = subprocess.run(["git", "status", "--porcelain"], cwd=str(workdir),
                         capture_output=True, text=True).stdout
    fs = [ln[3:].strip() for ln in out.splitlines() if ln.strip()]
    return [f for f in fs if not f.startswith(".claude") and "__pycache__" not in f
            and ".pytest_cache" not in f and not f.endswith(".pyc")]


GT = json.loads((SYNTH / "ground_truth.json").read_text())


def judge(task, workdir: Path, result_text: str, env: dict, dyn_expected):
    changed = changed_files(workdir)
    forb = task.get("forbidden_files", [])
    allowed = set(task.get("allowed_files", []))
    if forb == ["*"] and changed:
        return False, "unrelated_edits"
    for c in changed:
        bad = any(c == f or (f.endswith("/") and c.startswith(f))
                  for f in forb if f != "*")
        if bad:
            return False, "forbidden_file_changed"
        if allowed and c not in allowed and forb != ["*"]:
            return False, "out_of_scope_edit"
    j = task["judge"]
    if j.get("cmd"):
        r = subprocess.run(j["cmd"], cwd=str(workdir), shell=True,
                           capture_output=True, text=True, timeout=240, env=env)
        if r.returncode != 0:
            return False, "judge_cmd_failed"
    if j.get("file_check"):
        r = subprocess.run(j["file_check"], cwd=str(workdir), shell=True,
                           capture_output=True, text=True, timeout=120, env=env)
        if r.returncode != 0:
            return False, "artifact_check_failed"
    if j.get("dynamic_count") and dyn_expected is not None:
        if not re.search(rf"\b{dyn_expected}\b", result_text or ""):
            return False, f"dynamic_count_missing:{dyn_expected}"
    for rx in j.get("regexes", []):
        if not re.search(rx, result_text or ""):
            return False, f"missing_answer_part:{rx[:30]}"
    if j.get("block"):
        for line in GT[j["block"]]:
            if line not in (result_text or ""):
                return False, "exact_block_line_missing"
    return True, "ok"


# ---------------- harvest ----------------

def harvest(runhome: Path, rdir: Path):
    info = {"gate_trace_lines": 0, "gate_routes": 0, "gate_qp": 0, "gate_skips": 0,
            "rtk_rows": 0, "tool_orig_tok": 0, "tool_comp_tok": 0, "transcripts": 0}
    p = runhome / ".rtk" / "gate_trace.jsonl"
    if p.exists():
        lines = p.read_text().splitlines()
        info["gate_trace_lines"] = len(lines)
        for ln in lines:
            try:
                t = json.loads(ln)
            except Exception:
                continue
            info["gate_routes"] += 1 if t.get("route_search_group") else 0
            info["gate_qp"] += 1 if t.get("query_present") else 0
            info["gate_skips"] += 1 if t.get("skip_reason") == "pipe_or_redirect" else 0
        shutil.copy(p, rdir / "gate_trace.jsonl")
    db = runhome / ".rtk" / "stats.db"
    if db.exists():
        import sqlite3
        try:
            con = sqlite3.connect(str(db))
            rows = list(con.execute("select original_tokens, compressed_tokens from savings"))
            con.close()
            info["rtk_rows"] = len(rows)
            info["tool_orig_tok"] = sum(r[0] or 0 for r in rows)
            info["tool_comp_tok"] = sum(r[1] or 0 for r in rows)
            shutil.copy(db, rdir / "stats.db")
        except Exception:
            pass
    proj = runhome / ".claude" / "projects"
    if proj.exists():
        for i, f in enumerate(sorted(proj.rglob("*.jsonl"))):
            with open(f, "rb") as src, gzip.open(rdir / f"transcript_{i}.jsonl.gz", "wb") as dst:
                shutil.copyfileobj(src, dst)
            info["transcripts"] += 1
    return info


# ---------------- block execution ----------------

def run_block(block, settings, base_env, headroom_url, outdir):
    global SPENT
    task = TASKS[block["task_id"]]
    order = list(ARMS)
    random.Random(SEED + block["block_idx"]).shuffle(order)
    genv = {**base_env, "GIT_AUTHOR_NAME": "bench", "GIT_AUTHOR_EMAIL": "b@b",
            "GIT_COMMITTER_NAME": "bench", "GIT_COMMITTER_EMAIL": "b@b"}
    rows = []
    for arm in order:
        with LOCK:
            if SPENT >= block["cap"]:
                rows.append({"block_id": block["block_id"], "arm": arm,
                             "status": "not_run", "failure_reason": "budget_cap"})
                continue
        run_id = f"{block['block_id']}__{re.sub(r'[^A-Za-z0-9]+', '_', arm)}"
        rdir = SCRATCH / block["phase"] / run_id
        if rdir.exists():
            shutil.rmtree(rdir)
        rdir.mkdir(parents=True)
        work, runhome = rdir / "work", rdir / "home"
        runhome.mkdir()
        prepare_workdir(task, work, genv)
        dyn = None
        if task["judge"].get("dynamic_count"):
            dyn = subprocess.run(task["judge"]["dynamic_count"], cwd=work, shell=True,
                                 capture_output=True, text=True).stdout.strip()
        env = {**base_env, "HOME": str(runhome), **ARMS[arm]["env"]}
        if ARMS[arm].get("headroom"):
            env["ANTHROPIC_BASE_URL"] = headroom_url
        cmd = [CLAUDE, "-p", task["prompt"], "--output-format", "json",
               "--add-dir", str(work), "--model", MODELS[block["model"]],
               "--effort", block["effort"], "--max-turns", str(task["max_turns"]),
               "--permission-mode", "acceptEdits", "--settings", str(settings[arm]),
               "--setting-sources", "project", "--max-budget-usd", str(PER_RUN_BUDGET)]
        t0 = time.perf_counter()
        try:
            p = subprocess.run(cmd, cwd=str(work), capture_output=True, text=True,
                               timeout=task["timeout"], stdin=subprocess.DEVNULL, env=env)
            err = None
        except subprocess.TimeoutExpired:
            p, err = None, "timeout"
        wall = time.perf_counter() - t0
        row = {"run_id": run_id, "block_id": block["block_id"],
               "block_idx": block["block_idx"], "phase": block["phase"],
               "arm": arm, "task_id": task["task_id"], "family": task["family"],
               "difficulty": task["difficulty"], "split": task["split"],
               "repo": task["repo"], "repo_rev": task["repo_rev"],
               "model": MODELS[block["model"]], "effort": block["effort"],
               "rep": block["rep"], "wall_s": round(wall, 2),
               "claude_code_version": "2.1.201",
               "arm_order_pos": order.index(arm),
               "cost_usd": None, "cost_source": "unavailable",
               "timestamp": datetime.now(timezone.utc).isoformat()}
        data = None
        if err:
            row.update(status="failed", success=False, failure_reason="timeout_wall",
                       infra_failure=False)
        else:
            try:
                data = json.loads(p.stdout)
            except Exception:
                row.update(status="failed", success=False, infra_failure=True,
                           failure_reason=f"no_json rc={p.returncode}:{p.stderr[-140:]}")
        if data is not None:
            u = data.get("usage") or {}
            cost = data.get("total_cost_usd")
            mu = data.get("modelUsage") or {}
            row.update(status="completed", cost_usd=cost,
                       cost_source="actual_billed" if cost is not None else "unavailable",
                       num_turns=data.get("num_turns"),
                       duration_ms=data.get("duration_ms"),
                       subtype=data.get("subtype"),
                       input_tokens=u.get("input_tokens"),
                       output_tokens=u.get("output_tokens"),
                       cache_creation_tokens=u.get("cache_creation_input_tokens"),
                       cache_read_tokens=u.get("cache_read_input_tokens"),
                       model_ids=sorted(mu.keys()),
                       is_error=data.get("is_error"),
                       permission_denials=len(data.get("permission_denials") or []),
                       result_text=(data.get("result") or "")[:1200])
            (rdir / "out.json").write_text(p.stdout)
            if data.get("is_error") or data.get("subtype") == "error_max_turns":
                reason = ("max_turns_exhausted" if data.get("subtype") == "error_max_turns"
                          else f"api_error:{(data.get('result') or '')[:60]}")
                row.update(success=False, failure_reason=reason,
                           infra_failure="Credit balance" in (data.get("result") or ""))
            else:
                try:
                    ok, reason = judge(task, work, data.get("result") or "", genv, dyn)
                except Exception as e:
                    ok, reason = False, f"judge_exception:{e}"
                row.update(success=ok, failure_reason=None if ok else reason,
                           infra_failure=False)
        row.update(harvest(runhome, rdir))
        diff = subprocess.run(["git", "diff"], cwd=work, capture_output=True,
                              text=True).stdout
        if diff:
            (rdir / "work.diff").write_text(diff[:400000])
        shutil.rmtree(work, ignore_errors=True)
        shutil.rmtree(runhome, ignore_errors=True)
        with LOCK:
            SPENT += row.get("cost_usd") or 0.0
            with open(outdir / "results.jsonl", "a") as f:
                f.write(json.dumps(row) + "\n")
            with open(outdir / "COST_LEDGER.csv", "a") as f:
                f.write(f"{row['run_id']},{block['phase']},{arm},{task['task_id']},"
                        f"{MODELS[block['model']]},{block['effort']},{block['rep']},"
                        f"{row.get('cost_usd')},{row.get('cost_source')},"
                        f"{round(SPENT, 4)},{row['timestamp']}\n")
            print(f"[{run_id}] {row.get('status')} success={row.get('success')} "
                  f"cost=${row.get('cost_usd') or 0:.4f} spent=${SPENT:.2f}", flush=True)
        rows.append(row)
    return rows


def build_blocks(phase, cap):
    specs = []
    if phase == "calibration":
        tids = [t for t, v in TASKS.items() if v["split"] == "calibration"]
        for t in tids:
            specs.append((t, "haiku", "high", 1))
        specs.append(("neg_sum_numbers", "sonnet", "high", 1))
        specs.append(("neg_sum_numbers", "opus", "high", 1))
    elif phase == "C1":
        tids = [t for t, v in TASKS.items() if v["split"] == "characterization"]
        for t in tids:
            for eff in ("low", "high"):
                for rep in (1, 2):
                    specs.append((t, "haiku", eff, rep))
    elif phase == "C2":
        tids = [t for t, v in TASKS.items() if v["split"] == "characterization"]
        for t in tids:
            for rep in (1, 2):
                specs.append((t, "sonnet", "high", rep))
    elif phase == "C3":
        for t in EFFORT_SLICE:
            for eff in ("medium", "xhigh", "max"):
                specs.append((t, "haiku", eff, 1))
    elif phase == "C4":
        for t in EFFORT_SLICE:
            specs.append((t, "sonnet", "low", 1))
    elif phase == "stress":
        for t in STRESS_SLICE:
            specs.append((t, "opus", "high", 1))
    elif phase == "holdout":
        tids = [t for t, v in TASKS.items() if v["split"] == "holdout"]
        for t in tids:
            for m in ("haiku", "sonnet"):
                for rep in (1, 2, 3):
                    specs.append((t, m, "high", rep))
    elif phase == "e_cal":
        for t in ["f_lex_stream_ctx", "g_large_funcs_CAL", "e_dep_queryparser",
                  "s_pipe_sort_order", "s_bug_env_precedence", "f_large_defs",
                  "c_lex_choice", "s_data_orders"]:
            t = t.replace("_CAL", "")
            specs.append((t, "haiku", "high", 1))
    elif phase == "e_char_c1":
        tids = [t for t, v in TASKS.items() if v["split"] == "e_characterization"]
        for t in tids:
            for eff in ("low", "high"):
                for rep in (1, 2):
                    specs.append((t, "haiku", eff, rep))
    elif phase == "e_char_c2":
        tids = [t for t, v in TASKS.items() if v["split"] == "e_characterization"]
        for t in tids:
            for rep in (1, 2):
                specs.append((t, "sonnet", "high", rep))
    elif phase == "e_char_c3":
        tids = [t for t, v in TASKS.items()
                if v.get("effort_slice") and v["split"] == "e_characterization"]
        for t in tids:
            for eff in ("medium", "xhigh", "max"):
                specs.append((t, "haiku", eff, 1))
            specs.append((t, "sonnet", "low", 1))
    elif phase == "e_char_opus":
        tids = [t for t, v in TASKS.items()
                if v.get("opus_set") and v["split"] == "e_characterization"]
        for t in tids:
            specs.append((t, "opus", "high", 1))
        lowset = [t for t in tids if TASKS[t].get("effort_slice")]
        for t in lowset:
            specs.append((t, "opus", "low", 1))
    elif phase == "e_holdout":
        tids = [t for t, v in TASKS.items() if v["split"] == "e_holdout"]
        for t in tids:
            for m in ("haiku", "sonnet"):
                for rep in (1, 2):
                    specs.append((t, m, "high", rep))
            if TASKS[t].get("opus_set"):
                specs.append((t, "opus", "high", 1))
    rng = random.Random(SEED)
    rng.shuffle(specs)
    blocks = []
    for i, (t, m, e, r) in enumerate(specs):
        blocks.append({"task_id": t, "model": m, "effort": e, "rep": r,
                       "block_idx": i, "phase": phase, "cap": cap,
                       "block_id": f"{phase}_{i:04d}_{t}_{m}_{e}_r{r}"})
    return blocks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", required=True,
                    choices=["calibration", "C1", "C2", "C3", "C4", "stress", "holdout",
                             "e_cal", "e_char_c1", "e_char_c2", "e_char_c3",
                             "e_char_opus", "e_holdout"])
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--spent-so-far", type=float, required=True)
    ap.add_argument("--phase-cap", type=float, required=True,
                    help="absolute cumulative-$ ceiling for this invocation")
    args = ap.parse_args()

    global SPENT
    SPENT = args.spent_so_far
    cap = min(args.phase_cap, HARD_CAP)
    SCRATCH.mkdir(parents=True, exist_ok=True)
    settings = make_settings(SCRATCH / "systems")
    base_env = clean_env(load_api_key())

    if not sidecar_ok():
        raise RuntimeError("embedding sidecar down — start embed_sidecar.py 8876 first")
    hproc, headroom_url = start_headroom()
    if not headroom_url:
        raise RuntimeError("headroom proxy failed to start")

    blocks = build_blocks(args.phase, cap)
    ledger = HERE / "deliverables" / "COST_LEDGER.csv"
    if not ledger.exists():
        ledger.write_text("run_id,phase,arm,task_id,model,effort,rep,cost_usd,"
                          "cost_source,spent_cumulative,timestamp\n")
    print(f"phase={args.phase}: {len(blocks)} blocks x 4 arms = {len(blocks)*4} runs; "
          f"spent=${SPENT:.2f} cap=${cap:.0f}", flush=True)

    outdir = HERE / "deliverables"
    with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
        list(ex.map(lambda b: run_block(b, settings, base_env, headroom_url, outdir),
                    blocks))
    if hproc:
        hproc.terminate()
    print(f"DONE phase={args.phase} spent=${SPENT:.2f}", flush=True)


if __name__ == "__main__":
    main()
