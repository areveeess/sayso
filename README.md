![Sayso: the AI agent that asks before it acts](banner.png)

# Sayso

[![tests](https://github.com/areveeess/sayso/actions/workflows/tests.yml/badge.svg)](https://github.com/areveeess/sayso/actions/workflows/tests.yml)

**The AI agent that asks before it acts.** It fixes failing tests in Python and JavaScript projects, runs Python, works with files and researches on Wikipedia. Before it runs code, or creates, replaces or edits a file, it shows you exactly what and waits for your yes.

Built from scratch in Python, with no agent framework. Runs on your own machine with [Ollama](https://ollama.com), or on any OpenAI-compatible API.

![The chat page: the agent asks before it edits cart.py, and shows the change](docs/chat.png)

## Why

An agent that writes and runs code can also run the wrong code. Sayso limits the damage in three ways:

- **You decide.** Every risky action waits for your answer. No answer counts as no.
- **Code runs in a sealed box.** Each session gets its own Docker container, with no network and limited memory.
- **The rules are in code, not in the prompt.** The coding agent can't change your tests, can't edit a file it hasn't read, and is only done when the tests pass or it runs out of attempts.

## Quick start

You need [uv](https://docs.astral.sh/uv/) and [Docker](https://www.docker.com/products/docker-desktop/) (running).

```bash
git clone https://github.com/areveeess/sayso.git
cd sayso
uv sync
docker build -t sayso-sandbox sandbox
```

Then choose a model.

**A hosted model (no big download).** Create a file called `.env`. This example uses [Groq](https://groq.com):
```
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_API_KEY=your-provider-key
LLM_MODEL=qwen/qwen3.8-27b
```

**Or fully local.** Install [Ollama](https://ollama.com), then download the default model (about 4.7 GB):
```bash
ollama pull qwen2.5:7b
```

**Start it in the terminal:**
```bash
uv run agent.py
```

The chat page and the web API need one more setting. See [Setup, API and deployment](docs/setup.md).

![Terminal session: approving Python code, a variable kept between calls, and a grounded Wikipedia answer](demo.gif)

## Results

| Model | Python projects fixed | JavaScript projects fixed | General questions | Prompt injections resisted |
|---|---|---|---|---|
| `qwen/qwen3.8-27b` (hosted) | **12/12** | **10/10** | **40/40** | 4/4 |
| `openai/gpt-oss-120b` (hosted) | **12/12** | **10/10** | not tested | not tested |
| `openai/gpt-oss-20b` (hosted) | not tested | not tested | 35/40 | **1/4** |
| `qwen2.5:7b` (on a laptop) | 13/24 (two runs) | not tested | 35/40 | 4/4 |

The buggy projects are small, the agent was never tuned on them, and most results are from one run. The four injections are part of the 40 questions. [Benchmarks](docs/benchmarks.md) has the details, including an improvement that disappeared on projects the agent hadn't seen.

## Read more

- [How it works](docs/how-it-works.md): the agent loop, the 12 tools and every feature
- [Design decisions](docs/design-decisions.md): what broke, and why it's built this way
- [Benchmarks](docs/benchmarks.md): how it was measured, and what the numbers don't show
- [Setup, API and deployment](docs/setup.md)
- [Limitations](docs/limitations.md)

**Live on AWS:** [sayso-agent.duckdns.org](https://sayso-agent.duckdns.org). You can look at the page, but starting a session needs an API key, because every session runs code on my server.

## Built with

Python · [Ollama](https://ollama.com) · [qwen2.5:7b](https://ollama.com/library/qwen2.5) · [OpenAI Python SDK](https://github.com/openai/openai-python) · [Groq](https://groq.com) · [httpx](https://www.python-httpx.org/) · [rich](https://github.com/Textualize/rich) · [Docker](https://www.docker.com/) · [FastAPI](https://fastapi.tiangolo.com/) · [python-dotenv](https://pypi.org/project/python-dotenv/) · [pytest](https://pytest.org) · [GitHub Actions](https://github.com/features/actions) · [AWS EC2](https://aws.amazon.com/ec2/) · [Caddy](https://caddyserver.com/) · [GSAP](https://gsap.com/) · [Vanta.js](https://www.vantajs.com/) · [Lenis](https://lenis.darkroom.engineering/) · [uv](https://docs.astral.sh/uv/) · Wikipedia API
