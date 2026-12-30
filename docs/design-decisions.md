[← Back to the README](../README.md)

# Design decisions

## Safety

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

## Running model-written code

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

## The coding agent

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

**"Done" is decided by the tests, not by the model.** Models often said "the tests now pass" without running them. The harness keeps its own record from the test runner's result, and any edit clears it.

**A wrapper adds a rule without touching the tool.** `protect_tests` and `must_read_first` each take a tool and return a new one with a check in front. `functools.wraps` keeps the name, docstring and arguments, because the model's description of the tool is built from them.

**Uploaded tests are code too.** pytest runs whatever is in the test files, so it only ever runs inside the sandbox. While building this, I found that running pytest on my own machine also collected tests the agent had written in `workspace/`, outside the sandbox. That folder is now excluded.

**JavaScript, and a runner that says "success" too easily.** The sandbox image also contains Node, copied as a single file, without npm. `commands_for_tests` picks pytest, Node or both from the file names, and every one of them has to pass. The server asks the same function whether `/fix` has anything to run, so there's only one rule for what counts as a test. Before trusting Node's test runner I tried to fool it: an empty test file, a file that quits early and a file where every test is skipped all ended with exit code 0. `/fix` would have reported each as a fix. The harness now also checks that Node reached the end and that at least one real test passed. Then I tried the same tricks on pytest, and two of them worked there too: skipping every test, and code that quits early. Python now gets the same check.

## Serving it over the web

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

## Making the API safer to run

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

## One harness, any model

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

## The chat page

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

## Keeping the agent on track

**Tool results can guide the model.**
A small model sometimes repeated the same search 10 times. Adding a "next step" hint to `search_wiki`'s result made this much rarer. (This is also why prompt injection is dangerous: models follow instructions they find in tool results.)

**Repeat-call detection in the harness, not the prompt.**
Even with a hint in the tool result, a small model sometimes repeated an identical call. The harness now keeps a fingerprint of every call made while answering one question, and refuses to run an exact repeat. Instead it tells the model to use the earlier result, try a different tool or arguments, or answer. A fingerprint is the tool name plus the arguments as JSON with sorted keys (`json.dumps(args, sort_keys=True)`), because the model doesn't always send arguments in the same order. The set of fingerprints resets for each new user message, since asking the same thing again later can be legitimate.

## Research quality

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

## Interface and testing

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

## Deployment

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
