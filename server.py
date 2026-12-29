from fastapi import FastAPI, HTTPException, Depends, APIRouter
from fastapi.security import APIKeyHeader
from tools import get_current_time, add_numbers, Sandbox, make_tools, commands_for_tests, safe_path, read_text, write_text, SandboxGone
from config import API_KEY, SYSTEM_PROMPT, MAX_SESSIONS,SESSION_IDLE_TIMEOUT, HIDE_DOCS, APPROVAL_TIMEOUT, HERE, WORKSPACE, MODELS, MAX_FILE_SIZE, MAX_FILES, MAX_BODY_SIZE
from pydantic import BaseModel
import uuid
import subprocess
from contextlib import asynccontextmanager
from agent import agent_turn, DENIED
from coder import fix
import secrets
import time
import threading
from fastapi.responses import FileResponse
import shutil
import functools
from pathlib import Path

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

class AddRequest(BaseModel):
    num1: int
    num2: int

class MessageRequest(BaseModel):
    text: str
    id: str | None = None         # the page's own name for this turn, so it can find the reply after a reload


class SessionRequest(BaseModel):
    model: str | None = None      # None means the default model


class ApproveRequest(BaseModel):
    id: str 
    allow: bool

class ExtendRequest(BaseModel):
    id: str

class FileRequest(BaseModel):
    path: str
    content: str

def require_api_key(key: str | None = Depends(api_key_header)):
    if key is None or not secrets.compare_digest(key.encode(), API_KEY.encode()):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")

router = APIRouter(dependencies=[Depends(require_api_key)])

def cleanup_leftover_sandboxes():
    result = subprocess.run(
        [
            "docker",
            "ps",
            "-aq",
            "--filter",
            "name=agent-server-",
        ],
        capture_output=True,
        text= True,
    )
    ids = result.stdout.split()
    if ids:
        subprocess.run(["docker", "rm", "-f"] + ids, capture_output=True)

def expire_idle_sessions():
    now = time.monotonic()
    expired = []
    for session_id, session in SESSIONS.items():
        if session["lock"].locked():
            continue
        if now-session["last_used"]> SESSION_IDLE_TIMEOUT:
            expired.append(session_id)

    return [SESSIONS.pop(session_id)["sandbox"] for session_id in expired]                      

@asynccontextmanager
async def lifespan(app):
    if not API_KEY:
        raise RuntimeError("AGENT_API_KEY is not set. Put it in .env before starting the server.")
    cleanup_leftover_sandboxes()
    shutil.rmtree(WORKSPACE / "server", ignore_errors=True)
    yield
    for session in SESSIONS.values():
        session["sandbox"].discard()

app = FastAPI(lifespan=lifespan, max_body_size=MAX_BODY_SIZE, docs_url=None if HIDE_DOCS else "/docs", redoc_url= None if HIDE_DOCS else "/redoc", openapi_url=None if HIDE_DOCS else "/openapi.json", )
SESSIONS = {}
DEFAULT_TASK = "The tests in this folder are failing. Find the bug and fix it."
SESSIONS_LOCK = threading.Lock()
MAX_EXTENDS = 10          # how many times "Need more time" works on one request
MAX_LISTED = 200          # the agent's code can make any number of files, so the list has an end
CONTEXT_LINES = 2         # lines shown above and below an edit
NOT_RUN = "Not run: the user pressed Stop."
STOPPED = "(The user pressed Stop, so this wasn't finished.)"


class Stopped(Exception):
    """The user pressed Stop while the agent was working."""


def find_session(session_id):
    with SESSIONS_LOCK:
        if session_id not in SESSIONS:
            raise HTTPException(status_code=404, detail="Session Not Found")
        return SESSIONS[session_id]


@router.get("/hello")
def hello():
    return {"message": "hi"}


@router.get("/time")
def current_time():
    return {"time": get_current_time()}


@router.post("/add")
def add(req: AddRequest):
    return {"result": add_numbers(req.num1, req.num2)}


@router.get("/models")
def list_models():
    return {"models": MODELS, "default": MODELS[0]}


