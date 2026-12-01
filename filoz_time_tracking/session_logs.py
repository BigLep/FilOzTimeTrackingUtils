"""Name the repo behind untitled Orca rows from Claude Code and Codex session logs.

Timing gets Orca's ``repo ▸ branch ▸ tab`` context by reading Orca's interface,
which an Orca update can break; untitled rows then all look like FilOz. Every
agent session records its working directory and timestamps, so the session the
user was working in during a row names the repo:

- Claude Code: ``~/.claude/projects/*/*.jsonl`` and, for Madison work,
  ``~/Documents/MadisonUltimate/.claude-home/projects/*/*.jsonl``. Each user or
  assistant event carries ``cwd`` and ``timestamp`` (UTC).
- Codex: ``~/.codex/sessions/YYYY/MM/DD/*.jsonl``. ``session_meta`` gives the
  ``cwd``; ``user_message`` and agent events give the times.

Only interactive sessions count: a session needs at least one prompt typed by
the user that day. Automated runs (Orca bots under ``~/.orca/bots``, scheduled
prompts that say "No human is present") and orchestration workers (prompts
that start with "──── From:") are left out, since they run while the user is
elsewhere.

A session's events are grouped into stretches of activity (gaps of at most
``CLUSTER_GAP``), widened by ``LEAD`` before (typing the first prompt) and
``TAIL`` after (reading the last answer). An Orca row goes to the session whose
stretches overlap it most. A row no session overlaps stays unresolved.

The repo is the working directory's first component under an Orca workspace
(``~/orca/workspaces/<repo>/<branch>``) or under one of the segmenter's repo
roots, else its last component. A session in the home directory names no repo.
"""
from __future__ import annotations

import glob
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

CLAUDE_LOG_DIRS = ["~/.claude/projects", "~/Documents/MadisonUltimate/.claude-home/projects"]
CODEX_LOG_DIR = "~/.codex/sessions"
ORCA_WORKSPACES = "~/orca/workspaces"
AUTOMATED_CWD_PARTS = ("/.orca/bots/",)
AUTOMATED_PROMPT_MARKERS = ("No human is present",)
NOT_TYPED_PREFIXES = ("<task-notification", "<local-command", "<command-", "──── From:", "[Orca:", "[Request interrupted")

CLUSTER_GAP = timedelta(minutes=4)
LEAD = timedelta(minutes=3)
TAIL = timedelta(minutes=2)

Interval = tuple[datetime, datetime]


@dataclass
class Session:
    cwd: str
    events: list[datetime] = field(default_factory=list)
    prompts: list[tuple[datetime, str]] = field(default_factory=list)

    @property
    def automated(self) -> bool:
        cwd = self.cwd.rstrip("/") + "/"
        return any(p in cwd for p in AUTOMATED_CWD_PARTS) or any(
            m in text for _, text in self.prompts for m in AUTOMATED_PROMPT_MARKERS)

    def stretches(self) -> list[Interval]:
        out: list[Interval] = []
        for t in sorted(self.events):
            if out and t - out[-1][1] <= CLUSTER_GAP:
                out[-1] = (out[-1][0], t)
            else:
                out.append((t, t))
        return [(s - LEAD, e + TAIL) for s, e in out]


def repo_for_cwd(cwd: str, roots: list[str]) -> str | None:
    """The repo a working directory belongs to, or None for the home directory."""
    path = os.path.normpath(os.path.expanduser(cwd))
    if path == os.path.expanduser("~"):
        return None
    for root in [ORCA_WORKSPACES, *roots]:
        base = os.path.normpath(os.path.expanduser(root))
        if path.startswith(base + os.sep):
            return path[len(base) + 1:].split(os.sep)[0]
    return os.path.basename(path)


def _local(ts: str) -> datetime:
    """A UTC log timestamp as a naive local time, to match activity_slice rows."""
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)


def _typed_text(content) -> str | None:
    if isinstance(content, list):
        parts = [c.get("text", "") for c in content if isinstance(c, dict) and c.get("type") == "text"]
        if not parts:
            return None  # tool results only
        content = " ".join(parts)
    if not isinstance(content, str) or content.startswith(NOT_TYPED_PREFIXES):
        return None
    return content


def _read_claude(path: str, lo: datetime, hi: datetime, sessions: dict[str, Session]) -> None:
    with open(path, errors="ignore") as f:
        for line in f:
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if d.get("type") not in ("user", "assistant") or not d.get("timestamp") or not d.get("cwd"):
                continue
            t = _local(d["timestamp"])
            if not lo <= t < hi:
                continue
            s = sessions.setdefault(f"claude:{d.get('sessionId', path)}", Session(d["cwd"]))
            s.events.append(t)
            if d["type"] == "user" and not d.get("isMeta") and d.get("toolUseResult") is None:
                text = _typed_text(d.get("message", {}).get("content"))
                if text and not text.startswith("Name this chat"):
                    s.prompts.append((t, text))


def _read_codex(path: str, lo: datetime, hi: datetime, sessions: dict[str, Session]) -> None:
    s = Session("")
    with open(path, errors="ignore") as f:
        for line in f:
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            p = d.get("payload") or {}
            if d.get("type") == "session_meta":
                s.cwd = p.get("cwd", "")
            if not d.get("timestamp"):
                continue
            t = _local(d["timestamp"])
            if not lo <= t < hi:
                continue
            s.events.append(t)
            if p.get("type") == "user_message":
                text = _typed_text(str(p.get("message", "")))
                if text:
                    s.prompts.append((t, text))
    if s.cwd and s.events:
        sessions[f"codex:{path}"] = s


def load_sessions(day: str, claude_dirs=None, codex_dir=None) -> list[Session]:
    """Interactive sessions with activity on a day (local time)."""
    lo = datetime.fromisoformat(f"{day}T00:00")
    hi = lo + timedelta(days=1)
    since = lo.astimezone(timezone.utc).timestamp() - 86400  # a file older than this has nothing for the day
    sessions: dict[str, Session] = {}
    for d in CLAUDE_LOG_DIRS if claude_dirs is None else claude_dirs:
        for path in glob.glob(os.path.join(os.path.expanduser(d), "*", "*.jsonl")):
            if os.path.getmtime(path) >= since:
                _read_claude(path, lo, hi, sessions)
    codex = os.path.expanduser(CODEX_LOG_DIR if codex_dir is None else codex_dir)
    for day_dir in {f"{lo:%Y/%m/%d}", f"{lo - timedelta(days=1):%Y/%m/%d}"}:
        for path in glob.glob(os.path.join(codex, day_dir, "*.jsonl")):
            _read_codex(path, lo, hi, sessions)
    return [s for s in sessions.values() if s.prompts and not s.automated]


class SessionIndex:
    """Finds the repo the user was working in at a given time."""

    def __init__(self, sessions: list[Session], roots: list[str]):
        self._spans = [(span, s) for s in sessions for span in s.stretches()]
        self._roots = roots

    def repo_at(self, start: datetime, end: datetime) -> str | None:
        best, best_overlap = None, timedelta(0)
        for (s, e), session in self._spans:
            overlap = min(e, end) - max(s, start)
            if overlap > best_overlap:
                best, best_overlap = session, overlap
        return repo_for_cwd(best.cwd, self._roots) if best else None
