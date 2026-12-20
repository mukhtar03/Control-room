# Control Room

An autonomous AI agent with MCP connectors, a policy harness, and a light glass interface.
Every action the agent takes passes through a gate: **allow**, **ask you first**, or **block**.
You can watch each step live and stop the agent at any time.

## Run it (3 minutes)

```bash
cp .env.example .env        # add a model key, or leave empty for Demo mode
docker compose up --build   # or: pip install -r requirements.txt && uvicorn app.main:app
```

Open http://localhost:8000.

- **No API key:** Demo mode runs a scripted walkthrough with sample data so you can see the full flow.
- **With a key:** set `MODEL` and the matching key. Any [LiteLLM](https://docs.litellm.ai) model works, including local `ollama/...` models.

## Connectors (MCP)

The `fetch` server is on by default. Toggle servers or paste a remote MCP URL in the sidebar.
For servers that need headers or env vars, edit `data/connectors.json`:

```json
{"servers": [
  {"name": "fetch", "transport": "stdio", "command": "python", "args": ["-m", "mcp_server_fetch"], "enabled": true},
  {"name": "my-api", "transport": "http", "url": "https://example.com/mcp", "headers": {"Authorization": "Bearer ..."}, "enabled": true}
]}
```

## Safety (read before deploying)

- Set `APP_TOKEN`. Without it, anyone with the URL can spend your LLM key.
- `app/policy.py` decides what runs freely. Names like `send`, `delete`, `pay`, `write` need your approval, and unknown tools always ask. Add hard blocks with `BLOCK_TOOLS=tool_a,tool_b`.
- Max 3 runs at once and `MAX_STEPS` per run cap runaway cost.

## Free trial, then paid

- `TRIAL_DAYS` starts counting at first launch. After that, new runs return a paywall.
- Create a payment link (for example a Stripe Payment Link), set `UPGRADE_URL`, and email each buyer a key from `LICENSE_KEYS`.
- This is a single-owner instance with manual keys. Multi-user accounts and automatic billing are the next build.

## Layout

```
app/main.py      API + SSE stream
app/agent.py     agent loop, MCP client, approval gate
app/policy.py    allow / ask / block rules
app/db.py        SQLite audit log + trial/licence
app/static/      the UI (one file, no build step)
```

## Roadmap

Public share links for run replays, per-user accounts, Stripe webhooks, scheduled runs.