@router.post("/sessions")
def create_sessions(req: SessionRequest | None = None):
    model = (req.model if req else None) or MODELS[0]
    if model not in MODELS:
        raise HTTPException(status_code=400, detail="Unknown model. GET /models lists the ones this server allows.")
    with SESSIONS_LOCK:                             # quick: only the dictionary changes here
        expired = expire_idle_sessions()
        if len(SESSIONS) >= MAX_SESSIONS:
            raise HTTPException(status_code=429, detail=f"Too many requests. Session limit ({MAX_SESSIONS}) reached. Delete a session first, then retry.")
        session_id = uuid.uuid4().hex[:8]
        sandbox = Sandbox(session_id=session_id, owner="server")
        session = {
            "message": [{"role": "system", "content": SYSTEM_PROMPT}],
            "sandbox": sandbox,
            "tools": make_tools(sandbox),
            "model": model,
            "last_used": time.monotonic(),
            "lock": threading.Lock(),
            "pending": None,
            "turn": None,                           # the message being answered, or the last one that was
        }
        session["lock"].acquire()                   # busy until the container is ready
        SESSIONS[session_id] = session              # takes its place, so the limit still counts it

    try:                                            # slow: nobody else waits for this
        for old in expired:
            old.discard()
        sandbox.start()
    except (OSError, subprocess.CalledProcessError):
        with SESSIONS_LOCK:
            del SESSIONS[session_id]
        sandbox.discard()
        raise HTTPException(status_code=503, detail="The sandbox couldn't start. Check that Docker is running on the server.")
    finally:
        session["lock"].release()
    return {"session_id": session_id, "model": model}


@router.delete("/sessions/{session_id}")
def delete_session(session_id: str):
    with SESSIONS_LOCK:
        if session_id not in SESSIONS:
            raise HTTPException(status_code=404, detail="Session Not Found")

        session = SESSIONS.pop(session_id)         # removes it and gives it to us
    session["sandbox"].discard()
    pending = session["pending"]
    if pending:
        pending["event"].set()                     # stop waiting: nobody can answer any more
    return {"deleted": session_id}

@router.post("/sessions/{session_id}/files")
def upload_file(session_id: str, req: FileRequest):
    with SESSIONS_LOCK:
        if session_id not in SESSIONS:
            raise HTTPException(status_code=404, detail="Session Not Found")
        session = SESSIONS[session_id]
        session["last_used"] = time.monotonic()

    if len(req.content) > MAX_FILE_SIZE:                             # the size limit
        raise HTTPException(status_code=413, detail=f"That file is too big. The limit is {MAX_FILE_SIZE} characters.")
    if not session["lock"].acquire(blocking=False):
        raise HTTPException(status_code=409, detail="The agent is still working. Wait for it to finish, then upload again.")
    try:
        workspace = session["sandbox"].workspace
        count = sum(1 for file in workspace.rglob("*") if file.is_file())
        if count >= MAX_FILES and not safe_path(workspace, req.path).is_file():      # the file limit
            raise HTTPException(status_code=409, detail=f"This session already has {MAX_FILES} files, which is the limit.")
        write_text(workspace, req.path, req.content)               # the file's text
    except (ValueError, OSError):
        raise HTTPException(status_code=400, detail="That file name can't be used.")
    finally:
        session["lock"].release()
    return {"uploaded": req.path}


@router.get("/sessions/{session_id}/files")
def list_session_files(session_id: str):
    workspace = find_session(session_id)["sandbox"].workspace
    base = workspace.resolve()
    names = []
    for file in sorted(workspace.rglob("*")):
        if "__pycache__" in file.parts or not file.is_file():
            continue
        if file.resolve().is_relative_to(base):                    # leave out links that point somewhere else
            names.append(file.relative_to(workspace).as_posix())
    return {"files": names[:MAX_LISTED], "more": max(0, len(names) - MAX_LISTED)}


@router.get("/sessions/{session_id}/files/{path:path}")
def download_file(session_id: str, path: str):
    session = find_session(session_id)
    session["last_used"] = time.monotonic()
    try:
        file = safe_path(session["sandbox"].workspace, path)
        found = file.is_file()
    except (ValueError, OSError):
        found = False
    if not found:
        raise HTTPException(status_code=404, detail="That file isn't in this session.")
    # Always saved, never opened: a page the agent wrote must not run with this site's rights
    return FileResponse(file, media_type="application/octet-stream", filename=Path(path).name, headers={"X-Content-Type-Options": "nosniff"})


