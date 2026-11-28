"""Commands accept a note path relative to notes_dir wherever they accept an ID."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shynote.cli import main
from shynote.notebook import open_notebook
from shynote.working_copy import WorkingCopy
from tests.fakes import FakeNotion, FakeS3

FIXTURES = Path(__file__).parent / "fixtures"


class NoteReferenceTests(unittest.TestCase):
    @contextmanager
    def checkout(self, backend):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".shynote").write_bytes((FIXTURES / f"{backend}-repo" / ".shynote").read_bytes())
            notebook = open_notebook(root, s3_client=FakeS3(), notion_transport=FakeNotion())
            yield root, notebook

    def cli(self, notebook, *args, expected=0):
        with patch("shynote.cli.open_notebook", return_value=notebook):
            with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
                self.assertEqual(main(list(args)), expected, err.getvalue())
        return out.getvalue(), err.getvalue()

    def json(self, notebook, *args, expected=0):
        return json.loads(self.cli(notebook, *args, expected=expected)[0])

    def test_read_accepts_tracked_and_remote_paths(self):
        for backend in ("s3", "notion"):
            with self.subTest(backend=backend), self.checkout(backend) as (root, notebook):
                (root / "tracked.md").write_text("tracked body\n")
                tracked_id = self.json(notebook, "push", "tracked.md")["results"][0]["id"]
                remote = notebook.store.create("Remote", "remote body\n", path="dir/remote.md")
                by_id = self.json(notebook, "read", tracked_id)
                self.assertEqual(self.json(notebook, "read", "tracked.md"), by_id)
                self.assertEqual(self.json(notebook, "read", "./tracked.md"), by_id)
                self.assertEqual(self.json(notebook, "read", "dir/remote.md")["id"], remote.id)
                self.assertEqual(self.cli(notebook, "read", "tracked.md", "--body")[0], "tracked body\n")
                self.assertEqual(self.cli(notebook, "read", remote.id, "--body")[0], "remote body\n")
                self.assertIn("no tracked or active remote note has that path",
                              self.cli(notebook, "read", "missing.md", expected=1)[1])
                self.assertIn("Invalid note path", self.cli(notebook, "read", "../escape.md", expected=1)[1])
                self.assertIn("is not a note ID", self.cli(notebook, "read", "00000000-0000-4000-8000-00000000000Z", expected=1)[1])

    def test_ambiguous_remote_path_is_an_error(self):
        with self.checkout("s3") as (root, notebook):
            for title in ("One", "Two"):
                notebook.store.create(title, "body\n", path="same.md")
            self.assertIn("Several remote notes", self.cli(notebook, "read", "same.md", expected=1)[1])
            result = self.json(notebook, "pull", "same.md", expected=1)["results"][0]
            self.assertEqual(result["status"], "error")
            self.assertFalse((root / "same.md").exists())

    def test_pull_of_an_untracked_path_restores_the_remote_note(self):
        for backend in ("s3", "notion"):
            with self.subTest(backend=backend), self.checkout(backend) as (root, notebook):
                remote = notebook.store.create("Remote", "remote body\n", path="dir/remote.md")
                preview = self.json(notebook, "pull", "dir/remote.md", "--dry-run")["results"][0]
                self.assertEqual((preview["status"], preview["id"]), ("would_pull", remote.id))
                self.assertFalse((root / "dir/remote.md").exists())
                pulled = self.json(notebook, "pull", "dir/remote.md")["results"][0]
                self.assertEqual((pulled["status"], pulled["id"]), ("pulled", remote.id))
                self.assertEqual((root / "dir/remote.md").read_text(), "remote body\n")
                state = json.loads(WorkingCopy(notebook).state_path.read_text())
                self.assertEqual(state["files"]["dir/remote.md"]["id"], remote.id)
                missing = self.json(notebook, "pull", "absent.md", expected=1)["results"][0]
                self.assertEqual(missing["status"], "error")
                self.assertIn("no active remote note", missing["error"])
                # --all still refreshes tracked files only.
                notebook.store.create("Other", "other\n", path="other.md")
                self.assertEqual(self.json(notebook, "pull", "--all")["processed"], 1)
                self.assertFalse((root / "other.md").exists())

    def test_pull_of_an_untracked_path_preserves_a_different_local_draft(self):
        with self.checkout("notion") as (root, notebook):
            notebook.store.create("Remote", "remote body\n", path="note.md")
            (root / "note.md").write_text("local draft\n")
            result = self.json(notebook, "pull", "note.md", expected=1)["results"][0]
            self.assertEqual(result["status"], "conflict")
            self.assertEqual((root / "note.md").read_text(), "local draft\n")

    def test_diff_shows_remote_to_local_changes(self):
        for backend in ("s3", "notion"):
            with self.subTest(backend=backend), self.checkout(backend) as (root, notebook):
                (root / "a.md").write_text("one\ntwo\n")
                (root / "b.md").write_text("same\n")
                self.json(notebook, "push", "a.md", "b.md")
                self.assertEqual(self.cli(notebook, "diff", "a.md", "b.md")[0], "")
                (root / "a.md").write_text("one\nthree\n")
                output = self.cli(notebook, "diff", "a.md", "b.md")[0]
                self.assertEqual(output, "--- remote/a.md\n+++ a.md\n@@ -1,2 +1,2 @@\n one\n-two\n+three\n")
                (root / "a.md").unlink()
                self.assertIn("+++ /dev/null\n", self.cli(notebook, "diff", "a.md")[0])
                notebook.store.create("Remote", "remote only\n", path="remote.md")
                self.assertIn("-remote only\n", self.cli(notebook, "diff", "remote.md")[0])
                self.assertIn("no active remote note", self.cli(notebook, "diff", "absent.md", expected=1)[1])

    def test_archive_accepts_paths_where_supported(self):
        with self.checkout("s3") as (root, notebook):
            (root / "note.md").write_text("body\n")
            note_id = self.json(notebook, "push", "note.md")["results"][0]["id"]
            result = self.json(notebook, "archive", "note.md", "--unconditional")
            self.assertEqual(result, {"id": note_id, "operation": "archive", "ok": True})
            self.assertTrue(notebook.store.read(note_id).archived)
        with self.checkout("notion") as (root, notebook):
            self.assertIn("not supported", self.cli(notebook, "archive", "note.md", "--unconditional", expected=1)[1])
            self.assertEqual(notebook.store.transport.calls, [])

    def test_only_notion_tracking_records_a_body_format(self):
        for backend, expected in (("s3", None), ("notion", "notion-v2")):
            with self.subTest(backend=backend), self.checkout(backend) as (root, notebook):
                (root / "note.md").write_text("body\n")
                self.json(notebook, "push", "note.md")
                entry = json.loads(WorkingCopy(notebook).state_path.read_text())["files"]["note.md"]
                self.assertEqual(entry.get("format"), expected)


if __name__ == "__main__":
    unittest.main()
