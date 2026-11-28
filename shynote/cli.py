import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
import sys

from .model import ShyNoteError
from .notebook import open_notebook
from .progress import transfer_progress
from .working_copy import WorkingCopy


def _transfer_output(result, *, bulk, verbose, show_diff):
    """Summarize bulk success while retaining previews and actionable results."""
    if not bulk:
        return result
    items = result["results"]
    output = {key: value for key, value in result.items() if key != "results"}
    output.update(processed=len(items))
    output.update(Counter(item["status"] for item in items))
    details = []
    for item in items:
        status = item["status"]
        if verbose or status in {"error", "conflict", "local_changes", "remote_changes", "skipped_missing"}:
            details.append(item)
        elif (result["dry_run"] and status.startswith("would_")) or (show_diff and item.get("diff")):
            details.append({key: item[key] for key in ("file", "status", "diff") if key in item})
    if details or verbose:
        output["results"] = details
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="shynote")
    parser.add_argument("--repo", help="Repository directory (default: discover from current directory)")
    commands = parser.add_subparsers(dest="command", required=True)
    from .initialize import add_arguments, initialize
    add_arguments(commands.add_parser("init", help="Configure a notebook, prompting for missing settings in a terminal"))
    commands.add_parser("info", help="Inspect configuration and capabilities without network access")
    commands.add_parser("list", help="List active note titles and saved relative paths")
    note_help = "Note ID, or a note path relative to the notes directory"
    read = commands.add_parser("read", help="Read one note as JSON, or only its Markdown body with --body")
    read.add_argument("note", metavar="NOTE", help=note_help)
    read.add_argument("--body", action="store_true", help="Print only the Markdown body, without JSON")
    diff = commands.add_parser("diff", help="Show unified diffs from remote notes to local files")
    diff.add_argument("files", nargs="+", type=Path, metavar="FILE", help="File paths relative to the configured notes directory")
    for name in ("push", "pull"):
        scope = "local Markdown and tracked files" if name == "push" else "locally tracked files"
        transfer = commands.add_parser(name, help=f"{name.capitalize()} selected files or all {scope}")
        transfer.add_argument("files", nargs="*", type=Path, metavar="FILE", help="File paths relative to the configured notes directory")
        transfer.add_argument("--all", action="store_true", dest="all_files", help=f"Select all {scope} under the notes directory")
        transfer.add_argument("--dry-run", action="store_true", help="Preview changed paths without writes; add --diff for contents")
        transfer.add_argument("--diff", action="store_true", dest="show_diff", help="Include unified diffs in JSON output")
        transfer.add_argument("--verbose", action="store_true", help="Include every per-file result instead of only bulk counts and actionable details")
        progress = transfer.add_mutually_exclusive_group()
        progress.add_argument("--progress", dest="progress", action="store_true", default=None,
                              help="Show a progress bar on stderr (default: only in a terminal)")
        progress.add_argument("--no-progress", dest="progress", action="store_false",
                              help="Disable the progress bar; errors and retry notices remain visible")
        if name == "push":
            transfer.add_argument("--title", help="Title for a new note (default: file stem)")
            transfer.add_argument("--unconditional", action="store_true",
                                  help="Accepted for compatibility; no longer required by any backend")
        else:
            transfer.add_argument("--id", dest="note_id", help="Remote note ID; omit FILE to restore its saved relative path")
            transfer.add_argument("--mirror", action="store_true", help="Rebuild notes and tracking from upstream; overwrites edits and removes local-only files")
    archive = commands.add_parser("archive")
    archive.add_argument("note", metavar="NOTE", help=note_help)
    guard = archive.add_mutually_exclusive_group(required=True)
    guard.add_argument("--revision")
    guard.add_argument("--unconditional", action="store_true")
    for name, target in (("search-title", "titles"), ("search-content", "content")):
        search = commands.add_parser(name, help=f"Search note {target} if supported by the backend")
        search.add_argument("query")
    args = parser.parse_args(argv)
    if args.command in {"push", "pull"}:
        mirror = getattr(args, "mirror", False)
        if mirror and (args.files or args.all_files or args.note_id):
            parser.error("--mirror cannot be combined with FILE, --all, or --id.")
        restore_path = args.command == "pull" and args.note_id and not args.files and not args.all_files
        if bool(args.files) == args.all_files and not restore_path and not mirror:
            parser.error("Choose FILE arguments, --all, pull --id NOTE_ID, or pull --mirror.")
        if (args.all_files or len(args.files) > 1) and (
                getattr(args, "title", None) is not None or getattr(args, "note_id", None) is not None):
            parser.error("--title and --id apply to a single file only.")
    try:
        if args.command == "init":
            print(json.dumps(initialize(args), ensure_ascii=False))
            return 0
        notebook = open_notebook(args.repo or ".")
        store = notebook.store
        if args.command == "info":
            result = {"notebook": notebook.config.notebook, "backend": notebook.config.backend,
                      "root": str(notebook.config.root), "notes_dir": notebook.config.notes_dir,
                      "capabilities": asdict(store.capabilities)}
        elif args.command == "list":
            result = [asdict(note) for note in store.list_notes()]
        elif args.command == "read":
            note = store.read(WorkingCopy(notebook).resolve(args.note))
            if args.body:
                sys.stdout.write(note.body)
                return 0
            result = asdict(note)
        elif args.command == "diff":
            sys.stdout.write(WorkingCopy(notebook).diff(args.files))
            return 0
        elif args.command == "archive":
            # Unsupported backends fail before path resolution, without provider calls.
            note_id = WorkingCopy(notebook).resolve(args.note) if store.capabilities.archive else args.note
            store.archive(note_id, revision=args.revision, unconditional=args.unconditional)
            result = {"id": note_id, "operation": args.command, "ok": True}
        elif args.command in {"push", "pull"}:
            mirror = getattr(args, "mirror", False)
            description = "Fetching" if mirror else "Pushing" if args.command == "push" else "Pulling"
            if args.dry_run:
                description = "Previewing " + ("mirror" if mirror else args.command)
            with transfer_progress(description, args.progress) as progress:
                result = WorkingCopy(notebook).transfer(
                    args.command, args.files, all_files=args.all_files, dry_run=args.dry_run,
                    show_diff=args.show_diff, title=getattr(args, "title", None),
                    note_id=getattr(args, "note_id", None), unconditional=getattr(args, "unconditional", False),
                    mirror=mirror, progress=progress)
        elif args.command == "search-title":
            result = [asdict(note) for note in notebook.search_title(args.query)]
        else:
            result = [asdict(note) for note in notebook.search_content(args.query)]
        failed = False
        if args.command in {"push", "pull"}:
            failed = any(item["status"] in {"error", "conflict"} for item in result["results"])
            result = _transfer_output(
                result, bulk=args.all_files or getattr(args, "mirror", False) or len(args.files) > 1,
                verbose=args.verbose, show_diff=args.show_diff)
        print(json.dumps(result, ensure_ascii=False))
        return 1 if failed else 0
    except (ShyNoteError, OSError, UnicodeError) as exc:
        print(f"shynote: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("shynote: cancelled.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