def look_at(workspace, path):
    """Return whether this file exists, and its text. The text is None if it's too big or isn't text."""
    try:
        file = safe_path(workspace, path)
        if not file.is_file():
            return False, None
    except (OSError, ValueError, TypeError):
        return False, None
    try:
        return True, read_text(workspace, path) if file.stat().st_size <= 4 * MAX_FILE_SIZE else None
    except (OSError, ValueError):
        return True, None


def request_details(workspace, name, args) -> dict:
    """What a person needs to see besides the arguments: the text a write replaces, or the lines around an edit."""
    if not isinstance(args, dict):
        return {}
    if name == "write_file":
        exists, text = look_at(workspace, args.get("path"))
        return {"exists": exists, "current": text}
    if name == "edit_file":
        text = look_at(workspace, args.get("path"))[1]
        old, new = args.get("old"), args.get("new")
        if not text or not isinstance(old, str) or not isinstance(new, str) or not old or text.count(old) != 1:
            return {}                                              # the edit will fail, and say why
        start = text.index(old)
        lines, changed = text.split("\n"), text.replace(old, new).split("\n")
        first = max(0, text.count("\n", 0, start) - CONTEXT_LINES)
        end = min(len(lines), text.count("\n", 0, start + len(old)) + 1 + CONTEXT_LINES)
        return {
            "line": first + 1,
            "was": "\n".join(lines[first:end]),
            "now": "\n".join(changed[first:end + len(changed) - len(lines)]),
        }
    return {}


def wait_for_answer(pending):
    """Wait until someone answers or the time runs out. /extend can move the deadline meanwhile."""
    while True:
        left = pending["deadline"] - time.monotonic()
        if left <= 0 or pending["event"].wait(timeout=left):
            break
    pending["event"].set()                       # from here on, an answer comes too late


def until_stopped(func, turn):
    """Wrap a tool so that it doesn't start once the user pressed Stop."""
    @functools.wraps(func)
    def wrapper(**args):
        if turn["stop"]:
            raise Stopped(NOT_RUN)
        return func(**args)
    return wrapper


def close_stopped_turn(messages) -> str:
    """End a stopped turn in a way the model can carry on from: every tool call needs an answer."""
    answered = {message.get("tool_call_id") for message in messages}
    last = next((message for message in reversed(messages) if message["role"] == "assistant"), {})
    for call in last.get("tool_calls") or []:
        if call["id"] not in answered:
            messages.append({"role": "tool", "content": NOT_RUN, "tool_call_id": call["id"]})
    messages.append({"role": "assistant", "content": STOPPED})
    return STOPPED


def run_fix(session, task, approve, on_tool) -> str:
    """Handle a /fix message, and add it to the conversation so the agent can talk about it later."""
    workspace = session["sandbox"].workspace
    if not commands_for_tests(workspace):                         # is there a test file?
        return "There are no tests in this workspace. /fix needs at least one test file, like test_cart.py or cart.test.js, to know when the bug is fixed."
    reply = fix(task, session["sandbox"], approve, on_tool, model=session["model"])
    session["message"].append({"role": "user", "content": f"/fix {task}"})
    session["message"].append({"role": "assistant", "content": reply})
    return reply

