# toposoid-mcp-web

An MCP (Model Context Protocol) server that lets AI assistants search and reason over a [Toposoid](https://github.com/toposoid/toposoid) knowledge base.

[![Test And Build](https://github.com/toposoid/toposoid-mcp-web/actions/workflows/action-main.yml/badge.svg)](https://github.com/toposoid/toposoid-mcp-web/actions/workflows/action-main.yml)

## Overview

Toposoid is an open-source knowledge base construction platform. It treats every piece of knowledge as a **proposition**: sentences (Japanese and English) are split by predicate-argument structure analysis into *knowledge nodes*, and their relationships are stored as a knowledge graph. Images and tabular data can be linked to whole sentences or to individual knowledge nodes.

This server exposes two of Toposoid's capabilities to AI assistants:

| Capability | What the AI can do |
|---|---|
| **Search** | Find registered knowledge similar to a sentence, an image, or a table (CSV / TSV / XLSX / XLS). Results include linked sentences, images, and tables. |
| **Deduction** | Check propositions against the knowledge base and solve logical problems with a SAT / Max-SAT solver. |

Knowledge **registration** is not part of this server. Register documents (PDF) and manual knowledge through the Toposoid UI (`http://localhost:4444`).

### How deduction works

Deduction takes two inputs:

- **regulation** — propositions that must hold (rules, facts, constraints, goals). Treated as hard constraints.
- **hypothesis** — propositions whose truth is unknown (hypotheses, wishes, uncertain plans). Satisfied as much as possible.

Toposoid treats propositions that match registered knowledge as true, keeps every regulation true, and finds the assignment that makes as many hypotheses true as possible. Each sentence in the result gets one of the following values:

| Value | Name | Meaning |
|---|---|---|
| 0 | `INSUFFICIENT` | Not enough information to decide. |
| 1 | `SUPPORTED` | Supported by registered knowledge. Evidence is returned. |
| 2 | `REFUTED` | Refuted by registered knowledge. Evidence is returned. |
| 3 | `CONFLICTING` | Matching knowledge exists, but it contains both affirmations and negations (the knowledge base contradicts itself). |
| 4 | `NO_EFFECT` | True or false, it does not affect the overall result. |
| 5 | `OPTIMUM_TRUE` | True in the optimal assignment found by the solver. |
| 6 | `OPTIMUM_FALSE` | False in the optimal assignment found by the solver. |

> **Note:** `OPTIMUM_TRUE` / `OPTIMUM_FALSE` describe the most consistent combination, not real-world truth. Values 1–3 are backed by knowledge and come with evidence.

Deduction also works with an **empty knowledge base**. In that case it acts as a logic solver, which is useful for finding conflicting requirements, inconsistent reports, or the assumptions that break a plan.

## Requirements
- Docker version 29.4.x, or later
- docker-compose version 5.1.x
- Toposoid Community Edition running with Docker Compose (see the [Toposoid README](https://github.com/toposoid/toposoid) for hardware requirements)
- An MCP client that supports HTTP transport, or Node.js (for the `mcp-remote` bridge)

## Setup

### 1. Start Toposoid
Please obtain the `docker-compose.yml` file from the location below. The parent folder where this file is placed will serve as your workspace; therefore, please set this parent folder as the working directory for the AI ​​tool you are using.

```bash
docker compose up
```

This starts every service, including this MCP server. By default the MCP server listens on port **9025**:

```
http://localhost:9025/mcp
```

### 2. Share the inbox folders (for image and table search)

Image and table search read files from inbox folders that are shared with the MCP server container. Make sure `docker-compose.yml` mounts them:

```yaml
toposoid-mcp-web:
  image: toposoid/toposoid-mcp-web:0.7-SNAPSHOT
  ports:
    - 9025:9025
  volumes:
    - type: bind
      source: ./inbox_images
      target: /tmp/inbox/images
    - type: bind
      source: ./inbox_tables
      target: /tmp/inbox/tables
```

To search with an image or a table, put a **copy** of the file in `inbox_images` or `inbox_tables`, then pass only the **file name** to the tool. Files are deleted from the inbox after a successful search.

## Usage

In the examples below the server is registered as `toposoid`. Any name works.

### Claude

#### Claude Desktop

Claude Desktop starts local MCP servers as commands, so connect through the [`mcp-remote`](https://www.npmjs.com/package/mcp-remote) bridge. Edit `claude_desktop_config.json`:

- macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
- Windows: `%APPDATA%\Claude\claude_desktop_config.json`

```json
{
  "mcpServers": {
    "toposoid": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://localhost:9025/mcp"]
    }
  }
}
```

Restart Claude Desktop. The Toposoid tools appear in the tools menu.

To use image and table search, add the Toposoid home directory as a working folder so Claude can place files in the inbox folders.

#### Claude Code

```bash
claude mcp add --transport http toposoid http://localhost:9025/mcp
```

Check the connection with `claude mcp list`, or run `/mcp` inside a session.

#### Agent Skill (recommended)

A ready-made skill (`SKILL.md`) teaches Claude when to use Toposoid, how to build regulation and hypothesis from a conversation, and how to explain results. Install it as a Claude skill, or place it in `~/.claude/skills/toposoid/SKILL.md` for Claude Code.

### Codex

Add the server to `~/.codex/config.toml`:

```toml
[mcp_servers.toposoid]
url = "http://localhost:9025/mcp"
```

If your Codex version does not support HTTP servers, use the `mcp-remote` bridge instead:

```toml
[mcp_servers.toposoid]
command = "npx"
args = ["-y", "mcp-remote", "http://localhost:9025/mcp"]
```

Restart Codex, then run `/mcp` to confirm that the Toposoid tools are listed.

### Other MCP clients

#### Cursor

`~/.cursor/mcp.json` (global) or `.cursor/mcp.json` (project):

```json
{
  "mcpServers": {
    "toposoid": {
      "url": "http://localhost:9025/mcp"
    }
  }
}
```

#### VS Code (GitHub Copilot agent mode)

`.vscode/mcp.json`:

```json
{
  "servers": {
    "toposoid": {
      "type": "http",
      "url": "http://localhost:9025/mcp"
    }
  }
}
```

#### Gemini CLI

`~/.gemini/settings.json`:

```json
{
  "mcpServers": {
    "toposoid": {
      "httpUrl": "http://localhost:9025/mcp"
    }
  }
}
```

#### Any other client

Use the HTTP endpoint `http://localhost:9025/mcp` directly. If the client only supports stdio servers, run it through `npx -y mcp-remote http://localhost:9025/mcp`.

> Configuration formats change between client versions. If a setting does not work, check the client's own MCP documentation.

## Tools

### Search

| Tool | Input | Description |
|---|---|---|
| `search_sentence` | `sentence`, `similarity_threshold` | Searches for sentences similar to the given sentence. A threshold of about `0.8` is a good start. |
| `search_image` | `file_path`, `similarity_threshold` | Searches for similar images. Pass the file name of an image in `inbox_images`. |
| `search_table` | `file_path`, `sheetname`, `similarity_threshold` | Searches for similar tables. Pass the file name of a table in `inbox_tables`. Use an empty `sheetname` for CSV / TSV. |

### Deduction

| Tool | Description |
|---|---|
| `prepare_proposition_for_deduction` | Converts sentences into a proposition (premises and claims). Use `deductionType: 1` for regulation and `2` for hypothesis. Negation is expressed with an affirmative sentence and `isNegativeSentence: true`. |
| `add_feature_for_deduction` | Links an image or a table to a sentence in a prepared proposition. |
| `create_knowledge_leaf` | Wraps a prepared proposition as a leaf of a logic tree. |
| `combine_knowledge_trees` | Combines two trees with `AND` or `OR`. |
| `exec_deduction` | Runs deduction with a regulation tree and a hypothesis tree. |
| `get_evidence_sentences_and_neighborhood` | Returns the evidence sentences (and their neighbors) behind a deduction result. |

#### Writing logic

| To express | Use |
|---|---|
| A | Claim "A" |
| not A | Claim "A" with `isNegativeSentence: true` |
| A → B | Premise "A", claim "B" in one proposition |
| (A and B) → C | Premises "A" and "B" joined by `premiseRelations` `AND`, claim "C" |
| A and B / A or B | `claimRelations` within one proposition, or `AND` / `OR` nodes between propositions |

Use **exactly the same sentence** for the same idea. Sentences with identical text are treated as the same variable, even across propositions.

Trees can also be written directly:

```json
{"type": "leaf", "leaf": { ...output of prepare_proposition_for_deduction... }}
{"type": "node", "operator": "AND", "knowledgeLeft": { ... }, "knowledgeRight": { ... }}
```

If there is no regulation, pass a leaf with an empty proposition:

```json
{"type": "leaf", "leaf": {"deductionType": 1, "premiseSentences": [], "premiseRelations": [],
  "claimSentences": [], "claimRelations": [], "deductionStatus": {"status": "", "message": ""}}}
```

## Example: the liar game

A, B, and C: two are honest and one is a liar. A says "C is a liar." B says "A is honest." C says "B is a liar."

- **regulation**: (A ∧ B ∧ ¬C) ∨ (A ∧ ¬B ∧ C) ∨ (¬A ∧ B ∧ C), where each variable is the sentence "X is honest."
- **hypothesis**: (A → ¬C) ∧ (B → A) ∧ (C → ¬B)

Result: A and B are `OPTIMUM_TRUE`, C is `OPTIMUM_FALSE`, so C is the liar.

With an AI assistant you can simply ask:

> Use Toposoid to solve this: A, B, and C … Who is the liar?

The assistant builds the propositions, runs the deduction, and explains the result.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Toposoid tools do not appear | Toposoid is running (`docker compose ps`), port 9025 is reachable, and the client was restarted after configuration. |
| Image or table search fails | The file is in `inbox_images` / `inbox_tables`, and you passed the file name, not a full path. |
| Search returns nothing for registered content | Document registration may still be in progress, or the knowledge base was reset. Check in the Toposoid UI. |
| Image / table URLs in results cannot be opened | They use Docker-internal host names. View the content in the Toposoid UI. |

## License

This program is offered under a commercial and under the AGPL license. For commercial licensing, contact us at https://toposoid.com/contact. For AGPL licensing, see below.

AGPL licensing: This program is free software: you can redistribute it and/or modify it under the terms of the GNU Affero General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License along with this program. If not, see https://www.gnu.org/licenses/.

## Author

Makoto Kubodera ([Linked Ideal LLC.](https://linked-ideal.com/))
