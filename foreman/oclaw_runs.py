#!/usr/bin/env python3
"""Shared reader for OpenClaw's subagent_runs table.

OpenClaw v12 (2026.12) rewrote `subagent_runs` from a wide, column-per-field
table into a compact pointer table: only `run_id, created_at, payload_json`
(+ session-pointer columns) remain. All the rich run data (task, label, model,
timing, status, result) now lives inside the `payload_json` blob.

Both Dash (portfolio/server.py) and Foreman (doctor.py) used to SELECT the old
columns directly and broke with `no such column: label` after the upgrade.

This module reads the new shape and normalizes each run back to the FLAT dict
the old consumers expect (snake_case keys), so callers need minimal changes and
stay resilient to future payload reshuffles (everything is a .get with fallback).
"""
import json
import os
import sqlite3

STATE_DB = os.environ.get("OPENCLAW_STATE_DB", "/root/.openclaw/state/openclaw.sqlite")


def _ms(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _normalize(run_id, created_at, payload_json):
    """Flatten one payload_json blob into the legacy snake_case row shape."""
    try:
        p = json.loads(payload_json or "{}")
    except Exception:
        p = {}
    execu = p.get("execution") or {}
    comp = p.get("completion") or {}
    outcome = execu.get("outcome")
    outcome_json = ""
    if outcome is not None:
        outcome_json = outcome if isinstance(outcome, str) else json.dumps(outcome)
    started = _ms(execu.get("startedAt")) or _ms(p.get("sessionStartedAt"))
    ended = _ms(execu.get("endedAt"))
    return {
        "run_id": run_id,
        "created_at": _ms(created_at),
        "child_session_key": p.get("childSessionKey"),
        "requester_display_key": p.get("requesterDisplayKey") or p.get("requesterSessionKey"),
        "task": p.get("task") or "",
        "task_name": p.get("taskName") or "",
        "label": p.get("label") or "",
        "model": p.get("model") or "",
        "workspace_dir": p.get("workspaceDir") or p.get("agentDir") or "",
        "spawn_mode": p.get("spawnMode") or "",
        "started_at": started,
        "ended_at": ended,
        "ended_reason": p.get("endedReason") or execu.get("status") or "",
        "status": execu.get("status") or "",
        "outcome_json": outcome_json,
        "frozen_result_text": comp.get("resultText") or "",
    }


def read_runs(limit=200, newest_first=True, strict=False):
    """Return normalized run dicts (newest first by default). Read-only, safe."""
    order = "DESC" if newest_first else "ASC"
    try:
        con = sqlite3.connect(f"file:{STATE_DB}?mode=ro", uri=True, timeout=2.0)
        rows = con.execute(
            "SELECT run_id, created_at, payload_json FROM subagent_runs "
            f"ORDER BY created_at {order} LIMIT ?", (int(limit),)).fetchall()
        con.close()
    except Exception:
        if strict:
            raise
        return []
    return [_normalize(*r) for r in rows]


# ---- Foreman doctor.py compatibility ---------------------------------------
# doctor.py unpacks rows positionally: `for run_id, label, ws, started, ended in ...`
# so these return TUPLES in exactly the old SELECT column order, newest first.
_DOCTOR_COLS = ("run_id", "label", "workspace_dir", "started_at", "ended_at")


def _as_doctor_tuple(r):
    return tuple(r[c] for c in _DOCTOR_COLS)


def done_jobs(window_h, limit=100):
    """Finished runs whose ended_at falls within the last window_h hours.
    Returns (run_id, label, workspace_dir, started_at, ended_at) tuples."""
    import time
    cutoff = (time.time() - window_h * 3600) * 1000
    out = [r for r in read_runs(limit=400)
           if r["ended_at"] is not None and r["ended_at"] >= cutoff]
    out.sort(key=lambda r: r["ended_at"], reverse=True)
    return [_as_doctor_tuple(r) for r in out[:limit]]


def running_jobs(limit=50):
    """Runs that have not ended yet.
    Returns (run_id, label, workspace_dir, started_at, ended_at) tuples."""
    out = [r for r in read_runs(limit=200) if r["ended_at"] is None][:limit]
    return [_as_doctor_tuple(r) for r in out]
