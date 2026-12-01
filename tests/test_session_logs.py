"""Tests for naming untitled Orca rows' repos from session logs (stdlib unittest)."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from filoz_time_tracking import segment_activity
from filoz_time_tracking.segment_activity import Cls, load_rows
from filoz_time_tracking.session_logs import Session, SessionIndex, load_sessions, repo_for_cwd

DAY = "2026-11-30"


def at(hhmm: str) -> datetime:
    return datetime.fromisoformat(f"{DAY}T{hhmm}")


def utc(hhmm: str) -> str:
    """A log timestamp (UTC, Z suffix) for a local time on DAY."""
    return at(hhmm).astimezone().astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


class RepoForCwdTest(unittest.TestCase):
    roots = ["~/Documents/Code/FilOzProjects", "~/Claude/Projects"]

    def test_orca_workspace_names_its_repo(self):
        self.assertEqual(repo_for_cwd("~/orca/workspaces/curio/migrate-to-runson", self.roots), "curio")

    def test_subfolder_of_a_root_names_the_top_repo(self):
        self.assertEqual(repo_for_cwd("~/Claude/Projects/MacAndDeviceTroubleshooting/PasswordMigration", self.roots), "MacAndDeviceTroubleshooting")

    def test_other_directories_use_their_name(self):
        self.assertEqual(repo_for_cwd("~/Documents/Code/github-as-code", self.roots), "github-as-code")

    def test_home_directory_names_no_repo(self):
        self.assertIsNone(repo_for_cwd("~", self.roots))


class SessionTest(unittest.TestCase):
    def test_bot_and_no_human_runs_are_automated(self):
        self.assertTrue(Session(os.path.expanduser("~/.orca/bots/daily-standup-notes")).automated)
        self.assertTrue(Session("/x", prompts=[(at("07:15"), "Run the skill. No human is present: ...")]).automated)
        self.assertFalse(Session("/x", prompts=[(at("07:15"), "why are workflow runs failing?")]).automated)

    def test_stretches_split_on_gaps_and_widen(self):
        s = Session("/x", events=[at("10:00"), at("10:03"), at("10:20")])
        self.assertEqual(s.stretches(), [(at("09:57"), at("10:05")), (at("10:17"), at("10:22"))])


class SessionIndexTest(unittest.TestCase):
    def test_row_goes_to_the_session_overlapping_it_most(self):
        a = Session("~/orca/workspaces/curio/x", events=[at("10:00"), at("10:30")])  # two stretches
        b = Session("~/Claude/Projects/LifeWithKids", events=[at("10:10"), at("10:12"), at("10:14")])
        index = SessionIndex([a, b], ["~/Claude/Projects"])
        self.assertEqual(index.repo_at(at("10:09"), at("10:15")), "LifeWithKids")
        self.assertEqual(index.repo_at(at("10:28"), at("10:31")), "curio")
        self.assertIsNone(index.repo_at(at("12:00"), at("12:05")))


class LoadSessionsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel: str, records: list[dict]) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(json.dumps(r) for r in records) + "\n")

    def test_reads_interactive_claude_and_codex_sessions(self):
        cwd = "/work/ChristmasLights"
        self.write("claude/p1/a.jsonl", [
            {"type": "user", "cwd": cwd, "sessionId": "a", "timestamp": utc("19:00"), "message": {"content": "add the light show"}},
            {"type": "assistant", "cwd": cwd, "sessionId": "a", "timestamp": utc("19:02"), "message": {"content": []}},
        ])
        self.write("claude/p2/b.jsonl", [  # a scheduled run: left out
            {"type": "user", "cwd": "/work/x", "sessionId": "b", "timestamp": utc("07:15"), "message": {"content": "Run it. No human is present."}},
        ])
        self.write("claude/p3/c.jsonl", [  # an orchestration worker: no typed prompt, left out
            {"type": "user", "cwd": "/work/y", "sessionId": "c", "timestamp": utc("09:00"), "message": {"content": "──── From: worker"}},
        ])
        self.write(f"codex/{DAY.replace('-', '/')}/r.jsonl", [
            {"type": "session_meta", "timestamp": utc("11:00"), "payload": {"cwd": "/work/tpm-utils"}},
            {"type": "event_msg", "timestamp": utc("11:01"), "payload": {"type": "user_message", "message": "fix the board"}},
        ])
        sessions = load_sessions(DAY, claude_dirs=[str(self.root / "claude")], codex_dir=str(self.root / "codex"))
        self.assertEqual(sorted(s.cwd for s in sessions), ["/work/ChristmasLights", "/work/tpm-utils"])


class LoadRowsWithSessionLogsTest(unittest.TestCase):
    SLICE = (f"Time range: {DAY} – {DAY}\n"
             "14:20:00-14:31:00 | 11m | Orca | (no title) | (Unassigned)\n"
             "14:31:00-14:40:00 | 9m | Orca | (no title) | (Unassigned)\n")

    def test_untitled_orca_rows_take_the_session_repo(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write(self.SLICE)
        self.addCleanup(os.unlink, f.name)
        index = SessionIndex([Session("~/Claude/Projects/MacAndDeviceTroubleshooting/PasswordMigration",
                                      events=[at("14:20"), at("14:25"), at("14:29")])], ["~/Claude/Projects"])
        with mock.patch.object(segment_activity, "session_index", return_value=index), \
             mock.patch.object(segment_activity, "orca_repo_class", side_effect=lambda t: Cls.PERSONAL if t.startswith("MacAnd") else Cls.FILOZ):
            rows = load_rows(f.name, session_logs=True)
        self.assertEqual([(r[3], r[4]) for r in rows], [
            ("MacAndDeviceTroubleshooting ▸ (session log)", Cls.PERSONAL),
            ("(no title)", Cls.FILOZ),  # starts where the session's widened stretch ends (14:31): no overlap
        ])

    def test_without_session_logs_untitled_orca_stays_filoz(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write(self.SLICE)
        self.addCleanup(os.unlink, f.name)
        rows = load_rows(f.name)
        self.assertEqual({r[4] for r in rows}, {Cls.FILOZ})


if __name__ == "__main__":
    unittest.main()
