[← Back to the README](../README.md)

# How it works

```mermaid
flowchart TD
    U[User message] --> L[LLM via OpenAI-compatible API<br/>local Ollama or hosted]
    L --> D{Tool call?}
    D -- no --> A[Show final answer]
    D -- yes --> S{Same call already made<br/>for this question?}
    S -- yes --> X[Tell the model to use the earlier result]
    S -- no --> P{Dangerous tool?}
    P -- yes --> Q[Ask user: allow? y/n]
    Q -- denied --> R[Send denial back to the model]
    Q -- allowed --> T[Run tool]
    P -- no --> T
    T --> R2[Send tool result back to the model]
    X --> L
    R --> L
    R2 --> L
```

1. The user's message is added to a `messages` list that holds the whole conversation.
2. The list is sent to the model along with a JSON schema for every registered tool. `function_to_schema()` builds each schema from the function's **type hints and docstring**.
3. If the model replies with `tool_calls`, the harness checks each call against the calls already made for this question. A new call goes to `run_tool()`, which looks the tool up by name in the session's tools dictionary, asks for approval if it's dangerous, and runs it with `func(**args)`. The result is appended as a `tool` message.
4. Steps 2–3 repeat until the model answers without a tool call, or the round limit is reached (10 rounds, or 20 for the coding agent).

All of this happens inside `agent_turn(message, user_text, tools, approve, on_tool)`, which returns the final reply as a string (there are a few optional settings for the coding agent) and never reads input or prints anything. The caller passes in two **callbacks**: `approve(name, args)` decides whether a dangerous tool may run, and `on_tool(name, args, result)` reports each tool call. The terminal's callbacks show a panel and ask `allow? (y/n)`. The web server's approval callback publishes the pending call and waits for an answer from a separate request, and its log callback collects tool calls into the JSON response.

Adding a new tool takes two steps: write a function with type hints and a clear docstring in `tools.py`, then add it to the dictionary in `make_tools()`.

## Project structure

```
sayso/
├── config.py        # settings: model, round limit, paths, system prompt, sandbox and session limits, API key (read from .env)
├── tools.py         # safe_path helper, all 12 tools, the Sandbox class, make_tools(), DANGEROUS set
├── agent.py         # agent_turn() (the agent loop), run_tool(), fingerprints(), and the terminal chat in main()
├── coder.py         # the coding agent behind /fix: its prompt, its rules and its reminders
├── server.py        # the FastAPI web API: sessions, messages, files, approvals, cleanup
├── static/
│   └── index.html   # the chat page (plain HTML, CSS and JavaScript, no build step)
├── llm.py           # the model client and function_to_schema()
├── repl.py          # the Python kernel that runs inside the sandbox container
├── eval.py          # runs the evaluation questions through each model and scores them
├── questions.json   # the 40 evaluation questions, with expected answers, files and tools
├── bench.py         # runs the coding agent on buggy projects and scores the result
├── bench/           # 15 projects used while improving the coding agent
├── holdout/         # 12 projects kept aside for a fair test
├── holdout_js/      # 10 JavaScript projects, also kept aside
├── sandbox/
│   └── Dockerfile   # the sandbox image: Python, pytest and Node
├── tests/
│   ├── test_tools.py    # tests for path safety, the file tools and session isolation
│   ├── test_sandbox.py  # tests that run code in a real Docker sandbox
│   ├── test_agent.py    # tests for the agent loop (fake model) and repeat-call fingerprints
│   ├── test_coder.py    # tests for the coding agent's rules (fake model)
│   ├── test_bench.py    # tests for the benchmark's scoring and for continuing after a rate limit
│   ├── test_server.py   # tests for the web API: keys, sessions, uploads, approvals and /fix
│   ├── test_eval.py     # tests for the evaluation's answer checks
│   └── test_llm.py      # tests for tool-schema generation
├── workspace/       # agent files: cli/ for the terminal, server/<session id>/ for each web session
└── .env             # your API key (ignored by git, never committed)
```

## All features

