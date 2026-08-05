#!/usr/bin/env python3
"""FROZEN transcript extractors: per-tool-call ledger, per-turn token ledger,
and phase assignments (frozen 8-phase taxonomy + ambiguous_or_mixed).

Reads gzipped transcripts saved by runner.py; writes three JSONL ledgers.
Deterministic; no model calls. Estimated tokens = bytes/4 (labeled estimate).

Phase taxonomy (deterministic evidence rules, applied per assistant turn):
  P1 orientation      first 2 turns with only reads of docs/toplevel OR no tools yet
  P2 retrieval        turn's tools are search/read (Grep/Glob/Read/ls/grep/rg/find/cat/tail/head)
  P3 diagnosis        no tools in turn AND session has prior tool results AND no edit yet
  P4 planning         no tools, explicit plan markers in text ("plan", "steps", "approach")
                      before first edit (checked before P3)
  P5 implementation   turn contains Edit/Write/NotebookEdit or file-mutating bash
  P6 testing_debug    turn runs tests (pytest/go test) or re-runs failing command
  P7 verification     test/inspect AFTER last edit turn (final green run, git diff)
  P8 final_response   the last assistant message (no tools)
  ambiguous_or_mixed  anything else
Priority within a turn: P5 > P6/P7 (edit wins), then tools-based, then text.
"""
from __future__ import annotations

import gzip
import json
import re
import sys
from pathlib import Path

SEARCH_TOOLS = {"Grep", "Glob", "Read", "WebSearch"}
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SEARCH_CMD = re.compile(r"^\s*(grep|rg|find|ls|cat|head|tail|awk|cut|sort|uniq|wc|git (ls-files|log|status|diff))\b")
TEST_CMD = re.compile(r"pytest|python -m pytest|go test")
MUT_CMD = re.compile(r"^\s*(cp|mv|rm|mkdir|touch|sed -i|tee)\b|>\s*\S")
PLAN_TXT = re.compile(r"\b(plan|approach|steps?|strategy)\b", re.I)


def toks(nbytes):
    return round(nbytes / 4)


def parse_run(rdir: Path):
    events = []  # (turn_idx, kind, payload)
    for tf in sorted(rdir.glob("transcript_*.jsonl.gz")):
        with gzip.open(tf, "rt", errors="replace") as f:
            for ln in f:
                try:
                    d = json.loads(ln)
                except Exception:
                    continue
                m = d.get("message") or {}
                role = m.get("role")
                content = m.get("content")
                usage = m.get("usage") or {}
                if role not in ("assistant", "user"):
                    continue
                events.append({"role": role, "content": content, "usage": usage,
                               "ts": d.get("timestamp")})
    return events


