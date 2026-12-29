[← Back to the README](../README.md)

# Setup, API and deployment

## Run it in the terminal

**Requirements:** [Ollama](https://ollama.com) (or an account with a hosted provider, see below), [uv](https://docs.astral.sh/uv/) and [Docker Desktop](https://www.docker.com/products/docker-desktop/) (it must be running, because every session gets its own container). uv installs the right Python version for you.

```bash
# 1. Download the model (about 4.7 GB)
ollama pull qwen2.5:7b

# 2. Get the code
git clone https://github.com/areveeess/sayso.git
cd sayso

# 3. Install dependencies and build the sandbox image
uv sync
docker build -t sayso-sandbox sandbox

# 4. Run
uv run agent.py
```

Type `quit` to exit. The terminal agent can only read and write files inside `workspace/cli/`, which also appears as `/work` inside the code sandbox. The sandbox container (and the Python kernel inside it) is created when the agent starts and deleted when it exits.

**Use a hosted model instead of Ollama:** add three lines to `.env` (any OpenAI-compatible provider works; this example uses Groq). Pick a model that supports tool use. You can list the models your key can use with `uv run python -c "from llm import client; print([m.id for m in client.models.list()])"`.
```
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=your-provider-key
LLM_MODEL=the-model-id
```
To offer a choice of models on the chat page, also add `LLM_MODELS` with a comma-separated list from the same provider. Remove or comment out all of these lines together to go back to local Ollama. If the URL is set without a model, the app refuses to start instead of mixing two backends. The agent prints the model it's using when it starts. Two more optional settings control waiting for the model: `LLM_TIMEOUT` (seconds per attempt, default `60`) and `LLM_MAX_RETRIES` (default `2`).

**Example prompts:**
```
what files do I have?
who is johnny joestar and what is his stand?
add "buy milk" to todo.txt
add 5 + 7, then add 100 to that
use python to calculate the 30th fibonacci number
/fix the discount is wrong when the basket is empty
use python to set x = 42          (then, in a new message)  use python to show x * 2
```

## Run it as a web API

First create a file called `.env` in the project folder with a long random key. You can generate one with:
```bash
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
```
```
AGENT_API_KEY=paste-the-generated-key-here
```
`.env` is in `.gitignore`, so the key is never committed. Then start the server:
```bash
uv run fastapi dev server.py --no-reload
```
(`--no-reload` matters: the agent writes `.py` files, and with reloading on, each one would restart the server and end every session.)

Open `http://127.0.0.1:8000/` for the chat page and paste your key there, or open `http://127.0.0.1:8000/docs`, click **Authorize**, paste your key, and try every endpoint directly. Other clients send the key in an `X-API-Key` header. The session limit and idle timeout are `MAX_SESSIONS` and `SESSION_IDLE_TIMEOUT` in `config.py`. On a public server, also add `HIDE_DOCS=true` to `.env`, which removes `/docs`, `/redoc` and `/openapi.json`.

| Endpoint | What it does |
|---|---|
| `GET /models` | lists the models a session may use, and the default |
| `POST /sessions` | creates a session with its own sandbox and returns its `session_id` and `model`. Takes an optional `{"model": "..."}` (`400` if it isn't on the list). `429` if the session limit is reached, `503` if the sandbox can't start |
| `POST /sessions/{session_id}/files` | takes `{"path": "cart.py", "content": "..."}` and saves a text file in the session's workspace. `413` if it's too big, `400` for a path outside the workspace, `409` if there are too many files or the agent is working |
| `POST /sessions/{session_id}/messages` | takes `{"text": "..."}` and returns `{"reply": ..., "tool_calls": [...], "stopped": false}`. An optional `"id"` names the turn, so its reply can be found again after a reload. A text starting with `/fix` runs the coding agent. If the model wants a dangerous tool, the request waits for approval. `409` if the session is already answering a message. |
| `GET /sessions/{session_id}/files` | lists the session's files (up to 200) |
| `GET /sessions/{session_id}/files/{path}` | downloads one file. `404` for anything outside the session's workspace |
| `GET /sessions/{session_id}/pending` | returns `pending` (the tool call waiting for approval, with its `id`, the seconds left and what it would change, or `null`) and `turn` (the steps so far, and the reply once it's done). `?seen=3` leaves out the first three steps |
| `POST /sessions/{session_id}/approve` | takes `{"id": "...", "allow": true}` or `false` and answers that request (`409` if it's no longer waiting). With no answer within `APPROVAL_TIMEOUT` seconds, the call is denied. |
| `POST /sessions/{session_id}/extend` | takes `{"id": "..."}` and restarts that request's time limit, up to 10 times |
| `POST /sessions/{session_id}/stop` | stops the agent at its next step and refuses the waiting request (`409` if it isn't working) |
| `DELETE /sessions/{session_id}` | removes the session, its sandbox and its files |

Every endpoint returns `401` without a valid key, and an unknown or expired `session_id` returns `404`.

## Deploy it on a Linux server

Install Docker, uv and Caddy, clone the repository, run `uv sync` and `docker build -t sayso-sandbox sandbox`, and create `.env` with `HIDE_DOCS=true`. Then create `/etc/systemd/system/agent.service`:
```ini
[Unit]
Description=Sayso AI agent
After=network-online.target docker.service
Wants=network-online.target
Requires=docker.service

[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/sayso
ExecStart=/home/ubuntu/.local/bin/uv run fastapi run server.py --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```
Put this in `/etc/caddy/Caddyfile`, using a domain that points to the server:
```
your-domain.example {
    reverse_proxy 127.0.0.1:8000
}
```
Then run `sudo systemctl enable --now agent` and `sudo systemctl reload caddy`. The user running the service must be in the `docker` group.