- **A coding agent that fixes failing tests.** Upload a Python or JavaScript project (or type `/fix` and the problem in the terminal) and it runs the tests, reads the code, edits it and runs the tests again. Every test run and every edit is shown to you first, with a diff. It can't change the test files, and it isn't finished until the tests pass or it runs out of attempts.
- **Agent loop with multi-step tool use.** The model can chain several tools to answer one question (e.g. search, then read a page, then answer), with a round limit to stop runaway loops.
- **Conversation memory.** The full message history is resent every turn, because LLMs are stateless.
- **12 tools:**
  | Tool | What it does |
  |---|---|
  | `get_current_time` | Current weekday, date and time |
  | `add_numbers` | Exact arithmetic (LLMs are unreliable at maths) |
  | `list_files` | List files inside the workspace |
  | `read_file` | Read a file inside the workspace |
  | `write_file` | Create or replace a file (**needs approval**) |
  | `append_file` | Add to the end of an existing file without erasing anything |
  | `edit_file` | Replace one exact piece of a file (**needs approval**) |
  | `search_code` | Find text in every file, with file names and line numbers |
  | `run_tests` | Run the project's tests in the sandbox, with pytest or Node (**needs approval**) |
  | `search_wiki` | Search Wikipedia for page titles |
  | `get_wiki_page` | Read a Wikipedia page, jumping to the redirected section or a keyword |
  | `run_python` | Run model-written Python in the session's sandbox, like a notebook cell (**needs approval**) |