def extract(rdir: Path, meta: dict):
    events = parse_run(rdir)
    toolcalls, turns = [], []
    turn_idx = 0
    call_no = 0
    pending = {}  # tool_use_id -> call record
    last_edit_turn = -1
    first_edit_turn = None
    saw_tool_result = False
    assistant_msgs = []
    for ev in events:
        c = ev["content"]
        if ev["role"] == "assistant":
            turn_idx += 1
            u = ev["usage"]
            text = ""
            tools_in_turn = []
            if isinstance(c, list):
                for blk in c:
                    if not isinstance(blk, dict):
                        continue
                    if blk.get("type") == "text":
                        text += blk.get("text") or ""
                    if blk.get("type") == "tool_use":
                        call_no += 1
                        name = blk.get("name") or "?"
                        inp = blk.get("input") or {}
                        cmdtxt = inp.get("command") or inp.get("pattern") or \
                            inp.get("file_path") or json.dumps(inp)[:200]
                        rec = {**meta, "turn": turn_idx, "call_no": call_no,
                               "tool": name,
                               "native": name != "Bash",
                               "cmd_category": (
                                   "test" if name == "Bash" and TEST_CMD.search(str(cmdtxt)) else
                                   "search" if (name in SEARCH_TOOLS or
                                                (name == "Bash" and SEARCH_CMD.match(str(cmdtxt)))) else
                                   "mutate" if (name in EDIT_TOOLS or
                                                (name == "Bash" and MUT_CMD.search(str(cmdtxt)))) else
                                   "other"),
                               "pipes": bool(name == "Bash" and ("|" in str(cmdtxt) or ">" in str(cmdtxt))),
                               "input_bytes": len(str(cmdtxt)),
                               "input_head": str(cmdtxt)[:160]}
                        pending[blk.get("id")] = rec
                        tools_in_turn.append(rec)
            elif isinstance(c, str):
                text = c
            assistant_msgs.append({"turn": turn_idx, "text": text,
                                   "tools": tools_in_turn, "usage": u})
            turns.append({**meta, "turn": turn_idx,
                          "input_tokens": u.get("input_tokens"),
                          "output_tokens": u.get("output_tokens"),
                          "cache_creation_tokens": u.get("cache_creation_input_tokens"),
                          "cache_read_tokens": u.get("cache_read_input_tokens"),
                          "tool_calls": len(tools_in_turn),
                          "text_chars": len(text)})
        else:  # user: tool results
            if isinstance(c, list):
                for blk in c:
                    if isinstance(blk, dict) and blk.get("type") == "tool_result":
                        saw_tool_result = True
                        tc = blk.get("content")
                        out = tc if isinstance(tc, str) else "".join(
                            x.get("text", "") for x in tc if isinstance(x, dict)) \
                            if isinstance(tc, list) else ""
                        rec = pending.pop(blk.get("tool_use_id"), None)
                        if rec is not None:
                            rec["output_bytes"] = len(out)
                            rec["output_tokens_est"] = toks(len(out))
                            rec["truncated_marker"] = "[Full output" in out
                            rec["search_group_marker"] = bool(
                                re.search(r"\d+ matches across \d+ files", out))
                            toolcalls.append(rec)
    # repeated retrieval: same normalized search input seen before
    seen = {}
    for tcall in toolcalls:
        if tcall["cmd_category"] == "search":
            key = re.sub(r"\s+", " ", tcall["input_head"].strip())[:120]
            tcall["repeated_retrieval"] = key in seen
            seen[key] = True
    # phase assignment per assistant turn
    edit_turns = [t["turn"] for t in toolcalls if t["cmd_category"] == "mutate"]
    test_turns = [t["turn"] for t in toolcalls if t["cmd_category"] == "test"]
    first_edit_turn = min(edit_turns) if edit_turns else None
    last_edit_turn = max(edit_turns) if edit_turns else None
    phases = []
    n = len(assistant_msgs)
    for i, am in enumerate(assistant_msgs):
        t = am["turn"]
        cats = {x["cmd_category"] for x in am["tools"]}
        if i == n - 1 and not am["tools"]:
            ph = "P8_final_response"
        elif "mutate" in cats:
            ph = "P5_implementation"
        elif "test" in cats:
            ph = ("P7_verification" if last_edit_turn and t > last_edit_turn
                  else "P6_testing_debug")
        elif "search" in cats:
            ph = ("P1_orientation" if t <= 2 and not saw_tool_result and i <= 1
                  else "P2_retrieval")
        elif not am["tools"]:
            if first_edit_turn and t < first_edit_turn and PLAN_TXT.search(am["text"] or ""):
                ph = "P4_planning"
            elif i > 0:
                ph = "P3_diagnosis"
            else:
                ph = "P1_orientation"
        else:
            ph = "ambiguous_or_mixed"
        phases.append({**meta, "turn": t, "phase": ph,
                       "output_tokens": am["usage"].get("output_tokens"),
                       "cache_read_tokens": am["usage"].get("cache_read_input_tokens"),
                       "cache_creation_tokens": am["usage"].get("cache_creation_input_tokens"),
                       "tool_calls": len(am["tools"]),
                       "tool_output_tokens_est": sum(
                           x.get("output_tokens_est") or 0 for x in am["tools"])})
    return toolcalls, turns, phases


def main(results_path: Path, runs_root: Path, outdir: Path, splits=("calibration",
                                                                    "characterization",
                                                                    "holdout")):
    rows = [json.loads(l) for l in results_path.read_text().splitlines()]
    tc_f = open(outdir / "ledger_tool_calls.jsonl", "w")
    tn_f = open(outdir / "ledger_turns.jsonl", "w")
    ph_f = open(outdir / "phase_assignments.jsonl", "w")
    done = 0
    for r in rows:
        if r.get("status") != "completed" or r.get("split") not in splits:
            continue
        rdir = runs_root / r["phase"] / r["run_id"]
        if not rdir.exists():
            continue
        meta = {k: r[k] for k in ("run_id", "arm", "task_id", "family", "difficulty",
                                  "model", "effort", "rep", "phase", "split")}
        try:
            tcs, tns, phs = extract(rdir, meta)
        except Exception as e:
            print("EXTRACT_FAIL", r["run_id"], e)
            continue
        for x in tcs:
            tc_f.write(json.dumps(x) + "\n")
        for x in tns:
            tn_f.write(json.dumps(x) + "\n")
        for x in phs:
            ph_f.write(json.dumps(x) + "\n")
        done += 1
    print(f"extracted {done} runs")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", required=True)
    ap.add_argument("--runs-root", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--splits", default="calibration,characterization")
    a = ap.parse_args()
    main(Path(a.results), Path(a.runs_root), Path(a.outdir),
         tuple(a.splits.split(",")))
