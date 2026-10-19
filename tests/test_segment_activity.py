"""Tests for segment_activity classification and merging (stdlib unittest)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from filoz_time_tracking import segment_activity
from filoz_time_tracking.segment_activity import Cls, classify, load_rows, merge, to_blocks

SAMPLE = Path(__file__).resolve().parent.parent / "docs" / "samples" / "activity-slice-sample.txt"
MADISON = "Volunteering ▸ Madison Ultimate"


class ClassifyTest(unittest.TestCase):
    def test_brave_is_filoz(self):
        self.assertEqual(classify("Brave Browser", "github.com", "FilOz ▸ Filecoin Onchain Cloud"), "F")

    def test_brave_localhost_filed_under_madison_is_madison(self):
        self.assertEqual(classify("Brave Browser", "localhost", MADISON), "M")

    def test_brave_localhost_without_madison_project_stays_filoz(self):
        self.assertEqual(classify("Brave Browser", "localhost", "(Unassigned)"), "F")

    def test_brave_github_filed_under_madison_is_madison(self):
        self.assertEqual(classify("Brave Browser", "github.com", MADISON + " ▸ Coaching"), "M")

    def test_brave_filed_under_life_admin_is_personal(self):
        self.assertEqual(classify("Brave Browser", "docs.google.com", "Life Admin"), "P")

    def test_trello_filed_under_life_admin_is_personal(self):
        self.assertEqual(classify("Trello", "Personal Todo", "Life Admin"), "P")

    def test_trello_filed_under_filoz_is_filoz(self):
        self.assertEqual(classify("Trello", "FilOz Board", "FilOz ▸ Admin"), "F")

    def test_unassigned_orca_is_filoz(self):
        self.assertEqual(classify("Orca", "(no title)", "(Unassigned)"), "F")
        self.assertEqual(classify("Orca", "(no title)", ""), "F")

    def test_filoz_project_never_moves_a_row_into_filoz(self):
        self.assertEqual(classify("Safari", "example.com", "FilOz ▸ 1 on 1"), "P")

    def test_neutral_app_stays_neutral_under_personal_project(self):
        self.assertEqual(classify("Obsidian", "Journal.md", "Self Care ▸ Journaling"), "N")

    def test_whatsapp_defaults_to_madison(self):
        self.assertEqual(classify("WhatsApp", "(no title)"), "M")
        self.assertEqual(classify("WhatsApp", "(no title)", "Life Admin ▸ Communicating"), "M")

    def test_orca_classified_by_repo_location(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = []
            for name, cls, repo in (("filoz", Cls.FILOZ, "lotus"), ("madison", Cls.MADISON, "PracticePlanner"), ("personal", Cls.PERSONAL, "MacAndDeviceTroubleshooting")):
                os.makedirs(os.path.join(tmp, name, repo))
                roots.append((os.path.join(tmp, name), cls))
            with mock.patch.object(segment_activity, "ORCA_REPO_ROOTS", roots):
                self.assertEqual(classify("Orca", "lotus ▸ release-pr/v1.38.0", "(Unassigned)"), "F")
                self.assertEqual(classify("Orca", "PracticePlanner ▸ main", "(Unassigned)"), "M")
                self.assertEqual(classify("Orca", "MacAndDeviceTroubleshooting", "(Unassigned)"), "P")
                self.assertEqual(classify("Orca", "unknown-repo ▸ main", "(Unassigned)"), "F")

    def test_orca_overrides_beat_location(self):
        self.assertEqual(classify("Orca", "FilOzTimeTrackingUtils ▸ main", "(Unassigned)"), "F")
        self.assertEqual(classify("Orca", "MadisonUltimate", "(Unassigned)"), "M")

    def test_onepassword_filoz_vault_is_filoz(self):
        self.assertEqual(classify("1Password", "FilOz Inc — Employee", "FilOz ▸ Admin"), "F")
        self.assertEqual(classify("1Password", "Personal — All Items", "(Unassigned)"), "N")

    def test_whatsapp_personal_override(self):
        self.assertEqual(classify("WhatsApp", "(no title)", whatsapp_personal=True), "P")
        self.assertEqual(classify("WhatsApp", "(no title)", "Life Admin ▸ Communicating", whatsapp_personal=True), "P")


class SampleTest(unittest.TestCase):
    def candidates(self, **kwargs):
        rows = load_rows(str(SAMPLE), **kwargs)
        return [(e.cls, f"{e.start:%H:%M:%S}", f"{e.end:%H:%M:%S}") for e in merge(to_blocks(rows, 300), 120, 300)]

    def test_sample_segments(self):
        self.assertEqual(self.candidates(), [
            ("M", "08:50:00", "08:56:00"),
            ("F", "08:56:10", "09:36:25"),  # meeting; 1.2m of Messages absorbed
            ("P", "09:36:25", "09:42:30"),  # 6m detour ends the FilOz candidate
            ("F", "09:49:00", "09:51:06"),
            ("M", "09:51:06", "10:05:00"),  # Plannotator on localhost is Madison, not FilOz
        ])


if __name__ == "__main__":
    unittest.main()