- **Sandboxed code execution that works like a notebook.** Each session gets one Docker container with no network and a memory limit, running a small Python kernel (`repl.py`). Variables, functions and imports survive between calls, and the value of the last line is shown automatically, so the model doesn't need `print`.
- **Recovers from stuck or crashed code.** An infinite loop is stopped after 10 seconds and code that runs out of memory is detected. Either way the kernel restarts automatically and the model is told exactly what was lost (variables) and what's safe (files). The agent never freezes.
- **A private workspace per session.** Each session has its own folder, used by the file tools and mounted into its container as `/work`. A file saved with `write_file` can be imported in Python, and files that Python creates show up in `list_files`, but no session can see another session's files.
- **Sandboxed file access.** The agent can only touch files inside its own session's workspace folder.
- **Human-in-the-loop approval, in the terminal and over HTTP.** `write_file`, `edit_file`, `run_python` and `run_tests` pause before running. In the terminal they ask `allow? (y/n)`, with code shown in a box with syntax colouring and line numbers. Over the web API, the message request waits while the person reads the pending call from one endpoint and answers through another.
- **A chat page in the browser.** Open the server's address to chat, add files, fix failing tests, see each tool call, and approve or refuse each action on a card that shows the exact code or diff. Steps appear as they happen, **Stop** ends the work, and any file in the session can be downloaded. Past chats are kept in a History view, in your browser only. A sample project with a bug is one click away.
- **Error recovery.** Tool errors are sent back to the model instead of crashing the program, so the model can retry or explain.
- **Repeat-call detection.** The harness refuses to run the same tool with the same arguments twice in one question, which stops small models from looping.
- **Terminal UI with [rich](https://github.com/Textualize/rich).** A coloured prompt, a "thinking..." spinner while the model works, dimmed tool logs, a highlighted approval prompt, and answers rendered as Markdown (bold, lists, code).
- **Visible tool log.** Every tool call is shown with its arguments and result. Long results are shortened on screen, but the model still receives the full text.
- **Web API with [FastAPI](https://fastapi.tiangolo.com/).** Create a session, send it messages, delete it. Each session has its own conversation, its own Docker sandbox, its own files and its own Python variables, so several users can work at once without seeing each other's state.
- **One agent, two interfaces.** The terminal chat and the web API call the same `agent_turn()` function. Only the input, output and approval handling differ.
- **Protected API.** Every endpoint needs an API key in the `X-API-Key` header, and the server refuses to start at all if no key is configured.
- **Resource limits for sessions.** Only a fixed number of sessions (and so containers) can exist at once, and sessions that sit idle are reclaimed so abandoned ones can't hold the slots forever.
- **No leftover containers.** Sandboxes are removed when a session is deleted, when the server stops or reloads, and (for anything left by a crash) the next time the server starts. Containers are named after their owner and session (`agent-server-<session id>`, `agent-cli-<id>`), so the server only ever cleans up its own.
- **Choose the model per session.** The chat page offers the models the server allows, and each session keeps the one it started with. The server checks the choice against its own list, so a caller can't pick any other model on the account.
- **Any model, one setting.** The agent talks the OpenAI-compatible chat API, so the same code runs on local Ollama or a hosted provider. Three settings in `.env` choose the backend, and with none set it falls back to local Ollama.
- **Survives model service errors.** A rejected request, an unknown model, a rate limit or a dropped connection becomes a readable reply instead of a crash.
- **Automated tests.** 119 pytest tests cover the agent loop and the coding agent (with a scripted fake model), the web API, the real Docker sandbox, the file tools, session isolation and tool-schema generation. None of them need an LLM or an API key, and all of them run on every push.
- **An evaluation harness.** `eval.py` runs the same 40 questions, including prompt injections, through each model and scores the answers and the tools used (see [Evaluation](benchmarks.md#evaluation)). `bench.py` does the same for the coding agent, on 37 small buggy projects.

## Tests

```bash
uv run pytest
```

119 tests, which don't need an LLM or an API key. The 17 sandbox tests need Docker and are skipped if it isn't running. All of them run automatically on Linux with GitHub Actions on every push and pull request (see the badge at the top).
- **Agent loop:** tool results, unknown tools, denied tools, repairing rejected calls and the round limit, using a scripted fake model
- **Coding agent:** reminders, protected tests, reading before editing, using code from a reply, and approval for all of it
- **Web API:** keys, model choice, uploads and their limits, downloads that can't leave the session, late approvals, extra time, stopping, deleting a session mid-run, and starting a session without blocking the others
- **Docker sandbox:** running code and tests, persistent variables, no network, the mounted workspace, and recovery from a timeout
- **Session isolation:** one session can't list, read or path-traverse into another's files
- **Path safety:** blocks `../../` traversal and absolute paths, and allows tricky but safe paths like `../workspace/notes.txt`
- **File tools:** write, read, append, overwrite, missing files and listing, each run in an isolated temporary folder
- **Repeat detection:** fingerprints ignore argument order, and differ when the tool or the arguments differ
- **Tool schemas:** required and optional parameters, type mapping, and the fallbacks for a function with no type hints or docstring

To run the evaluation (it needs Docker, Ollama, and a Groq key in `.env` for the hosted models):
```bash
uv run python eval.py
```
Replies are saved to `results.json`, and running it again continues where it stopped. Delete that file after changing the questions, the prompt or the agent, so results from different versions don't mix.

To run the coding benchmark, give it a file for the results and a folder of projects. It uses the model in `.env`:
```bash
uv run python bench.py bench_results_1.json holdout
```
It also continues where it stopped if you run the same command again.

## Roadmap

- [x] Split the code into modules (config, tools, harness)
- [x] Unit tests for the tools that don't depend on the LLM
- [x] Detect repeated identical tool calls in the harness
- [x] Use Wikipedia's redirect section as the focus automatically
- [x] Terminal UI: colours, a "thinking" spinner, Markdown answers
- [x] Run model-written code in isolated Docker containers
- [x] One container per session, with the workspace mounted, so files survive between calls
- [x] A persistent Python kernel, so variables survive too and the last value is shown automatically (like Jupyter)
- [x] Time limits and automatic restart for stuck or crashed code
- [x] Automated tests for the sandbox, running in CI with real containers
- [x] A separate workspace for each session
- [x] Tests for the agent loop with a scripted fake model
- [x] An evaluation harness for comparing models
- [x] Harder evaluation questions, including prompt injections
- [ ] Mark output from `run_python` as untrusted too
- [x] Web API: sessions with their own conversation and sandbox, and cleanup of orphaned containers
- [x] API key on every endpoint, failing closed when no key is set
- [x] A limit on concurrent sessions, and expiry for idle ones
- [x] Containers named by owner and session, so the server only cleans up its own
- [x] A lock so the session limit can't be passed by simultaneous requests
- [x] Approval that pauses and asks the person over HTTP, instead of a flag in the request
- [x] A chat page for talking to the agent and approving code in the browser
- [x] A swappable model backend (local Ollama or a hosted API, chosen by config)
- [x] Catch model API errors instead of crashing
- [x] Explicit model timeout and retry count (instead of the SDK's 10-minute default)
- [x] One message at a time per session (`409` when busy)
- [x] Harden the sandbox for the internet (process, CPU and privilege limits), and hide the API docs on a public server
- [x] Run the tests on every push with GitHub Actions
- [x] Deploy to a cloud server behind HTTPS
- [x] A coding agent (`/fix`) in the terminal and on the chat page
- [x] A coding benchmark, with unseen projects for a fair test
- [x] Download fixed files, stop the agent and see past chats on the chat page
- [x] Fix JavaScript projects too
- [ ] Harder benchmark projects, then compare one agent with a team of planner, coder and reviewer
- [ ] Ask the model to cite which tool result each claim came from
