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

Please obtain the `docker-compose.yml` file from the following location:
https://github.com/toposoid/toposoid
The `ai_workspace` folder, located in the same directory as this file, serves as the workspace. Therefore, please configure this `ai_workspace` folder as the working directory for the AI ​​tools you intend to use.

> [!WARNING]
> **For security reasons, do not set any folder located above `ai_workspace` (i.e., any parent directory) as the AI ​​working directory.**

```bash
docker compose up -d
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

To search with an image or a table, put the file in `inbox_images` or `inbox_tables`, then pass only the **file name** to the tool.

#### What happens to the file after it is used

Files are **not deleted**. After a successful search or deduction, the MCP server moves the file into a `used/` subfolder of the same inbox, with a timestamp added to the front of its name:

```
inbox_images/
├── new_photo.jpg                          ← waiting to be used
└── used/
    └── 20261230-153012_test_image.jpg     ← already used
```

- **Recover a file:** move it back from `used/` to the inbox (and remove the timestamp if you like). If you put an original there by mistake, it is still safe in `used/`.
- **On failure:** the file stays in the inbox, so you can retry immediately.
- **Lookup:** the tools look only at files directly in the inbox. Files in `used/` are never picked up again.
- **Clean up:** files in `used/` are kept until you delete them. They may contain internal images or data, so empty the folder regularly.

Because `used/` is inside the mounted folder, you can see and manage it from your computer without changing `docker-compose.yml`.

### 3. Add the required request header

Every request to the Toposoid MCP server must include the custom header `X_TOPOSOID_TRANSVERSAL_STATE`. Requests without it are not processed.

```
X_TOPOSOID_TRANSVERSAL_STATE: {"userId":"ossuser","username":"guest","roleId":0,"csrfToken":"___###YOURTOKEN###___"}
```

Please replace `___###YOURTOKEN###___` with the token generated by the following command:

```bash
docker exec -i $(docker ps --format '{{.ID}}\t{{.Image}}' | awk '$2 ~ /toposoid-ui/ {print $1}') bash -c "cd /app/toposoid-ui && ./get_test_token.sh"
```

The value is a JSON string. In JSON configuration files, escape the inner double quotes (`\"`). Each client's configuration in [Usage](#usage) already includes this header.

> Treat the token like a password. Do not commit configuration files that contain it.

## Security: do not let AI assistants operate Docker

> [!WARNING]
> **We strongly recommend configuring your AI assistant so that it cannot run `docker` or `docker compose` commands, and cannot edit `docker-compose.yml`.**

Toposoid stores your knowledge base in Docker containers and volumes. An AI assistant with shell access can stop, rebuild, or remove them while trying to "fix" a problem. For example:

- `docker compose down -v` deletes the volumes, and **the entire knowledge base is lost**.
- Restarting or rebuilding containers interrupts document registration in progress.
- Editing `docker-compose.yml` can expose ports to the network or mount unintended host folders into containers.

The MCP server already gives the AI everything it needs (search and deduction). There is no reason for the AI to touch Docker. Start, stop, and update Toposoid yourself.

### General rules

- Do not give the AI a Docker-related MCP server or access to the Docker socket (`/var/run/docker.sock`).
- Keep command approval enabled. Never approve `docker` or `docker compose` commands proposed by the AI.
- Connect only the folders the AI needs (for example, the inbox folders). Avoid connecting folders where it could edit `docker-compose.yml`, or deny edits to that file as shown below.

### Claude Code

Add deny rules to `~/.claude/settings.json` (all projects) or `.claude/settings.json` (this project):

```json
{
  "permissions": {
    "deny": [
      "Bash(docker *)",
      "Bash(docker-compose *)",
      "Edit(**/docker-compose*.yml)"
    ]
  }
}
```

- `Bash(docker *)` matches `docker` and every command that starts with `docker `, including `docker compose ...`. Deny rules also apply when the command appears inside a chain such as `cd toposoid && docker compose down`.
- `Edit(...)` rules cover every built-in tool that edits files, so a separate `Write(...)` rule is not needed.
- A Bash deny rule does not match the same program called by its full path or inside `sh -c`. Keep the default permission mode and do not use `bypassPermissions`, so that anything unexpected still asks for your approval.

### Claude Desktop

Claude Desktop does not run shell commands by itself. Do not add MCP servers that can run shell commands or control Docker. If your environment provides a shell or file access to the AI, keep approval prompts enabled and do not approve Docker commands.

### Codex

These settings apply to the Codex CLI, the Codex IDE extension, and the ChatGPT desktop app, which share the same configuration.

1. Keep the sandbox on and review approval requests yourself in `~/.codex/config.toml`:

   ```toml
   sandbox_mode = "workspace-write"
   approval_policy = "on-request"
   approvals_reviewer = "user"
   ```

   Never run Codex with `--sandbox danger-full-access` or `--dangerously-bypass-approvals-and-sandbox` (`--yolo`) in the Toposoid home directory.