@router.post("/sessions/{session_id}/messages")
def send_message(session_id: str, req: MessageRequest):
    with SESSIONS_LOCK:
        if session_id not in SESSIONS:
            raise HTTPException(status_code=404, detail="Session Not Found")
        session = SESSIONS[session_id]
        session["last_used"] = time.monotonic()

    turn = {
        "id": req.id or uuid.uuid4().hex,
        "tool_calls": [],                                           # the steps so far
        "reply": None,
        "stop": False,                                              # the user pressed Stop
        "stopped": False,                                           # and that ended the turn
        "done": False,
    }

    def web_approve(name, args) -> bool:
        pending = {
            "id": uuid.uuid4().hex,
            "name": name,
            "args": args,
            "details": request_details(session["sandbox"].workspace, name, args),
            "event": threading.Event(),
            "allow": False,
            "deadline": time.monotonic() + APPROVAL_TIMEOUT,
            "extends": 0,
        }
        session["pending"] = pending
        if not turn["stop"]:                                        # checked after it can be seen, so a Stop can't slip between
            wait_for_answer(pending)
        session["pending"] = None
        return pending["allow"]

    def web_log(name, args, result):
        if session["sandbox"].discarded:
            raise SandboxGone("This session was deleted.")
        if turn["stop"] and result == DENIED:
            result = NOT_RUN                                        # nobody said no to this one
        turn["tool_calls"].append({"name": name, "args": args, "result": str(result)[:500]})
        if turn["stop"]:
            raise Stopped(NOT_RUN)

    if not session["lock"].acquire(blocking=False):
        raise HTTPException(status_code=409, detail="This session is still answering a previous message. Wait for it to finish, then try again.")
    session["turn"] = turn
    messages = session["message"]
    command, _, task = req.text.strip().partition(" ")
    task = task.strip() or DEFAULT_TASK
    try:
        if command == "/fix":
            turn["reply"] = run_fix(session, task, web_approve, web_log)
        else:
            tools = {name: until_stopped(func, turn) for name, func in session["tools"].items()}
            turn["reply"] = agent_turn(messages, req.text, tools, web_approve, web_log, model=session["model"])
    except Stopped:
        if command == "/fix":                                       # it keeps its own list, so this one has nothing yet
            messages.append({"role": "user", "content": f"/fix {task}"})
        turn["reply"] = close_stopped_turn(messages)
        turn["stopped"] = True
    except SandboxGone:
        raise HTTPException(status_code=404, detail="Session Not Found")
    finally:
        session["last_used"] = time.monotonic()
        session["lock"].release()
        turn["done"] = True                                         # last, so whoever reads it can send the next message

    return {"reply": turn["reply"], "tool_calls": turn["tool_calls"], "stopped": turn["stopped"]}


@router.post("/sessions/{session_id}/stop")
def stop_agent(session_id: str):
    session = find_session(session_id)
    turn = session["turn"]
    if turn is None or turn["done"]:
        raise HTTPException(status_code=409, detail="The agent isn't working on anything.")
    turn["stop"] = True                                             # first, so the agent can't ask for anything new
    pending = session["pending"]
    if pending:
        pending["event"].set()                                      # a request that waits counts as a no
    return {"stopping": True}


@router.get("/sessions/{session_id}/pending")
def get_pending(session_id: str, seen: int = 0):
    """What waits for an answer, and how far the turn has come. seen: how many of its steps the caller has."""
    session = find_session(session_id)
    pending, turn = session["pending"], session["turn"]
    if pending:
        pending = {
            "id": pending["id"],
            "name": pending["name"],
            "args": pending["args"],
            "details": pending["details"],
            "left": max(0, pending["deadline"] - time.monotonic()),
            "can_extend": pending["extends"] < MAX_EXTENDS,
        }
    if turn:
        done = turn["done"]                                         # read first: after this, nothing else in it changes
        turn = {
            "id": turn["id"],
            "done": done,
            "stopped": turn["stopped"],
            "reply": turn["reply"] if done else None,
            "tool_calls": turn["tool_calls"][max(0, seen):],
        }
    return {"pending": pending, "turn": turn}


@router.post("/sessions/{session_id}/extend")
def extend(session_id: str, req: ExtendRequest):
    pending = find_session(session_id)["pending"]
    if pending is None or pending["id"] != req.id or pending["event"].is_set():
        raise HTTPException(status_code=409, detail="That request is no longer waiting for an answer.")
    if pending["extends"] >= MAX_EXTENDS:
        raise HTTPException(status_code=409, detail="This request can't wait any longer. Answer it before the time runs out.")
    pending["extends"] += 1
    pending["deadline"] = time.monotonic() + APPROVAL_TIMEOUT
    return {"left": APPROVAL_TIMEOUT}


@router.post("/sessions/{session_id}/approve")
def approve(session_id: str, req: ApproveRequest):
    with SESSIONS_LOCK:
        if session_id not in SESSIONS:
            raise HTTPException(status_code=404, detail="Session Not Found")
        pending = SESSIONS[session_id]["pending"]

    if pending is None or pending["id"] != req.id or pending["event"].is_set():
        raise HTTPException(status_code=409, detail="That request is no longer waiting for an answer.")
    pending["allow"] = req.allow
    pending["event"].set()  
    return {"approved": req.allow}

app.include_router(router)


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(HERE / "static" / "index.html")