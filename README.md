# ShyNote

<img src="assets/ShyNoteIcon.png" width="50%">

---
This section is wrote by human and should be read by human (and agents?)

I cannot be the only person upset about the crazy number of notes the coding agents create while developing.
They can certainly be useful, but they also contain a lot of internal information, usually more than what I would comfortably share with the rest of the world.
Also, they're just not part of source code, nor are the documentations, so why are they version controlled and tracked by git?
Still, we should track them somehow. Agents might want to reference them from time to time.
Hence, I (vibe) coded this tool with Codex.

---

A persistent notebook for coding agents, scoped to a repository. Write Markdown
notes locally, push findings worth keeping, and pull them into another checkout
when needed.

Each notebook uses one backend: **S3** or **Notion**. A `.shynote` file records the
storage location and local notes directory. Commit that configuration to share
the notebook; scratch notes and local tracking are ignored by default.

## Get started

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/getting-started/installation/).
From this source checkout, install a command you can use in any repository:

```sh
uv tool install '.[s3,notion]'
# For an editable installation: uv tool install --editable '.[s3,notion]'
```

No venv activation is needed. Choose `'.[s3]'` or `'.[notion]'` for one backend.
See [installation instructions](docs/getting-started.md#install-the-cli-for-use-across-repositories)
for cloning, PATH setup, and updates.

Have an existing S3 bucket and AWS credentials, or a Notion parent page and token.
Then run this in the repository where you want notes:

```sh
shynote init
```

The wizard checks access and sets up `.agent/notes/` by default. Create a note
there and push it:

```sh
printf '# Finding\n\nA useful observation.\n' > .agent/notes/finding.md
shynote push finding.md
shynote list
```

Push and pull paths are relative to the configured notes directory. To preview
local edits, use `shynote push finding.md --dry-run`. `shynote diff finding.md`
compares the remote note with the local file, and `shynote read finding.md --body`
prints the remote Markdown. A push stops instead of overwriting a note that changed
remotely since your last push or pull.

See [Getting started](docs/getting-started.md) for credentials and noninteractive
setup, or the [documentation index](docs/README.md) for the full reference.

## Current scope

The CLI supports push, pull, diff, title search, and conflict detection. `push --all`
includes new Markdown files in the notes directory; `pull --all` refreshes locally
tracked files. Transfers stop at the first failure. S3 also supports
archiving. Content search, automatic merging, and an MCP interface are not
implemented.

## Agent skill

The [ShyNote skill](skills/shynote/SKILL.md) teaches coding agents how to find
relevant notes, publish findings, and handle transfer results. Follow the
[Codex and Claude Code installation commands](docs/agent-skill.md) to install it
for your user or a specific repository. Install the CLI separately using the
steps above.

Already keeping notes in Git? [Migrate existing notes](docs/migration.md) explains
how to publish them and stop Git tracking while retaining local copies.

## Development

```sh
uv sync --all-extras
uv run --all-extras python -m unittest discover -v
```

See [Development](docs/development.md) for test scope and optional live checks.