2. Forbid Docker commands with a rules file, for example `~/.codex/rules/default.rules`:

   ```python
   prefix_rule(
       pattern = [["docker", "docker-compose"]],
       decision = "forbidden",
       justification = "Do not operate Docker. Ask the user to start or stop Toposoid.",
       match = ["docker compose down -v", "docker-compose up -d", "docker ps"],
   )
   ```

   Restart Codex after adding the file. You can test it with:

   ```bash
   codex execpolicy check --pretty --rules ~/.codex/rules/default.rules -- docker compose down -v
   ```

> **Note:** `approval_policy = "untrusted"` has been retired and can prevent Codex from starting. Remove it if it is in your configuration.

### Grok Build (formerly Cursor)

Open **Settings → Agents → Approvals & Execution**.

- Do not use **Run Everything**.
- For the strongest protection, use **Allowlist** mode and never add `docker` or `docker-compose` to the allowlist. Commands that are not allowlisted require your approval.
- If you use **Auto-review**, also tell the classifier to send Docker commands to approval in `~/.cursor/permissions.json` (all projects) or `.cursor/permissions.json` (one project):

  ```json
  {
    "autoRun": {
      "block_instructions": [
        "Every docker and docker compose command should go through approval first.",
        "Any change to docker-compose.yml should go through approval first."
      ]
    }
  }
  ```

  Auto-review uses an AI classifier and is not a security boundary, so Allowlist mode is safer.

For the Grok Build Terminal UI (`grok`), configure permissions in `config.toml` as described in the Grok Build documentation.

### VS Code (GitHub Copilot)

- Keep the session's permission level at **Manual permissions** (the default). Do not use **Allow all**, and do not turn on `chat.tools.global.autoApprove`.
- Add terminal rules in your **User** settings so that Docker commands always ask for confirmation:

  ```json
  {
    "chat.tools.terminal.autoApprove": {
      "docker": false,
      "docker-compose": false
    }
  }
  ```

  A `false` rule makes VS Code ask for confirmation instead of running the command automatically. It does not block the command, so decline Docker commands when prompted.

### Gemini CLI

Create a policy file such as `~/.gemini/policies/toposoid.toml` to deny Docker commands:

```toml
[[rule]]
toolName = "run_shell_command"
commandPrefix = ["docker", "docker-compose"]
decision = "deny"
priority = 900
denyMessage = "Do not operate Docker. Ask the user to start or stop Toposoid."
```

Put the file in your user policy folder (`~/.gemini/policies/`). Project-level policy folders currently have no effect. The older `tools.exclude` setting is deprecated in favor of policy rules.

> Setting names change between client versions. If a setting above does not work, check the client's documentation for "command deny list" or "tool permissions".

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
      "args": [
        "-y", "mcp-remote", "http://localhost:9025/mcp",
        "--header", "X_TOPOSOID_TRANSVERSAL_STATE:${TOPOSOID_STATE}"
      ],
      "env": {
        "TOPOSOID_STATE": "{\"userId\":\"ossuser\",\"username\":\"guest\",\"roleId\":0,\"csrfToken\":\"___###YOURTOKEMN###___\"}"
      }
    }
  }
}
```

The header value is passed through the `TOPOSOID_STATE` environment variable so that the JSON is not split by argument parsing.

Restart Claude Desktop. To check the connection, click **+** in the chat box and select **Connectors**, or open the local MCP servers list in the app settings. If the server does not connect, check the logs (`mcp.log` and `mcp-server-toposoid.log`) in `~/Library/Logs/Claude` on macOS or `%LOCALAPPDATA%\Claude\logs` on Windows.

To use image and table search, add the Toposoid home directory as a working folder so Claude can place files in the inbox folders.

#### Claude Code

```bash
claude mcp add --transport http toposoid http://localhost:9025/mcp \
  --header 'X_TOPOSOID_TRANSVERSAL_STATE: {"userId":"ossuser","username":"guest","roleId":0,"csrfToken":"___###YOURTOKEMN###___"}'
