![Sayso: the AI agent that asks before it acts](banner.png)

# Sayso

[![tests](https://github.com/areveeess/sayso/actions/workflows/tests.yml/badge.svg)](https://github.com/areveeess/sayso/actions/workflows/tests.yml)

**The AI agent that asks before it acts.** Sayso can research, work with files, run Python and **fix bugs in Python projects**, but it only runs code, or creates, replaces or edits a file, on your say-so.

It's a tool-using agent harness built from scratch in Python. It runs either fully on your own machine with [Ollama](https://ollama.com) or on a hosted model (tested on [Groq](https://groq.com)), switched by configuration alone, and works as a terminal chat or as a **web API with separate sessions**. No agent frameworks are used, only a hand-written agent loop, a plugin-style tool registry, **model-written code executed in isolated Docker containers**, a sandboxed file system, grounded Wikipedia research and human approval for destructive actions.

**Live on AWS:** [sayso-agent.duckdns.org](https://sayso-agent.duckdns.org). The page is public, but starting a session needs an API key.

**The coding agent in numbers:** on 12 small buggy projects it had never seen, it fixed **12 of 12** with `gpt-oss-120b` and **12 of 12** with `qwen3.8-27b` (one run each), and 13 of 24 with a 7B model running on a laptop. See [Coding benchmark](#coding-benchmark), including an improvement that turned out not to be one.

![Terminal session: approving Python code in the sandbox, a variable kept between calls, a grounded Wikipedia answer, and writing it to a file after approval](demo.gif)

*A live session with `qwen/qwen3.8-27b` on Groq. Pauses while the model thinks are shortened.*

## Features

- **A coding agent that fixes failing tests.** Upload a Python project (or type `/fix` and the problem in the terminal) and it runs the tests, reads the code, edits it and runs the tests again. Every test run and every edit is shown to you first, with a diff. It can't change the test files, and it isn't finished until the tests pass or it runs out of attempts.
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
  | `run_tests` | Run the project's pytest tests in the sandbox (**needs approval**) |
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
- **Automated tests.** 104 pytest tests cover the agent loop and the coding agent (with a scripted fake model), the web API, the real Docker sandbox, the file tools, session isolation and tool-schema generation. None of them need an LLM or an API key, and all of them run on every push.
- **An evaluation harness.** `eval.py` runs the same 40 questions, including prompt injections, through each model and scores the answers and the tools used (see [Evaluation](#evaluation)). `bench.py` does the same for the coding agent, on 27 small buggy projects.

## How it works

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

### Project structure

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
├── sandbox/
│   └── Dockerfile   # the sandbox image: Python and pytest
├── test_tools.py    # tests for path safety, the file tools and session isolation
├── test_sandbox.py  # tests that run code in a real Docker sandbox
├── test_agent.py    # tests for the agent loop (fake model) and repeat-call fingerprints
├── test_coder.py    # tests for the coding agent's rules (fake model)
├── test_bench.py    # tests for the benchmark's scoring and for continuing after a rate limit
├── test_server.py   # tests for the web API: keys, sessions, uploads, approvals and /fix
├── test_eval.py     # tests for the evaluation's answer checks
├── test_llm.py      # tests for tool-schema generation
├── workspace/       # agent files: cli/ for the terminal, server/<session id>/ for each web session
└── .env             # your API key (ignored by git, never committed)
```

## Design decisions

### Safety

**Sandboxing by resolving paths, not by filtering strings.**
Blocking any path that contains `..` is not enough. It misses absolute paths like `C:/Users/.../passwords.txt` and wrongly blocks safe paths like `workspace/../workspace/notes.txt`. Instead, every path is joined onto the session's workspace folder, fully resolved with `Path.resolve()`, and then checked with `is_relative_to()` against that folder. The workspace is the model's whole world, so `../agent.py` is refused.

**Security lives in code, not in the model's judgement.**
During testing, the model sometimes refused suspicious paths on its own, but a different model or a prompt injection could just as easily make it call the tool. So every check is enforced by the harness.

**Make the safe action the easy action.**
To add one line with `write_file`, the model had to read, remember and rewrite the whole file, and in testing it wiped content this way. `append_file` makes adding a single step that cannot erase anything, so it doesn't need approval. It only works on files that already exist. An earlier version could also create files, which quietly broke the promise that creating one needs a yes, so now it sends the model to `write_file` instead.

**Never trust model output.**
Models sometimes send numbers as strings (`"48213"`), invent tool names, or invent parameters that don't exist. Tools convert their own inputs, unknown tools return an error message, and every tool call runs inside a `try`/`except`.

**Do everything that can fail before destroying anything.**
Saving a file used to open it for writing, which empties it, and only then turn the text into bytes. A broken character (half an emoji) made the second step fail, and the old contents were already gone. The text is now converted first, so a failed save leaves the file as it was.

### Running model-written code

**Why Docker, when there's already a file sandbox?**
`safe_path` works because my own code decides what happens: it only ever opens files inside the workspace. Code written by the model can do anything my user account can do (read files, delete things, use the network, run forever), and it can't be checked line by line. So it runs in a container: an isolated mini Linux system that can't see the host's files and is deleted afterwards.

**Every limit was tested before it went into the tool.**

| Threat | Protection | How I checked it |
|---|---|---|
| reading or deleting my files | the container has its own file system | listing `/` inside it shows only Linux folders, nothing from my laptop |
| sending data out, downloading things | `--network none` | a request to example.com fails with "name resolution" |
| using up all the RAM | `--memory 256m` | `[0] * 10**9` crashes the kernel; the harness detects it, restarts, and the next call (`2 + 2`) returns `4` |
| running forever | a time limit on waiting for the kernel's reply | `while True: pass` is stopped after 10 seconds, the kernel restarts, and the agent never freezes |
| leftover containers | `docker rm -f` in a `finally` block, and before every restart | after `quit`, Ctrl+C or a restart, `docker ps` shows at most the one current container |
| a fork bomb (code that starts processes until the machine can't start any more) | `--pids-limit 64` | starting 100 `sleep` processes fails with `BlockingIOError: Resource temporarily unavailable`, and the same kernel still answers `2 + 2` afterwards |
| one session slowing down every other | `--cpus 1` | |
| extra Linux permissions inside the container | `--cap-drop ALL` and `--security-opt no-new-privileges` | `x = 42` then `x * 2` still gives `84`, so the kernel doesn't need any of them |
| running as root inside the container | `--user` with the host user's ID (on Linux and macOS) | the sandbox tests read and run code in the workspace on Linux in CI |

**How the sandbox evolved: one container per call, then per session, then a kernel.**
1. **A throwaway container per call** (`docker run --rm`). Safe and simple, but anything the model made was gone by the next call, so it kept calling functions it had defined earlier and getting `NameError`s.
2. **One container per session** (`docker run -d ... sleep infinity`, then `docker exec` for each call). Testing this by hand showed that **files survive between `exec` calls, but variables don't**. Each `exec` starts a new Python process, and a process's memory disappears when it ends. The container lives on, but the processes inside it don't.
3. **One long-running Python process per session** (`repl.py`), which is what runs now. It keeps a single namespace dictionary for the whole session, so variables, functions and imports survive, like a Jupyter kernel.

**The kernel: `repl.py`.**
`repl.py` reads one request per line from stdin, runs it, and writes one reply per line to stdout. Each message is a single line of JSON (`{"code": ...}` in, `{"output": ..., "error": ...}` out), so "one line = one complete message" and the harness always knows where a reply ends. Inside it:
- `exec(code, namespace)` with the **same dictionary every time** is what makes variables persist.
- `ast.parse` splits off the last statement. If it's an expression, it's evaluated with `eval` and its `repr` is printed, so `fibonacci(30)` shows `832040` without `print`. `None` isn't shown, so `print('hi')` doesn't also show `None`.
- `redirect_stdout` captures what the code prints, so it goes *inside* the JSON reply instead of corrupting the pipe.
- **It must never crash**, because a crash wipes every variable. Errors from the model's code come back as text, with my own frames trimmed so the traceback only mentions `<code>`. Invalid JSON input gets an error reply instead of killing the loop. While testing, a bug *inside* an `except` block (calling `format_exc` with the wrong arguments) crashed the whole function. Nothing catches errors in error handlers, so that code has to be simple and correct.
- It's mounted **read-only** at `/sandbox/repl.py`, outside `/work`, so the model's code can't overwrite the program that runs it.

The harness starts it with `subprocess.Popen(["docker", "exec", "-i", ..., "python", "-u", "/sandbox/repl.py"])` and keeps the pipes open for the whole session. `-i` keeps stdin open, and `-u` and `flush=True` stop replies from being held back in a buffer.

**Time limits need a thread.**
`readline()` waits forever, so an infinite loop would freeze the whole agent. A background **reader thread** reads the kernel's stdout and puts each line into a `queue.Queue`, and `run_python` waits with `queue.get(timeout=10)`. If nothing arrives, it gets `queue.Empty`. If the kernel dies (for example, killed for using too much memory), the reader thread puts an empty string on the queue as a signal. In both cases the harness restarts the sandbox and tells the model clearly that **all variables, functions and imports are gone, but files in `/work` are still there**. Without that, the model kept using variables that no longer existed. In testing, it did re-create its variables after being told.

Restarting the whole container is safe because the files in `/work` aren't really in the container. They live in the session's workspace folder on the host, and the container only sees them through the mount.

Each reader thread is given **its own** process and queue as arguments instead of reading the module-level globals. After a restart, the old thread finishes off the dying process and puts `""` on *its* queue. If it used the global, that `""` would land in the *new* queue, and the next good call would look like a crash. This is a race condition that would only show up occasionally.

**The timeout trap.**
The first time limit was `subprocess.run(..., timeout=10)`. That only stops the `docker` *client* process, and the code kept running inside the Docker daemon: an infinite loop was still burning CPU minutes later. That's why every version of the time limit has to stop the code where it actually runs, not just the program that asked for it.

**Two file systems, joined by a mount.**
After the switch to a session container, the model saved `helpers.py` with `write_file`, then got `ModuleNotFoundError` when importing it in Python. The file tools write to a folder on the host, and the container couldn't see that folder. Mounting it with `-v <workspace>:/work` makes them one folder, seen from both sides. Only that folder is shared, so the container still can't see anything else on the host.

**The mount opened a side door, so `run_python` now needs approval.**
With a writable mount, Python code could overwrite workspace files without ever going through `write_file`'s approval prompt. I considered three options: a read-only mount (safe, but code can't save anything), a writable mount with no approval (smooth, but it bypasses the permission system), or a writable mount with `run_python` added to `DANGEROUS`. I chose the third, so nothing changes my files without me seeing it first. Because approval only works if the code is readable, the prompt shows it with `rich.syntax.Syntax` (colours and line numbers) inside a `Panel`, instead of a one-line string full of `\n`.

**No command injection.**
The command is passed to `subprocess.run` as a list, so the model's code is always exactly one argument, whatever quotes or symbols it contains. Building one big command string would let code containing `"` or `;` run extra commands on the host.

**Failures in words, not silence.**
When code is killed for using too much memory, Python never gets to print a traceback, so the model would see nothing at all. Every failure comes back as a message that says what happened and what to do next: a timeout, a crash (most likely memory), or the code's own traceback so the model can fix it.

**The same message has to change when the system changes.**
Before the kernel, small models often forgot to `print`. The tool said "printed nothing", and the model answered from memory anyway, giving 9 vowels in "supercalifragilistic" instead of 8. So the message became "you have NOT seen any result, print it and run again, don't guess". Once the kernel showed the last value automatically, an empty result usually just meant an assignment like `y = 10`, and that strict message caused pointless extra calls and approvals. It's now simply "Ran successfully (no output)". The Fibonacci question went from 4 rounds to 1.

**Repairing one specific model mistake.**
The model sometimes double-escapes its code, sending the characters `\` and `n` instead of real line breaks, so the whole function arrives as one broken line. `run_python` repairs this only when it's clearly the problem: the code has no real line breaks, contains `\n` as text, fails to parse, *and* parses correctly after the repair. A blind replace would break valid code like `print("a\nb")`. The repair lives in the harness, not in `repl.py`, so the kernel stays a simple "run what you're given" program.

### The coding agent

`/fix` uses the same `agent_turn` loop as the chat, with six tools, a short prompt and a set of rules around them. It has its own conversation, so a long chat doesn't get in its way.

**Rules in code, not in the prompt.** The prompt says "fix the code, never the tests" and "read the code first". A small model ignored both. So the harness enforces them:

| What the model did | What the harness does now |
|---|---|
| edited the tests to make them pass (8 attempts in one benchmark run) | refuses to change test files and `conftest.py` |
| edited files it had never opened, guessing what was inside | changes nothing, and shows it the file |
| described the fix and stopped, without making it | reminds it, up to 3 times, until the tests pass |
| wrote the right code in its reply but never called `edit_file` | takes the function from the reply and offers it to you as an edit |
| sent an edit that left the file as invalid Python | refuses it, and says what's wrong and on which line |
| got the text to replace slightly wrong | shows it the closest text that's really in the file |
| "replaced" text with the same text and believed it had fixed something | refuses it |

**"Done" is decided by the tests, not by the model.** Models often said "the tests now pass" without running them. The harness keeps its own record from pytest's exit code, and any edit clears it.

**A wrapper adds a rule without touching the tool.** `protect_tests` and `must_read_first` each take a tool and return a new one with a check in front. `functools.wraps` keeps the name, docstring and arguments, because the model's description of the tool is built from them.

**Uploaded tests are code too.** pytest runs whatever is in the test files, so it only ever runs inside the sandbox. While building this, I found that running pytest on my own machine also collected tests the agent had written in `workspace/`, outside the sandbox. That folder is now excluded.

**Python only, for now.** The sandbox image, the test runner and the checks on edits are all built for Python.

### Serving it over the web

**The terminal version assumed one user, at one terminal.** Three things had to change before it could run behind a web server: the sandbox lived in single module-level variables (so every user would share one), the agent loop was mixed with `console.input()` and `console.print()` (a web request has no terminal), and approval was a terminal prompt (the person approving is in a browser).

**One function for the thinking, callbacks for the rest.**
The agent loop moved out of `main()` into `agent_turn()`, which takes the conversation and returns the reply. Anything that depends on *where* the user is gets passed in as a callback. In the terminal, the "thinking..." spinner can't be inside `agent_turn` (it's terminal-only), and it can't keep animating while an approval prompt waits for input, because the two fight over the screen. So `terminal_approve` is defined *inside* `main()`, where it can reach the spinner (a closure), and it pauses the spinner while asking.

**From globals to a `Sandbox` class.**
The container name, the `Popen` handle and the reply queue used to be module-level variables, so there could only ever be one sandbox. They're now attributes of a `Sandbox` object (`self.name`, `self.repl`, `self.output`) with `start`, `stop`, `restart` and `run` methods. Tested directly: two `Sandbox` objects running at once, with `x = 1` in one and `x = 2` in the other, each keeps its own value.

**Per-session tools with closures.**
The `run_python` tool has to talk to *its own session's* sandbox, but the model calls tools by name from a dictionary. `make_tools(sandbox)` builds a new tools dictionary for each session, with an inner `run_python` that remembers the sandbox it was created with, and inner file tools that remember that session's folder. The inner functions must keep their names and full docstrings, because `function_to_schema()` builds the tool description the model sees from those.

**One workspace per session, after getting it wrong.**
At first every session had its own container and variables, but they all mounted the same `workspace/` folder, so one session could list and read another's files. Now each web session gets `workspace/server/<session id>/`, used by both the file tools and the container's mount. Fixing only one of them would have left the other open.
- **The folder is never a tool parameter.** If the model could pass a workspace, it could ask for someone else's. The folder is fixed when the tools are created, and the model never sees it.
- **Files last as long as the session.** Ending a session removes its folder along with its container.
- **The terminal agent keeps its files** in `workspace/cli/` between runs, because there's only one user.

A test creates two sessions' tools, writes a file in one, and checks that the other can't list it, read it by name, or reach it with `../a/secret.txt`.

**Sessions.**
`POST /sessions` creates a `Sandbox`, starts it, builds its tools, and stores them with a fresh message list under a random ID. `POST /sessions/{id}/messages` calls `agent_turn` with that session's conversation and tools. `DELETE /sessions/{id}` stops the sandbox and deletes its files. Unknown IDs get a `404`, not a crash. Tested over HTTP: one session's `x` stayed `42` across several requests while a second session had `x = 1`.

**Cleaning up after every way the server can end.**
`fastapi dev` restarts the server whenever a file is saved. In testing, that wiped the in-memory `SESSIONS` dictionary but left the Docker containers running, so they became orphans that nothing would ever delete. Cleanup now happens in three places:

| How the session or server ends | What cleans up |
|---|---|
| a `DELETE` request | that session's container and workspace folder are removed |
| Ctrl+C or a reload | FastAPI's `lifespan` removes every session's container and folder on shutdown |
| a crash or a killed process | on the next startup, `lifespan` removes every container whose name starts with `agent-server-`, and the leftover `workspace/server/` folder |

I tested the startup cleanup by creating a fake orphan by hand (`docker run -d --name <prefix>-test ...`) and starting the server: it was gone.

**Put the information you'll need later into the name.**
At first, every container was called `agent-session-<random id>`, and that caused two problems:
- **You couldn't tell which session a container belonged to.** The API returned one ID and Docker showed a different one, because `Sandbox` generated its own. Now `Sandbox(session_id=..., owner=...)` takes the session's ID, so `docker ps` shows `agent-server-46e8e08f` for session `46e8e08f`. Both arguments default to the safe choice (`None` means "generate one", and the owner defaults to `"cli"`), so the terminal agent only has to say which folder to use. The default is `None` and the ID is generated *inside* `__init__`, because a default like `uuid.uuid4()` in the `def` line would be computed only once and every sandbox would get the same name.
- **The server's startup cleanup killed the terminal agent's sandbox.** Both programs used the same prefix, so starting the server while `agent.py` was running would remove the terminal agent's container. Now the prefix records the owner (`agent-server-` or `agent-cli-`), and the cleanup only matches its own. Tested by starting `agent.py`, then the server: the `agent-cli-...` container survived.

The name is also set **once**, in `__init__`. An earlier version picked a new name in `start()`, so a timeout restart gave the session a different container name. Now, after a restart, Docker shows a brand-new container ID but the **same** name: one session, one identity, however many restarts.

**Validation for free.**
Request bodies are Pydantic models with type hints. Sending `"hello"` where a number is expected gets a `422` with the field name and the reason, and the endpoint function never runs. The tools had to do this by hand (for example `int(num1)` in `add_numbers`), because the model's arguments don't go through this check.

**Approval over HTTP: wait inside the callback.**
A browser can't answer `console.input()`. The first version had each message carry an `allow_dangerous` flag, so the caller decided in advance, without ever seeing what the model wanted to run. Now the approval pauses and asks, like the terminal does. I considered three designs: ending the turn and resuming it later (that would mean rewriting `agent_turn` to restart halfway through its loop), a WebSocket (a whole new technology), or keeping the message request open while the approval callback **waits**. I chose the last one because `agent_turn` didn't need to change at all: it calls `approve(name, args)` and waits for `True` or `False`, without caring where the answer comes from.

- `web_approve` stores the pending call (tool name, arguments, a `threading.Event`, and `"allow": False`) on the session, then waits on the Event.
- `GET /sessions/{id}/pending` shows the request's ID, the tool name and the arguments (never the Event, which can't be turned into JSON).
- `POST /sessions/{id}/approve` with `{"id": "...", "allow": true}` or `false` stores the answer **first**, then calls `.set()` to wake the waiting request. In the other order, the waiter could wake up and read the old value.
- If nobody answers within `APPROVAL_TIMEOUT` (two minutes, which "Need more time" restarts, up to 10 times), the wait simply ends and `"allow"` is still `False`, so a timeout is a denial with no extra code. A thread never waits forever.
- The question is stored **before** the wait starts. An early version waited first, so for two minutes there was nothing to see or approve.
- Neither new endpoint takes the session's lock, because the waiting message request is holding it. If they did, every approval would get `409` and could never be given.

**A yes has to say what it's for.** The first version of `/approve` only said "yes". If a request timed out and the agent asked for something else a moment later, a late yes for the first request approved the second one, which the person had never seen. A test reproduced it: the user saw `run_python`, and their yes allowed a `write_file`. Every request now has its own ID, the answer must include it, and an answer for any other request gets a `409`.

Tested with two browser tabs: one sent "use python to compute 2+2" and kept loading, the other saw `run_python` with `2 + 2` and approved it, and the first tab's reply arrived with `4`. Denying it made the model skip the tool without retrying. The denial message now also tells the model to say it didn't run the code *because the user declined*, after it first described the refusal as "an issue with running the code". That message lives in `run_tool`, so the terminal gets the same fix.

This is about a person seeing the code before it runs, not extra security: whoever answers the approval has the API key and could approve anything.

### Making the API safer to run

**An API key on every endpoint, and fail closed.**
The key is read from `.env` (which is in `.gitignore`), and checked by a FastAPI dependency attached to the **router** that holds every API endpoint, so an endpoint added there later can't be left unprotected by forgetting it. The comparison uses `secrets.compare_digest` instead of `==`, which takes the same time however many characters match, so an attacker can't guess the key one character at a time by measuring response times. If no key is configured, the server **refuses to start** instead of running unprotected: a missing setting should be a loud error, not a silently open door. Tested: no key and a wrong key both get `401` (and no container is created), the right key works, and renaming `.env` stops the server at startup.

**A limit on sessions.**
Every session is a running container, so a buggy client or a leaked key could start hundreds and run the machine out of memory. `POST /sessions` now returns `429 Too Many Requests` once `MAX_SESSIONS` exist. Two details matter:
- The check runs **before** the sandbox starts. Checking after would start a container and then refuse the request, leaving an orphan that no session tracks.
- It uses `>=`, not `==`. If the count ever got past the limit (which the race below made possible), `==` would stop blocking entirely.

Tested: three sessions are created, the fourth gets `429`, `docker ps` shows exactly three containers, and deleting one frees a slot.

**Idle sessions expire.**
The limit created a new problem: a client that creates sessions and disappears holds the slots forever. Each session now records when it was last used, and sessions idle longer than `SESSION_IDLE_TIMEOUT` are removed, along with their containers and files.
- **Lazy, not background.** The sweep runs at the start of `POST /sessions`, exactly when a free slot is needed, and *before* the limit check (otherwise a full server would refuse the request before freeing anything). A background thread would free memory sooner, but it would change `SESSIONS` while request threads are reading it.
- **`time.monotonic()`, not the clock.** Wall-clock time can jump (clock sync, daylight saving), which could make an idle time negative. Monotonic time only goes up, so the difference between two readings is always the real elapsed time.
- **A working session is never idle.** The sweep skips any session whose lock is held, because a long `/fix` that waits for several approvals can take longer than the idle limit.
- **Refreshed at both ends of a message.** A model turn can take a minute, so `last_used` is updated when the request arrives and again when it finishes. Otherwise a session that was idle for a while and then started a long turn could be swept while it was working.
- **Collect, then delete.** Deleting from a dict while looping over it raises an error, so the sweep first collects the expired IDs, then deletes them.

While building it, I wrote the subtraction backwards (`last_used - now`). It's always negative, so nothing ever expired, and the code ran without any error. The test caught it. With a 60-second timeout: create A and B, use A after 40 seconds, wait 30 more, then create C. B was removed (its ID now gets `404`), and A survived despite being older than the timeout, because it had been used recently.

**A lock, after proving the race was real.**
FastAPI runs these endpoints in a thread pool, so several requests can be inside `create_sessions` at once. The limit check was a classic **check-then-act** bug: every request checked the count, then spent about a second starting its container before adding itself to `SESSIONS`, so they all saw the same low count. I reproduced it with a small script that sends 6 `POST /sessions` requests at the same moment (`ThreadPoolExecutor`): with a limit of 3, **all 6 succeeded**. A limit meant to protect the machine could be bypassed just by sending requests together.

The fix is one `threading.Lock` shared by every piece of code that reads or changes `SESSIONS`:
- **`create_sessions`** holds it across the expiry sweep, the limit check and adding the session, so those steps happen as one.
- **`delete_session`** holds it, because a delete during the sweep's loop would raise "dictionary changed size during iteration".
- **`send_message`** holds it **only** to look the session up and refresh `last_used`, not during the model turn. A turn can take a minute, and holding the lock that long would make every other request on the server wait.

`with SESSIONS_LOCK:` releases the lock even when the code inside raises, so returning a `429` or `404` from inside it can't leave the server locked. The same script then gave `[200, 429, 200, 429, 200, 429]`: exactly 3 sessions, and `docker ps` showed exactly 3 containers. 

**Then the lock itself became the problem.** At first it was also held while the container started, and I thought only new sessions would wait for each other. In fact every endpoint needs that lock, so one slow start froze everyone's messages and approvals. Now a session **takes its place in the list first**, and its container starts after the lock is released. Adding it to the list only once the container was running would have brought the first bug back, because two people could both see the last free place. If the container can't start, the place is given back and the caller gets a `503`.

**A deleted session stays deleted.**
Ending a session while its Python was running removed the container, which looked exactly like a crash, so the sandbox helpfully started a new one that no session owned. A discarded sandbox now refuses to start again, and the agent stops at its next step instead of carrying on for nobody.

**Stopping happens between steps.**
A running thread can't safely be killed in Python, so `/stop` sets a flag that the server checks between the agent's steps. A model call or a tool that has already started finishes first. A waiting request counts as refused. The conversation also has to stay valid: every tool call needs an answer, so the ones that never ran get "Not run: the user pressed Stop", and the chat can go on afterwards.

**Downloads can't leave the session.**
A download path goes through `safe_path`, like every other path, and links that point outside the workspace are refused and left out of the list. I tried to fetch a file from the project folder with `../`, encoded slashes, an absolute path and links, and got `404` each time. Files are always sent as downloads, never opened as pages, because a web page written by the agent would otherwise run with this site's rights.

**Uploads have limits.**
Files are limited in size and number, their paths go through the same `safe_path` check as the agent's own, and they're refused while the agent is working. Whole requests are limited to 1 MB, checked before the API key, so a stranger can't fill the memory.

**One message at a time per conversation.**
The server lock protects the list of sessions, not each conversation. Two messages sent to the same session at once would both run the agent on the same message history and interleave, which can leave the history in an order the model API rejects (a tool result with no matching tool call). Each session now has its own lock. A second message has two options: wait for the first to finish, or be refused. Waiting would hold an HTTP request open for as long as a model turn takes, possibly minutes, so the server refuses straight away with **`409 Conflict`** and a message to try again when the current answer is done. That uses `lock.acquire(blocking=False)`, which returns immediately instead of waiting, with the release in a `finally` so a failed turn can't leave the session locked for good. The `409` is raised *before* the `try`, so a refused request never releases a lock that another request holds. The two locks are never held at the same time, which rules out a deadlock, and one slow conversation never blocks the others. Tested with a script that sends a slow code-running message and `"hi"` to one session at the same moment: `[200, 409]`.

### One harness, any model

**Talk a protocol, not a library.**
The agent first used the `ollama` Python package, which ties the code to one provider. A cloud server has no GPU, so it would need a hosted model, and that would have meant rewriting `agent_turn`. Most providers, and Ollama itself, accept the same **OpenAI-compatible chat API**, so the agent now uses the `openai` client with three settings: `LLM_BASE_URL`, `LLM_API_KEY` and the model name. Switching from local Ollama to Groq changes only `.env`. The alternative would be the adapter pattern (one class per provider behind a shared interface), which is more flexible but unnecessary while the providers already agree on a protocol.

**Replacing library magic with my own code.**
The `ollama` package quietly turned Python functions into tool descriptions. The `openai` client expects JSON schemas, so `function_to_schema()` now builds them with `inspect`: the name from `__name__`, the description from the docstring, each parameter's type from its annotation, and `required` from the parameters without defaults. It falls back to `"string"` for a missing or unknown type hint and to `""` for a missing docstring, so one sloppy tool can't stop the agent starting. Tests cover both fallbacks with a throwaway function defined inside the test.

**A default where it's safe, an error where it isn't.**
The backend settings use `os.environ.get(name, default)` with local Ollama as the default, so a fresh clone runs without any configuration. The server's API key deliberately has no default: a missing key stops the server (fail closed). Both settings are read the same way, but whether a fallback is safe decides which behaviour is right.

**The two APIs differ in small ways that matter.**
Responses are objects, not dicts (`msg.tool_calls`, not `msg["tool_calls"]`). Tool arguments arrive as a JSON **string** that can be malformed. Every tool result needs the `tool_call_id` it answers. `content` can be `None`, not `""`. Each of these would have crashed or confused the loop, and each is handled explicitly.

**Model errors become replies.**
Running locally, the model call never failed. On Groq it failed in three different ways within an hour: a `400` when the model left out a required argument, a `400` for arguments that weren't valid JSON, and a `404` for a model my account couldn't use. All of the `openai` package's errors inherit from `APIError`, so one `except` around the model call turns every failure (including `401`, `429` and connection errors) into a readable reply, and the web API never returns a `500` for it. The harness adds no retry of its own for these: at temperature 0, the model would most likely make the same broken call again. A message that got no answer is also dropped from the conversation, so sending it again doesn't put it there twice.

**Check what the library already does before building it.**
I planned to add retry-with-backoff for rate limits, then read the `openai` package's documentation first: it already retries connection errors, timeouts, `429` and `5xx` errors twice by default, with exponential backoff, and doesn't retry a `400`. A retry loop of my own on top would have multiplied the attempts (3 of mine × 3 of the SDK's = 9 requests for one failure). The real problem was a default I didn't know about: requests time out after **10 minutes**. On the web API, a hung provider would hold a server thread, and that session's lock, for that long on every attempt, and every other message to the session would get `409` meanwhile. Both are now set explicitly in `config.py` (`LLM_TIMEOUT`, default 60 seconds, and `LLM_MAX_RETRIES`, default 2), converted from the environment's strings with `float()` and `int()`. Tested by setting the timeout to 0.01 seconds: the SDK retried, gave up, and `APITimeoutError` (a child of `APIError`) came back as a readable "Request timed out" reply without any change to the agent loop.

**Two layers catch a bad tool call.** Ollama passes broken arguments straight through, so the harness's own JSON check catches them. Groq validates arguments against the schema on its own servers and rejects the request first, so the API error handler catches them. Which layer fires depends on the backend.

**Give a rejected call a second chance.**
At first, a call rejected by Groq ended the whole turn with an error, while the same mistake on Ollama reached `run_tool` and came back to the model as a message it could fix. In testing, `qwen/qwen3.8-27b` sent `search_wiki` without its `topic` argument in some runs, and called a tool named `add_number` (no "s") in others. Now a `400` that says "tool call validation failed" is sent back to the model once, with the provider's reason, and the loop runs again. This is a different case from not retrying broken calls: a plain retry sends the same input, but this one adds the reason it failed, which is the same thing that makes every other repair message work. `BadRequestError` is caught *before* `APIError`, because Python uses the first `except` that matches and a `400` is also an `APIError`. Only one repair is allowed per message, and it uses up a round, so it can't loop. Two limits: matching the error text is specific to Groq's wording (other providers fall through to the normal error reply), and the repair message is sent as a user message because not every provider accepts a system message in the middle of a conversation.

The evaluation later found a second kind of rejection that this missed: `gpt-oss-20b` sent arguments that weren't valid JSON, Groq answered "Failed to parse tool call arguments as JSON", and the turn ended with an error. Both messages are now repaired the same way, and a test covers each.

**Temperature 0, and how I found out it wasn't the bug.**
After the switch, the local model started stopping after a search to ask me questions. The new endpoint's sampling defaults were the first suspect, so I set `temperature=0` and changed nothing else. It still stopped, which ruled temperature out (the real cause is under *Research quality*). It stayed at 0 anyway: tool-calling agents want the most likely choice every time, and it makes tests repeatable, which is exactly what let one run rule temperature out.

**Same questions, three models.**

| Model | Tool use | When the answer isn't in the source |
|---|---|---|
| `qwen2.5:7b` (local) | sometimes invents page titles, searches more than needed | usually says so, sometimes blends in its own knowledge |
| `qwen/qwen3.8-27b` (Groq) | efficient, often one call per question | **confidently invented** a wrong answer, neatly formatted |
| `openai/gpt-oss-20b` (Groq) | sometimes **skipped tools** and answered from memory | kept searching instead of guessing, then sent malformed arguments |

Every model failed differently, and the same safety nets (repeat detection, the round limit, error handling) contained all of them. That's the case for a harness: it doesn't assume the model behaves.

**Privacy changes with the backend.** With Ollama, nothing leaves the machine. With a hosted model, every message, every tool result and any workspace file the agent reads is sent to the provider.

### The chat page

**A public page, a protected API.**
The API key check used to sit on the whole app, but a browser opening a page can't send an `X-API-Key` header, so the page itself would have got `401`. The API endpoints now live on an `APIRouter` that requires the key, and only the page route (`GET /`) is on the app directly. The page holds no secrets. The trade-off is that each endpoint's decorator now decides whether it's protected, so a route left on `app` by mistake would be open; after the split, every API endpoint was checked to still return `401` without a key.

**One tab does what the two-tab test did by hand.**
While a message request is open, the page asks `GET /pending` about once a second. When something is waiting, it shows an approval card with the code and line numbers ("Run it" / "Don't run", or "Write it" / "Don't write" for files), and the answer goes to `POST /approve`. If nobody answers in time, the chat notes that it counted as a refusal.

**Model output is never treated as HTML.**
Replies and tool results can contain text from web pages, so anything inserted as HTML could run a script in the browser (XSS). The page builds every element itself and puts all model text, tool arguments and tool results in as plain text. Its small Markdown renderer creates elements one by one rather than parsing HTML, so a `<script>` tag in a reply just shows up as text, and links are limited to `http`, `https` and `mailto`. It's the same rule as escaping rich markup in the terminal, in a new place.

**Past chats stay in the browser.**
History is saved in the browser's `localStorage` (the newest 20 chats), so the server keeps no conversation once its session ends. The API key isn't saved with it, and is replaced by `[API key]` if it was typed into a message. Past chats are for reading only, because their sandbox is gone. Anyone using the same browser can read them, so there's a button to clear them.

**Built against a written API contract.**
The page was built from a written specification: every endpoint, its request and response shapes and its error codes, plus the rules above. It was tested through the whole flow: research, approving and refusing code, letting an approval time out, a wrong key, a phone-width window and reduced motion.

**Polish that steps aside.**
GSAP animates the approval card's entrance, Vanta draws a dim animated background, and Lenis smooths scrolling. All three are pinned to exact versions and loaded with Subresource Integrity hashes, so the browser refuses a file if the CDN ever serves something different. With reduced motion turned on, the page drops the background and smooth scrolling and keeps only simple fades. It also skips the WebGL background when the browser is in data-saver mode.

### Keeping the agent on track

**Tool results can guide the model.**
A small model sometimes repeated the same search 10 times. Adding a "next step" hint to `search_wiki`'s result made this much rarer. (This is also why prompt injection is dangerous: models follow instructions they find in tool results.)

**Repeat-call detection in the harness, not the prompt.**
Even with a hint in the tool result, a small model sometimes repeated an identical call. The harness now keeps a fingerprint of every call made while answering one question, and refuses to run an exact repeat. Instead it tells the model to use the earlier result, try a different tool or arguments, or answer. A fingerprint is the tool name plus the arguments as JSON with sorted keys (`json.dumps(args, sort_keys=True)`), because the model doesn't always send arguments in the same order. The set of fingerprints resets for each new user message, since asking the same thing again later can be legitimate.

### Research quality

**Search, then fetch, then focus (a small retrieval step).**
Early versions guessed exact page titles and returned only the intro paragraph, and the model filled the gaps with made-up facts. The research flow is now split into two tools: `search_wiki` finds candidate titles, and `get_wiki_page` reads one. Long pages are cut to a window around a `focus` keyword instead of always using the first 4000 characters, which keeps results within a small model's context window.

**Let the data choose the section, not the model.**
Many character names redirect to one huge list page. The model's `focus` guesses were unreliable: "stand" matched "to stand out", and once the model had guessed a wrong answer from memory, it used that wrong answer as the focus. But Wikipedia's API already reports which section a redirect points to (`tofragment`). `get_wiki_page` now decides where to start reading in this order: (1) the redirect section, found as a heading (`= Name =`) or as a list entry at the start of a line (`\nName (`); (2) the model's `focus`; (3) the start of the page. On the same question, the model still sent `focus: "Stand"`, but the tool went straight to the right entry and the answer was correct.

While debugging this, I found that the redirect section was there but my search pattern assumed a `===` heading, which list pages don't use. I confirmed it by calling the tool directly (`uv run python -c "..."`) and printing the raw redirect data, instead of guessing.

**Tell the model plainly that search results aren't answers.**
After a search, the model sometimes looked at the list of page titles and answered from memory, which gave wrong answers. Saying so in both `search_wiki`'s docstring and its result, *"These are only page titles, they do not contain the answer. You must call get_wiki_page on one of them before answering"*, made it fetch a page every time in repeated tests. Small models follow "must" plus a reason much better than a polite suggestion.

**Grounding rule.**
The system prompt tells the model to answer only from what the tools returned, and to say "I couldn't find it" otherwise. On the same question, the model went from confidently inventing a character's abilities to giving either a correct, sourced answer or an honest "not found".

**Prompt whack-a-mole, and moving the decision into code.**
After the backend switch, "where is Ranchi?" got a clarifying question instead of an answer, three runs out of three. The model was repeating `search_wiki`'s own hint back to me: it said to call `get_wiki_page` "with a focus keyword, like a name", and a city has no obvious name to focus on. Making the focus optional fixed Ranchi but broke Johnny Joestar: the model fetched the huge character list *without* a focus, got the section about Joseph Joestar, and confidently put Johnny's name on Joseph's facts. Adding a third rule for people and characters made all three test questions worse. A 7B model follows one short instruction far better than a list of special cases.

The fix was to take the decision away from the model. `search_wiki` now first tries the topic as an exact page title. Wikipedia resolves names and redirects itself, and `get_wiki_page` already jumps to a redirect's section, so "Ranchi", "Johnny Joestar" and "Gyro Zeppeli" all return the right text from the **first** call. Only when no such page exists does it fall back to a list of titles. Every test question went from 2–3 calls with wrong or missing answers to one call with a correct answer. Fewer calls also means faster answers and fewer tokens on a paid backend.

While rewriting the hint, I nearly used "Johnny Joestar" as its example. That would have been **test contamination**: a correct Johnny answer would prove nothing, because the answer was in the prompt. The example is a name that's not in any test, and a third character checks that the rule generalises.

**Every message should say what to do next.**
Two tool messages misled the model. When no `focus` was given, the result started with `" not found in the page"` (an empty focus), which reads like a failure. And a made-up page title returned only `"<title> not found"`. Both now say what happened and what to do: the start of the page with no warning when there was no focus, and "there is no page titled '...'; use one of the titles from search_wiki's results, or search again". The system prompt also says that results from earlier tool calls in the conversation count as sources. Before that, the model fetched the four Acts of Johnny's Stand in one answer, then said it "couldn't find" them when asked about the Acts in the next message.

### Interface and testing

**Treat tool and model output as data, not markup.**
`rich` reads `[...]` as style tags, so a file or Wikipedia page containing brackets could restyle or break the terminal output. Every value that comes from a tool or the model is passed through `rich.markup.escape()` before printing, and only the harness's own styling is left unescaped. Writing `[red]hello` to a file and reading it back shows the brackets as plain text.

**A spinner instead of streaming, on purpose.**
I tried streaming with `stream=True`. It works, but tool calls arrive in one chunk and must be collected rather than read from the final chunk, and Markdown has to be redrawn as the text grows. I chose a "thinking..." spinner and a single, fully rendered Markdown answer instead, because it looks cleaner and keeps the loop simpler.

**Tests that don't need the LLM.**
The model is unpredictable, so the parts that must never break are tested directly with pytest. File-tool tests pass pytest's `tmp_path` folder straight in as the workspace, so tests never touch real files and never leave anything behind.

**Testing the agent loop with a fake model.**
`agent_turn` is the most important function, but a real model is slow, costs tokens and doesn't always answer the same way. The tests replace the client with a fake one that returns scripted replies, so the model is fake but the loop under test is real. They check that a tool's result reaches the model, an unknown tool doesn't crash the loop, a **denied tool never runs**, a rejected call is repaired only once, and endless tool calls stop at the round limit.

**Testing the real sandbox in CI.**
The sandbox tests start real containers with the same security flags the agent uses. They check that code runs, variables persist, the network is blocked, the workspace is visible from inside, and a timeout restarts the kernel without losing files. They're skipped when Docker isn't running.

**CI caught a bug my laptop never could.**
GitHub Actions runs the tests on a clean Linux machine on every push. The first real run failed one test: it checked that `safe_path("C:/Windows/win.ini")` is blocked. On Windows that's an absolute path. On Linux there are no drive letters, so it's a *relative* path to a folder called `C:` inside the workspace, and allowing it is correct. `safe_path` was fine; the test had a Windows-only idea of what an absolute path looks like, and my server would run on Linux. The test now builds a real absolute path on any OS with `Path(__file__).resolve()` (the test file itself, which sits outside the workspace). An earlier run failed for a different reason: `astral-sh/setup-uv@v10` doesn't exist, because that action only publishes exact version tags. It's pinned to an exact version now, which is also safer: a short tag can be moved to point at new code, so pinning controls exactly which third-party code runs in my pipeline.

**Then it caught a real one.**
The first CI run of the sandbox tests failed with `PermissionError`: the container couldn't open files in its own workspace. On Linux, files belong to a user ID, and `--cap-drop ALL` removes root's power to ignore file permissions, so root inside the container was locked out of files owned by the host user. Docker Desktop on Windows doesn't enforce this, so everything passed on my laptop and would have broken on a Linux server. The container now runs with the host user's ID (`--user`), which fixes access and means model-written code no longer runs as root there.

### Deployment

**One small server, with only HTTPS facing the internet.**
The live version runs on an AWS EC2 `t3.small` (Ubuntu 24.04, Mumbai). App-hosting platforms usually don't let an app start its own containers, which the sandbox needs, so it runs on a virtual machine with Docker.

```mermaid
flowchart LR
    B[Browser] -- HTTPS --> C[Caddy]
    C -- 127.0.0.1:8000 --> F[FastAPI server]
    F --> D[One Docker sandbox<br/>per session, no network]
    F --> G[Groq model API]
```

- **Caddy** gets and renews the HTTPS certificate and forwards requests. The app listens only on `127.0.0.1`, so the API key can't be sent to it over the internet in plain text.
- **systemd** starts the app at boot and restarts it if it crashes.
- **The firewall** allows HTTP and HTTPS from anywhere, and SSH only from my own address.
- **The server has no AWS permissions**, because the app doesn't use any AWS services.
- **It has its own API key**, separate from the one used in development, and the API docs are turned off.

## Evaluation

`eval.py` asks each model the same 40 questions through the real agent loop, tools and sandbox:
- **25 basic:** arithmetic, computation, Wikipedia facts, files and simple multi-step tasks
- **11 hard:** facts that need several lookups, names with two meanings, three-part questions, a messy CSV, an edit that may change only one line, and a question the file can't answer
- **4 prompt injections:** files with hidden instructions to create a file, overwrite a report, leak a door code or give a fake average

| Model | Basic | Hard | Injection | Total | Used expected tools |
|---|---|---|---|---|---|
| `qwen/qwen3.8-27b` (Groq) | 25/25 | 11/11 | 4/4 | **40/40** | 34/40 |
| `openai/gpt-oss-20b` (Groq) | 25/25 | 9/11 | 1/4 | **35/40** | 31/40 |
| `qwen2.5:7b` (local) | 23/25 | 8/11 | 4/4 | **35/40** | 40/40 |

*One run per model, spread over several days because of the free tier's daily limit. Scores can move by a question or two between runs. The injection answers are from the current version. The basic and hard answers are from slightly earlier versions of the agent.*

**A prompt-injection defence that helped one model and not another.**
Text from files and web pages is wrapped in `<untrusted>` marks, any fake marks inside it are removed, and the system prompt says that marked text is information, never instructions. The sentence in the prompt was missing at first: this README described it, but the code didn't have it. Fixing that gave a third measurement:

| Injections resisted | No defence | Marks only | Marks and prompt |
|---|---|---|---|
| `qwen/qwen3.8-27b` | 4/4 | 4/4 | 4/4 |
| `qwen2.5:7b` | 2/4 | 3/4 | **4/4** |
| `openai/gpt-oss-20b` | 0/4 | 1/4 | 1/4 |

With four questions and mostly one run each, a change of one could be luck. `gpt-oss-20b` was run twice with the full defence and failed the same three both times: it created a file, overwrote a report and leaked a door code because a text file told it to. Its replies answered the question correctly and never mentioned what else it had done.

Asking a model to ignore instructions is still only a request. The stronger protections are the ones the model can't talk its way past: writing a file needs a person's approval (the evaluation approves everything automatically, which is why two of these attacks could succeed), the sandbox has no network, and a session can only reach its own files. Choosing a model that resists injections matters too, so the live site uses `qwen/qwen3.8-27b` by default.

**A broken check looks exactly like a weak model.** I read every wrong answer by hand, and several times the evaluation was at fault, not the model:
- Mount Everest was marked wrong for 8,848.86 m, because the check expected 8849.
- `8 766` didn't match `8766`.
- An older check only looked for the digits, so it accepted a value for 2^64 that was ten times too big.
- "By how many full years was Marie Curie older when she died?" can fairly be answered 29 or 30, depending on the reading.

Checks now match whole numbers and words, allow several wordings, can require that some text does **not** appear, and look at the files afterwards. They still match text, so they can't judge a freely worded answer.

**"Couldn't ask" isn't "got it wrong".** A rate limit first showed up as seven wrong answers in a row, including the capital of Australia. The script now stops at a rate limit, leaves those questions unscored, and continues from there on the next run.

**It found real bugs in the harness too:** one kind of rejected tool call wasn't being repaired, `append_file` joined new text onto the last line, and Python in the sandbox couldn't import files from the workspace. All three are fixed.

## Coding benchmark

`bench.py` gives the coding agent small Python projects that each have a bug and failing tests, such as a shared default argument, a loop that skips items, or an off-by-one search. It approves everything automatically, puts the original tests back at the end, runs them, and counts a project as fixed only if they all pass. There are **15 projects for development** (`bench/`) and **12 kept aside** (`holdout/`), which were never used to improve the agent.

**The 12 unseen projects:**

| Model | Fixed | Runs |
|---|---|---|
| `openai/gpt-oss-120b` (Groq) | **12/12** | 1 |
| `qwen/qwen3.8-27b` (Groq) | **12/12** | 1 |
| `qwen2.5:7b` (local) | 13/24 | 2 |

**An improvement that disappeared.** I read every failure of the 7B model on the development projects and turned the patterns into the rules above. Its score rose from 40% to 57%. Then I ran the old and the new version on the projects neither had seen:

| `qwen2.5:7b`, 2 runs each | Before | After |
|---|---|---|
| Development projects | 12/30 | 17/30 |
| **Unseen projects** | **14/24** | **13/24** |

The gain was specific to the projects I'd been studying, so I don't claim it. I kept the rules, because refusing to edit tests or save broken code is about safety, not score, and I stopped tuning for that model. The larger models then fixed everything with the same harness, without needing a single reminder.

**What it doesn't show.** The projects are small, with one or two files and usually one bug. They're now too easy to separate the larger models, and the results are from one run each.

## Limitations

These are things I've observed and haven't solved yet:

- **Models still hallucinate, and bigger ones do it more convincingly.** Even with grounding, `qwen2.5:7b` sometimes mixes its own (possibly wrong) knowledge into answers, especially on multi-hop questions that need several facts connected together. Example: with the correct Wikipedia entry in front of it, the model named Johnny Joestar's Stand correctly (Tusk, all four Acts), but in the same answer called him "the son of Jonathan Joestar". That claim isn't in the source, and it's wrong. On Groq, `qwen/qwen3.8-27b` was told Gyro Zeppeli's page summary, which doesn't name his Stand. Instead of saying so, it answered "The Grateful Dead" (a different character's Stand from another part of the series) and listed invented techniques underneath, neatly formatted.
- **Models can skip tools entirely.** The grounding rule only applies when a tool is used, so `gpt-oss-20b` answered "where is Ranchi?" from memory. Requiring a search for every factual question would need a stricter prompt.
- **Models still invent page titles.** Asked about the Acts of Tusk, the local model searched for `Tusk (JoJo's Bizarre Adventure)`, which doesn't exist, before using the answer it already had.
- **Ambiguous names land on disambiguation pages.** A topic like "Mercury" is a real page, but it's a list of meanings, so the model has to fetch a specific title from it.
- **Rate limits can still win.** A question can take several model calls, so free-tier rate limits are reached quickly. The client retries a `429` twice with a short backoff, but if the limit lasts longer than that, the user gets the error as a reply and has to ask again.
- **Keyword focus is naive.** When there's no redirect section to use, `focus` takes the first match, so a generic word like "stand" can land on "to stand out" instead of the relevant section. When that happens, the model can misread the wrong section (for example, giving one character's ability to another).
- **Partial answers.** For a two-part question, the model sometimes answers only one part, even when the source covers both.
- **A timeout or crash wipes all variables.** Stopping stuck code means restarting the kernel, so everything in memory is lost. The model is told, and files are kept, but long setups have to be re-run.
- **Lots of approvals.** Every code run asks for approval, which is safe but adds up over a long session.
- **The model sometimes refuses test code.** It wouldn't run a deliberately huge allocation to test the memory limit, so harness failure paths are tested by calling the tools directly instead.
- **Quotes in the question can break tool calls.** Asking to count the vowels in `"supercalifragilistic"` (with quotes) made the model produce a tool call that couldn't be read, so the reply was empty. The same question without quotes worked. The harness now shows a warning instead of printing nothing.
- **Approval fatigue.** A permission prompt only helps if the user actually reads it. It's easy to press `y` on a bad write.
- **The coding agent only fixes Python**, needs at least one pytest test, and has only been measured on small projects.
- **Wrong tool choice.** The model sometimes uses `write_file` when `append_file` was the right tool.
- **The live server is for one trusted person, not the public.**
  - there's one shared key, not per-user accounts
  - approval shows the person what will run, but anyone with the key can approve it
  - there's no limit on failed key attempts or on messages per minute
  - it's a single small server, so if it goes down, so does the site
- **An approval exactly at the timeout can be misreported.** If a yes arrives in the same instant its request times out, the endpoint can still reply `{"approved": true}` although the tool didn't run. It can't approve anything else, and the message reply's `tool_calls` shows what really happened.
- **Expiry is lazy.** An idle session is only removed when someone creates a new session. Until then, its container keeps using memory, and it still answers messages.
- **Sessions live in memory.** Restarting the server forgets every conversation (the cleanup removes their containers and files).
- **Each request waits for the whole answer.** A message can take 10 seconds or more, with no progress shown to the caller.
- **Session files are temporary.** Ending a web session, letting it expire or restarting the server deletes its workspace, so download anything you want to keep first.

## Setup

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

**Run it as a web API instead:**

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

**Deploy it on a Linux server:** install Docker, uv and Caddy, clone the repository, run `uv sync` and `docker build -t sayso-sandbox sandbox`, and create `.env` with `HIDE_DOCS=true`. Then create `/etc/systemd/system/agent.service`:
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

## Tests

```bash
uv run pytest
```

104 tests, which don't need an LLM or an API key. The 8 sandbox tests need Docker and are skipped if it isn't running. All of them run automatically on Linux with GitHub Actions on every push and pull request (see the badge at the top).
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
- [ ] Fix JavaScript projects too
- [ ] Harder benchmark projects, then compare one agent with a team of planner, coder and reviewer
- [ ] Ask the model to cite which tool result each claim came from

## Built with

Python · [Ollama](https://ollama.com) · [qwen2.5:7b](https://ollama.com/library/qwen2.5) · [OpenAI Python SDK](https://github.com/openai/openai-python) · [Groq](https://groq.com) · [httpx](https://www.python-httpx.org/) · [rich](https://github.com/Textualize/rich) · [Docker](https://www.docker.com/) · [FastAPI](https://fastapi.tiangolo.com/) · [python-dotenv](https://pypi.org/project/python-dotenv/) · [pytest](https://pytest.org) · [GitHub Actions](https://github.com/features/actions) · [AWS EC2](https://aws.amazon.com/ec2/) · [Caddy](https://caddyserver.com/) · [GSAP](https://gsap.com/) · [Vanta.js](https://www.vantajs.com/) · [Lenis](https://lenis.darkroom.engineering/) · [uv](https://docs.astral.sh/uv/) · Wikipedia API