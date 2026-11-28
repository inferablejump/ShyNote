"""Notion Markdown fidelity, checked against responses recorded from the Notion API.

The fixtures were recorded by pushing roundtrip.md to a scratch Notion page and
reading it back with markdown_version=v1 (the previous default) and v2.
"""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import replace
import hashlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shynote.cli import main
from shynote.notebook import notebook_from_config, open_notebook
from shynote.stores.notion_markdown import from_notion, to_notion
from shynote.working_copy import WorkingCopy
from tests.fakes import FakeNotion

FIXTURES = Path(__file__).parent / "fixtures"
MARKDOWN = FIXTURES / "markdown"
SOURCE = (MARKDOWN / "roundtrip.md").read_text()
NOTION_V1 = (MARKDOWN / "roundtrip.notion-v1.md").read_text()
NOTION_V2 = (MARKDOWN / "roundtrip.notion-v2.md").read_text()


def recorded_notion():
    """A fake whose storage renders the fixture the way Notion did."""
    fake = FakeNotion()
    fake.normalize_markdown = lambda sent: sent.replace(to_notion(SOURCE), NOTION_V2).rstrip("\n")
    fake.render_v1 = lambda stored: stored.replace(NOTION_V2, NOTION_V1)
    return fake


class ConverterTests(unittest.TestCase):
    def test_recorded_notion_v2_output_converts_back_to_the_pushed_file(self):
        self.assertEqual(from_notion(NOTION_V2), SOURCE)

    def test_recorded_v1_output_has_the_reported_defects_and_v2_does_not(self):
        for defect in ('<table header-row="true">', "\\>=", "\n\t- Nested item", "**Reg ****`mstatus`**** details:**"):
            with self.subTest(defect=defect):
                self.assertIn(defect, NOTION_V1)
                self.assertNotIn(defect, NOTION_V2)
        self.assertNotIn("\n\n", NOTION_V1)

    def test_push_labels_only_unlabeled_fences(self):
        self.assertEqual(to_notion("```\nx\n```\n\n```python\ny\n```\n"), "```text\nx\n```\n\n```python\ny\n```\n")
        self.assertEqual(to_notion("````\n```\n````\n"), "````text\n```\n````\n")
        self.assertEqual(to_notion("Text only.\n"), "Text only.\n")

    def test_inline_formatting_and_escapes(self):
        cases = [
            ("<b>Reg </b><b><code>x</code></b><b> details:</b> tail", "**Reg `x` details:** tail"),
            ("<b>Reg </b>details", "**Reg** details"),
            ("<i><b>both</b></i> and <s>gone</s>", "***both*** and ~~gone~~"),
            ("[a ](https://e.com/x)[<b>b</b>](https://e.com/x)[ c](https://e.com/x)", "[a **b** c](https://e.com/x)"),
            ("[one](https://e.com/1)[two](https://e.com/2)", "[one](https://e.com/1)[two](https://e.com/2)"),
            ("2 \\< 3 and x\\<y", "2 < 3 and x<y"),
            ("\\<div> stays escaped", "\\<div> stays escaped"),
            ("snake\\_case and \\_lead", "snake_case and \\_lead"),
            ("\\*stars\\* and \\`tick\\`", "\\*stars\\* and \\`tick\\`"),
            ("a \\| b", "a | b"),
            ("\\$5 only", "$5 only"),
            ("\\$5 and \\$6", "\\$5 and \\$6"),
            ("\\~approx", "~approx"),
            ("\\[WIP\\] and \\[x\\](y)", "[WIP] and \\[x](y)"),
            ("<code>a`b</code> and <code>x < y</code>", "``a`b`` and `x < y`"),
            ('<span color="red">kept <b>bold</b></span>', '<span color="red">kept **bold**</span>'),
            ("\\# not a heading", "\\# not a heading"),
            ("\\- not a list", "\\- not a list"),
            ("1\\. not a list", "1\\. not a list"),
            ("back\\\\slash and \\\\\\*", "back\\slash and \\\\\\*"),
            ("\\&amp; and a & b", "\\&amp; and a & b"),
        ]
        for notion, expected in cases:
            with self.subTest(notion=notion):
                self.assertEqual(from_notion(notion), expected + "\n")

    def test_blocks(self):
        cases = [
            ("- item<br />continued\n  - child<br />more", "- item\n  continued\n  - child\n    more"),
            ("10. item<br />continued", "10. item\n    continued"),
            ("Soft<br />break", "Soft\nbreak"),
            ("- item\n  <p>\n  Child.\n  </p>\n- next", "- item\n\n  Child.\n\n- next"),
            ("> <b>quoted</b>", "> **quoted**"),
            ("## <i>Heading</i>", "## *Heading*"),
            ("| <code>a \\| b</code> | x \\| y |", "| `a \\| b` | x \\| y |"),
            ("```py\nx\n```\n\n```txt\ny\n```\n\n```rs\nz\n```", "```python\nx\n```\n\n```\ny\n```\n\n```rust\nz\n```"),
            ("```bash\n<b>\\_kept\\_</b>\n```", "```bash\n<b>\\_kept\\_</b>\n```"),
            ("\n\nA\n\n\n\nB", "A\n\nB"),
            ("---", "---"),
        ]
        for notion, expected in cases:
            with self.subTest(notion=notion):
                self.assertEqual(from_notion(notion), expected + "\n")
        self.assertEqual(from_notion(""), "")