```

Use single quotes around the header so that the shell keeps the double quotes inside the JSON.

Check the connection with `claude mcp list`, or run `/mcp` inside a session.

#### Agent Skill (recommended)

A ready-made skill (`SKILL.md`) teaches Claude when to use Toposoid, how to build regulation and hypothesis from a conversation, and how to explain results. Install it as a Claude skill, or place it in `~/.claude/skills/toposoid/SKILL.md` for Claude Code.

### Codex

The Codex CLI, the Codex IDE extension, and the ChatGPT desktop app share the same MCP configuration, so you only need to set it up once.

Add the server to `~/.codex/config.toml` (or `.codex/config.toml` in a trusted project). Use a TOML literal string (single quotes) for the header value so that the JSON needs no escaping:

```toml
[mcp_servers.toposoid]
url = "http://localhost:9025/mcp"
http_headers = { "X_TOPOSOID_TRANSVERSAL_STATE" = '{"userId":"ossuser","username":"guest","roleId":0,"csrfToken":"___###YOURTOKEMN###___"}' }
```

If you add the server with `codex mcp add toposoid --url http://localhost:9025/mcp` or from **MCP servers** in the ChatGPT desktop app or IDE extension, add the `http_headers` line to `config.toml` afterwards.

Run `codex mcp list`, or `/mcp` in the Codex TUI, to confirm that the Toposoid tools are listed.

### Other MCP clients

#### Grok Build (formerly Cursor)

Grok Build still uses the `.cursor` configuration folder. For the Agents Window, add the server to `~/.cursor/mcp.json` (all projects) or `.cursor/mcp.json` (one project). The Grok Build Terminal UI (`grok`) also reads `.cursor/mcp.json`, or you can use `grok mcp add`.

```json
{
  "mcpServers": {
    "toposoid": {
      "url": "http://localhost:9025/mcp",
      "headers": {
        "X_TOPOSOID_TRANSVERSAL_STATE": "{\"userId\":\"ossuser\",\"username\":\"guest\",\"roleId\":0,\"csrfToken\":\"___###YOURTOKEMN###___\"}"
      }
    }
  }
}
```

#### VS Code (GitHub Copilot agent mode)

Run **MCP: Add Server**, choose **HTTP**, enter `http://localhost:9025/mcp`, and select **Global → Copilot Global**. Or edit the configuration file directly:

- All workspaces: `~/.copilot/mcp-config.json` (or `$COPILOT_HOME/mcp-config.json`)
- One workspace: `.mcp.json` at the workspace root

```json
{
  "mcpServers": {
    "toposoid": {
      "type": "http",
      "url": "http://localhost:9025/mcp",
      "headers": {
        "X_TOPOSOID_TRANSVERSAL_STATE": "{\"userId\":\"ossuser\",\"username\":\"guest\",\"roleId\":0,\"csrfToken\":\"___###YOURTOKEMN###___\"}"
      },
      "tools": ["*"]
    }
  }
}
```

The older `.vscode/mcp.json` format (with a top-level `servers` object) is for the deprecated Local harness. Use the files above for new setups.

#### Gemini CLI

```bash
gemini mcp add --scope user --transport http \
  -H 'X_TOPOSOID_TRANSVERSAL_STATE: {"userId":"ossuser","username":"guest","roleId":0,"csrfToken":"___###YOURTOKEMN###___"}' \
  toposoid http://localhost:9025/mcp
```

Or edit `~/.gemini/settings.json` directly. Use `httpUrl` for Streamable HTTP (`url` is for SSE):

```json
{
  "mcpServers": {
    "toposoid": {
      "httpUrl": "http://localhost:9025/mcp",
      "headers": {
        "X_TOPOSOID_TRANSVERSAL_STATE": "{\"userId\":\"ossuser\",\"username\":\"guest\",\"roleId\":0,\"csrfToken\":\"___###YOURTOKEMN###___\"}"
      }
    }
  }
}
```

> For unpaid-tier and Google One users, Gemini CLI has been replaced by Antigravity CLI. Check the Antigravity documentation for its MCP settings.

#### Any other client

Use the HTTP endpoint `http://localhost:9025/mcp` directly, and configure the `X_TOPOSOID_TRANSVERSAL_STATE` header described in [Setup](#3-add-the-required-request-header). If the client only supports stdio servers, run it through `mcp-remote` with `--header`, as in the [Claude Desktop](#claude-desktop) example.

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
| Image or table search fails | The file is directly in `inbox_images` / `inbox_tables` (not in `used/`), and you passed the file name, not a full path. |
| Tools connect but every request fails | The `X_TOPOSOID_TRANSVERSAL_STATE` header is set, the JSON is valid (inner quotes escaped where needed), and the CSRF token is current. |
| A file disappeared from the inbox | It was used successfully and moved to `used/` in the same inbox. Move it back to use it again. |
| Search returns nothing for registered content | Document registration may still be in progress, or the knowledge base was reset. Check in the Toposoid UI. |
| Image / table URLs in results cannot be opened | They use Docker-internal host names. View the content in the Toposoid UI. |

## License
This program is offered under a commercial and under the AGPL license.
For commercial licensing, contact us at https://toposoid.com/contact.  For AGPL licensing, see below.

AGPL licensing:
This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.

## Author
* Makoto Kubodera([Linked Ideal LLC.](https://linked-ideal.com/))

Thank you!