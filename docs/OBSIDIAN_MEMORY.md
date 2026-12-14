# Obsidian memory

Provenant keeps a persistent memory in an Obsidian vault. The vault is a folder of plain markdown files. It works with or without the Obsidian app.

## What is set up

- App: Obsidian 1.15.1, unpacked from the official GitHub release to `D:\tools\obsidian`. The download matched GitHub's published SHA-256 digest. Drive C: is not used.
- Vault: `D:\provenant-vault` (change it with the `PROVENANT_VAULT` environment variable).
- Start the app on the vault: `D:\tools\obsidian\Open Provenant memory.cmd`. The app keeps its settings in `D:\tools\obsidian-data`.

## How memory works

| Folder | Who writes | What happens |
|---|---|---|
| `Provenant/` | Provenant | One note per decision, one note per audit day, an index and the lessons file. Wiki-links join each decision to the people and companies in its evidence, so the graph view shows how decisions connect. |
| `Memory/<name>/` | You, or an AI through the `provenant_remember` tool | Each person has one folder. Provenant reads each folder back into that person's own memory namespace. Later answers can cite the notes. |
| `Memory/` (loose notes) and `Memory/default/` | You | These notes belong to the user `default`. |
| `Inbox/` | You | Scratch space. Provenant never reads it. |

Rules that keep it safe:

- A note without `provenant_managed: true` is never overwritten.
- Only `Memory/` is read back. Decision notes do not become evidence for later answers.
- Secrets are removed from notes that an AI writes. One note holds at most 20,000 characters.
- Every write is atomic. A run that finds no change writes nothing.

## One memory for each person (no sign-in)

Each person has a user name. It has 1 to 40 characters from `a-z`, `0-9`, `_` and `-`. Provenant removes all other characters and makes the rest lower case. An empty name becomes `default`.

| Where | How you set the name |
|---|---|
| MCP over stdio | Set `PROVENANT_USER` in the `env` of the MCP server (see `skill/provenant/configs/*.json`). |
| MCP over HTTP and the API | Send the header `X-Provenant-User: <name>`. |
| No name | The user is `default`. |

What the name changes:

- `provenant_remember` writes to `Memory/<name>/`.
- The vault sync reads `Memory/<name>/` into the graph namespace `<namespace>-memory-<name>`. The user `default` keeps `<namespace>-memory`.
- A new ticket, a usage row and an audit record of a non-default user carry `tenant`. A preference pair carries `tenant_id`.
- Each decision note in `Provenant/Decisions/` has a `tenant:` line.
- `GET /api/tenants` lists every user with the number of notes and waiting tickets. `GET /api/decisions` and `GET /api/memory` accept `?tenant=`. Without it, they show everyone.
- `GET /api/memory/unified` lists the vault notes and the graph notes in one list.

The name separates data. It does not protect it. Anyone who can reach the server can send any name. Use a network rule or a proxy to restrict access.

A folder in `Memory/` is a user when its name is already a valid user name (for example `alice`). Do not use such a folder name for something else.

## Approve in the chat

An MCP host that supports forms (elicitation) can show the form to the person. Call `provenant_review_queue` to list the oldest waiting tickets. Call `provenant_review_next` to review the oldest ticket. The host asks the person for a decision, their name and a reason. Only the answer of the person is recorded. The AI never supplies the decision. If the host cannot show forms, the tool returns the dashboard link and records nothing.

## It runs by itself

The scheduler job "Save notes to your vault" runs `scripts/vault_sync.py --once` every 5 minutes. Start the scheduler with `python -m provenant.scheduler --loop`. The dashboard Activity tab shows the job, its last result and a Run now button.

## Known limit (14 Dec 2026)

The decision and audit notes always export. Reading `Memory/` notes back into the graph needs a HydraDB write. On the main node, writes fail with "internal query execution error". A fresh node with default settings writes without error, and the three tuning settings were each cleared as the cause. The job shows "needs attention" and retries every 30 minutes. A restart of the node after the benchmark is the first fix to try.

## Known limit: memory import into the graph (14 Dec 2026)

Reading `Memory/` notes back into the graph needs a HydraDB write. On our node, every write fails. The node log says `put_opts with mode PutMode::Update not yet implemented by LocalFileSystem`.

- This is a known HydraDB 0.5.0 bug: [hydra-db/hydradb#318](https://github.com/hydra-db/hydradb/issues/318), "after a restart with existing data, every write fails". The issue says only a new, empty store directory is writable.
- Reads are not affected. The benchmark, the sanctions screen and all answers only read.
- Decision and audit notes still export to the vault. The vault, the `provenant_remember` tool and the scheduler job all work.
- Fix: use a HydraDB build that includes the fix, or put the memory namespace on a new store directory. We did not copy data during the benchmark, to keep the graph safe.