class RoundTripTests(unittest.TestCase):
    @contextmanager
    def checkouts(self, count=2):
        with TemporaryDirectory() as directory:
            fake = recorded_notion()
            config = open_notebook(FIXTURES / "notion-repo").config
            notebooks = []
            for index in range(count):
                root = Path(directory) / f"checkout-{index}"
                root.mkdir()
                notebooks.append(notebook_from_config(replace(config, root=root, notes_dir="notes"),
                                                      notion_transport=fake))
            yield fake, notebooks

    def cli(self, notebook, *args, expected=0):
        with patch("shynote.cli.open_notebook", return_value=notebook):
            with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
                self.assertEqual(main(list(args)), expected, err.getvalue())
        return out.getvalue()

    def test_push_then_pull_in_a_fresh_checkout_round_trips_the_fixture(self):
        with self.checkouts() as (fake, (first, second)):
            local = WorkingCopy(first).root / "design/roundtrip.md"
            local.parent.mkdir(parents=True)
            local.write_text(SOURCE)
            pushed = json.loads(self.cli(first, "push", "design/roundtrip.md"))["results"][0]
            self.assertEqual(pushed["status"], "created")
            self.assertEqual(self.cli(first, "read", "design/roundtrip.md", "--body"), SOURCE)
            self.assertEqual(self.cli(first, "diff", "design/roundtrip.md"), "")
            pulled = json.loads(self.cli(second, "pull", "design/roundtrip.md"))["results"][0]
            self.assertEqual((pulled["status"], pulled["id"]), ("pulled", pushed["id"]))
            self.assertEqual((WorkingCopy(second).root / "design/roundtrip.md").read_text(), SOURCE)
            self.assertEqual(json.loads(self.cli(second, "push", "design/roundtrip.md"))["results"][0]["status"], "unchanged")
            self.assertEqual(json.loads(self.cli(first, "pull", "design/roundtrip.md"))["results"][0]["status"], "unchanged")
            markdown_calls = [(method, route, payload) for method, route, payload in fake.calls
                              if "markdown" in route or (method == "POST" and route == "pages")]
            self.assertTrue(markdown_calls)
            for method, route, payload in markdown_calls:
                with self.subTest(method=method, route=route):
                    if method == "GET":
                        self.assertTrue(route.endswith("?markdown_version=v2"))
                    else:
                        self.assertEqual(payload["markdown_version"], "v2")


class LegacyTrackingTests(unittest.TestCase):
    """Tracking written before the v2 switch holds hashes of raw v1 bodies."""

    @contextmanager
    def legacy_checkout(self, *, local_edit=None, remote_changed=False):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / ".shynote").write_bytes((FIXTURES / "notion-repo" / ".shynote").read_bytes())
            fake = recorded_notion()
            notebook = open_notebook(root, notion_transport=fake)
            copy = WorkingCopy(notebook)
            path = copy.root / "roundtrip.md"
            path.write_text(SOURCE)
            note_id = copy.transfer("push", "roundtrip.md")["results"][0]["id"]
            legacy = notebook.store.legacy_body(note_id)
            self.assertEqual(legacy, NOTION_V1)
            tracked = legacy + ("\nAn older remote edit." if remote_changed else "")
            digest = hashlib.sha256(tracked.encode()).hexdigest()
            state = json.loads(copy.state_path.read_text())
            entry = state["files"]["roundtrip.md"]
            self.assertEqual(entry.pop("format"), "notion-v2")
            entry.update(local_hash=digest, remote_hash=digest)
            copy.state_path.write_text(json.dumps(state))
            path.write_text(tracked if local_edit is None else tracked + local_edit)
            yield copy, path, fake

    def entry(self, copy):
        return json.loads(copy.state_path.read_text())["files"]["roundtrip.md"]

    def test_unedited_file_is_unchanged_on_push_and_refreshed_by_pull(self):
        with self.legacy_checkout() as (copy, path, fake):
            self.assertEqual(copy.transfer("push", "roundtrip.md")["results"][0]["status"], "unchanged")
            self.assertEqual(path.read_text(), NOTION_V1)
            self.assertEqual(self.entry(copy)["format"], "notion-v2")
        with self.legacy_checkout() as (copy, path, fake):
            self.assertEqual(copy.transfer("pull", "roundtrip.md")["results"][0]["status"], "pulled")
            self.assertEqual(path.read_text(), SOURCE)
            self.assertEqual(copy.transfer("pull", "roundtrip.md")["results"][0]["status"], "unchanged")

    def test_local_edit_pushes_without_a_false_conflict(self):
        with self.legacy_checkout(local_edit="\nNew local line.\n") as (copy, path, fake):
            self.assertEqual(copy.transfer("pull", "roundtrip.md")["results"][0]["status"], "local_changes")
            self.assertEqual(copy.transfer("push", "roundtrip.md")["results"][0]["status"], "pushed")

    def test_remote_change_since_legacy_tracking_is_still_detected(self):
        with self.legacy_checkout(remote_changed=True, local_edit="\nLocal line.\n") as (copy, path, fake):
            self.assertEqual(copy.transfer("push", "roundtrip.md")["results"][0]["status"], "conflict")
            self.assertNotIn("format", self.entry(copy))
        with self.legacy_checkout(remote_changed=True) as (copy, path, fake):
            self.assertEqual(copy.transfer("push", "roundtrip.md")["results"][0]["status"], "remote_changes")
            self.assertEqual(copy.transfer("pull", "roundtrip.md")["results"][0]["status"], "pulled")
            self.assertEqual(path.read_text(), SOURCE)

    def test_current_tracking_does_not_read_the_legacy_format(self):
        with self.legacy_checkout() as (copy, path, fake):
            copy.transfer("push", "roundtrip.md")
            fake.calls.clear()
            path.write_text(SOURCE.replace("Final paragraph.", "Edited."))
            self.assertEqual(copy.transfer("push", "roundtrip.md")["results"][0]["status"], "pushed")
            self.assertFalse(any("markdown_version=v1" in route for _, route, _ in fake.calls))


if __name__ == "__main__":
    unittest.main()
