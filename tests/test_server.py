import pytest
from fastapi.testclient import TestClient
import server
from agent import run_tool
from tools import make_tools
import threading
import time

class FakeSandbox:
    """Stands in for the Docker sandbox, so these tests don't need Docker."""
    def __init__(self, session_id, owner):
        self.workspace = None
        self.discarded = False

    def start(self):
        pass

    def discard(self):
        self.discarded = True

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(server, "API_KEY", "test-key")
    monkeypatch.setattr(server, "MODELS", ["model-a", "model-b"])
    monkeypatch.setattr(server, "Sandbox", FakeSandbox)
    monkeypatch.setattr(server, "SESSIONS", {})
    return TestClient(server.app, headers={"X-API-Key": "test-key"})


def test_models_need_a_key(client):
    assert client.get("/models", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/models").json() == {"models": ["model-a", "model-b"], "default": "model-a"}


def test_session_uses_the_default_model(client):
    assert client.post("/sessions").json()["model"] == "model-a"


def test_unknown_model_is_refused(client):
    assert client.post("/sessions", json={"model": "expensive-model"}).status_code == 400
    assert server.SESSIONS == {}


def test_messages_use_the_sessions_model(client, monkeypatch):
    used = []

    def fake_turn(messages, text, tools, approve, on_tool, model=None):
        used.append(model)
        return "ok"

    monkeypatch.setattr(server, "agent_turn", fake_turn)
    for model in ["model-a", "model-b"]:
        session_id = client.post("/sessions", json={"model": model}).json()["session_id"]
        client.post(f"/sessions/{session_id}/messages", json={"text": "hi"})
    assert used == ["model-a", "model-b"]

def start_session(client, workspace):
    session_id = client.post("/sessions").json()["session_id"]
    server.SESSIONS[session_id]["sandbox"].workspace = workspace
    return session_id


def test_fix_uses_the_coder(client, monkeypatch, tmp_path):
    (tmp_path / "test_cart.py").write_text("")
    tasks = []

    def fake_fix(task, sandbox, approve, on_tool, model=None):
        tasks.append(task)
        return "Fixed."

    monkeypatch.setattr(server, "fix", fake_fix)
    session_id = start_session(client, tmp_path)
    reply = client.post(f"/sessions/{session_id}/messages", json={"text": "/fix the total is wrong"}).json()["reply"]
    assert reply == "Fixed."
    assert tasks == ["the total is wrong"]
    assert server.SESSIONS[session_id]["message"][-1]["content"] == "Fixed."


def test_fix_needs_a_test_file(client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "fix", None)          # calling it would crash
    session_id = start_session(client, tmp_path)
    reply = client.post(f"/sessions/{session_id}/messages", json={"text": "/fix"}).json()["reply"]
    assert "no tests" in reply


def test_a_working_session_is_not_expired(client, monkeypatch):
    monkeypatch.setattr(server, "SESSION_IDLE_TIMEOUT", -1)       # everything counts as idle
    busy = client.post("/sessions").json()["session_id"]
    server.SESSIONS[busy]["lock"].acquire()
    server.expire_idle_sessions()
    assert busy in server.SESSIONS
    server.SESSIONS[busy]["lock"].release()
    server.expire_idle_sessions()
    assert busy not in server.SESSIONS

def upload(client, session_id, path="cart.py", content="x = 1"):
    return client.post(f"/sessions/{session_id}/files", json={"path": path, "content": content}).status_code


def test_upload_saves_a_file(client, tmp_path):
    session_id = start_session(client, tmp_path)
    assert upload(client, session_id) == 200
    assert (tmp_path / "cart.py").read_text() == "x = 1"


def test_upload_stays_inside_the_workspace(client, tmp_path):
    workspace = tmp_path / "session"
    workspace.mkdir()
    session_id = start_session(client, workspace)
    assert upload(client, session_id, path="../outside.py") == 400
    assert not (tmp_path / "outside.py").exists()


def test_upload_limits(client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "MAX_FILE_SIZE", 5)
    monkeypatch.setattr(server, "MAX_FILES", 1)
    session_id = start_session(client, tmp_path)
    assert upload(client, session_id, content="x" * 6) == 413      # too big
    assert upload(client, session_id, path="a.py") == 200
    assert upload(client, session_id, path="b.py") == 409          # too many files
    assert upload(client, session_id, path="a.py") == 200          # replacing a file is fine


def test_no_uploads_while_the_agent_is_working(client, tmp_path):
    session_id = start_session(client, tmp_path)
    server.SESSIONS[session_id]["lock"].acquire()
    assert upload(client, session_id) == 409

def test_deleting_a_session_stops_the_agent(client, monkeypatch, tmp_path):
    steps = []

    def fake_turn(messages, text, tools, approve, on_tool, model=None):
        client.delete(f"/sessions/{session_id}")        # deleted while the agent is working
        steps.append("before")
        on_tool("read_file", {}, "")
        steps.append("after")

    monkeypatch.setattr(server, "agent_turn", fake_turn)
    session_id = start_session(client, tmp_path)
    assert client.post(f"/sessions/{session_id}/messages", json={"text": "hi"}).status_code == 404
    assert steps == ["before"]

def wait_for_request(client, session_id):
    """Ask the server what is waiting for approval until there is something."""
    for _ in range(100):
        pending = client.get(f"/sessions/{session_id}/pending").json()["pending"]
        if pending:
            return pending
        time.sleep(0.02)
    raise AssertionError("nothing asked for approval")


def test_a_late_yes_cannot_approve_the_next_request(client, monkeypatch, tmp_path):
    answers = []

    def fake_turn(messages, text, tools, approve, on_tool, model=None):
        monkeypatch.setattr(server, "APPROVAL_TIMEOUT", 0.3)
        answers.append(approve("run_python", {}))       # nobody answers this one in time
        monkeypatch.setattr(server, "APPROVAL_TIMEOUT", 5)
        answers.append(approve("write_file", {}))
        return "ok"

    monkeypatch.setattr(server, "agent_turn", fake_turn)
    session_id = start_session(client, tmp_path)
    path = f"/sessions/{session_id}"
    turn = threading.Thread(target=client.post, args=(path + "/messages",), kwargs={"json": {"text": "hi"}})
    turn.start()
    first = wait_for_request(client, session_id)
    time.sleep(0.5)                                     # the first request times out
    second = wait_for_request(client, session_id)

    assert client.post(path + "/approve", json={"id": first["id"], "allow": True}).status_code == 409
    assert client.post(path + "/approve", json={"id": second["id"], "allow": False}).status_code == 200
    turn.join()
    assert answers == [False, False]


def test_starting_a_session_does_not_block_others(client, monkeypatch, tmp_path):
    session_id = start_session(client, tmp_path)
    starting, carry_on = threading.Event(), threading.Event()

    def slow_start(self):
        starting.set()
        carry_on.wait(5)

    monkeypatch.setattr(FakeSandbox, "start", slow_start)
    other = threading.Thread(target=client.post, args=("/sessions",))
    other.start()
    starting.wait(5)                                    # the other session is starting now
    began = time.monotonic()
    client.get(f"/sessions/{session_id}/pending")
    waited = time.monotonic() - began
    carry_on.set()
    other.join()
    assert waited < 1


def test_a_failed_start_leaves_nothing_behind(client, monkeypatch):
    def no_docker(self):
        raise FileNotFoundError("docker")

    monkeypatch.setattr(FakeSandbox, "start", no_docker)
    before = len(server.SESSIONS)
    assert client.post("/sessions").status_code == 503
    assert len(server.SESSIONS) == before

def test_a_key_with_an_accent_is_just_wrong(client):
    assert client.get("/hello", headers={"X-API-Key": "é".encode()}).status_code == 401


def test_huge_requests_are_refused(client):
    assert client.post("/add", content=b"x" * 1_100_000).status_code == 413


def start_turn(client, session_id, text="hi", **more):
    """Send a message from another thread, as the page does. The dictionary holds the answer once join() returns."""
    answer = {}

    def post():
        response = client.post(f"/sessions/{session_id}/messages", json={"text": text, **more})
        answer.update(response.json(), status=response.status_code)

    turn = threading.Thread(target=post)
    turn.start()
    return turn, answer


def test_files_are_listed(client, tmp_path):
    session_id = start_session(client, tmp_path)
    (tmp_path / "__pycache__").mkdir()
    (tmp_path / "__pycache__" / "cart.pyc").write_bytes(b"x")
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "poem.txt").write_text("rain")
    upload(client, session_id)
    assert client.get(f"/sessions/{session_id}/files").json() == {"files": ["cart.py", "notes/poem.txt"], "more": 0}


def test_a_long_file_list_is_cut(client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "MAX_LISTED", 2)
    session_id = start_session(client, tmp_path)
    for name in ["a.txt", "b.txt", "c.txt"]:
        (tmp_path / name).write_text("x")
    assert client.get(f"/sessions/{session_id}/files").json() == {"files": ["a.txt", "b.txt"], "more": 1}


def test_a_file_is_downloaded_not_opened(client, tmp_path):
    session_id = start_session(client, tmp_path)
    (tmp_path / "notes").mkdir()
    (tmp_path / "notes" / "page.html").write_bytes(b"<script>alert(1)</script>\r\n")
    path = f"/sessions/{session_id}/files/notes/page.html"
    response = client.get(path)
    assert response.content == b"<script>alert(1)</script>\r\n"
    assert response.headers["content-disposition"] == 'attachment; filename="page.html"'
    assert response.headers["content-type"] == "application/octet-stream"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert client.get(path, headers={"X-API-Key": "wrong"}).status_code == 401


def test_downloads_stay_inside_the_session(client, tmp_path):
    workspace = tmp_path / "session"
    workspace.mkdir()
    (tmp_path / "secret.txt").write_text("secret")
    session_id = start_session(client, workspace)
    for path in ["..%2Fsecret.txt", "%2E%2E%2Fsecret.txt", str(tmp_path / "secret.txt").replace("\\", "%5C"), "missing.txt", "%00", ""]:
        response = client.get(f"/sessions/{session_id}/files/{path}")
        assert "secret" not in response.text
        assert path == "" or response.status_code == 404


def test_a_link_out_of_the_session_is_left_out(client, tmp_path):
    workspace, private = tmp_path / "session", tmp_path / "private"
    workspace.mkdir()
    private.mkdir()
    (private / "secret.txt").write_text("secret")
    try:
        (workspace / "link").symlink_to(private, target_is_directory=True)
    except OSError:                                                     # Windows allows only this kind without extra rights
        import _winapi
        _winapi.CreateJunction(str(private), str(workspace / "link"))
    assert (workspace / "link" / "secret.txt").read_text() == "secret"
    session_id = start_session(client, workspace)
    assert client.get(f"/sessions/{session_id}/files").json()["files"] == []
    assert client.get(f"/sessions/{session_id}/files/link/secret.txt").status_code == 404


def test_steps_can_be_read_while_the_agent_works(client, monkeypatch, tmp_path):
    first_step, carry_on = threading.Event(), threading.Event()

    def fake_turn(messages, text, tools, approve, on_tool, model=None):
        on_tool("list_files", {}, "cart.py")
        on_tool("read_file", {"path": "cart.py"}, "x = 1")
        first_step.set()
        carry_on.wait(5)
        return "Done."

    monkeypatch.setattr(server, "agent_turn", fake_turn)
    session_id = start_session(client, tmp_path)
    path = f"/sessions/{session_id}/pending"
    assert client.get(path).json() == {"pending": None, "turn": None}

    turn, answer = start_turn(client, session_id, id="turn-1")
    first_step.wait(5)
    now = client.get(path).json()["turn"]
    later = client.get(path, params={"seen": 1}).json()["turn"]          # only the steps the page hasn't got yet
    carry_on.set()
    turn.join()

    assert (now["id"], now["done"], now["reply"]) == ("turn-1", False, None)
    assert [call["name"] for call in now["tool_calls"]] == ["list_files", "read_file"]
    assert [call["name"] for call in later["tool_calls"]] == ["read_file"]
    assert (answer["reply"], len(answer["tool_calls"]), answer["stopped"]) == ("Done.", 2, False)


def test_the_last_reply_can_be_read_again(client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "agent_turn", lambda *args, **more: "It is 330 metres tall.")
    session_id = start_session(client, tmp_path)
    client.post(f"/sessions/{session_id}/messages", json={"text": "hi", "id": "turn-1"})
    turn = client.get(f"/sessions/{session_id}/pending").json()["turn"]
    assert turn == {"id": "turn-1", "done": True, "stopped": False, "reply": "It is 330 metres tall.", "tool_calls": []}


def test_a_crashed_turn_is_over_too(client, monkeypatch, tmp_path):
    def broken_turn(*args, **more):
        raise RuntimeError("broken")

    monkeypatch.setattr(server, "agent_turn", broken_turn)
    session_id = start_session(client, tmp_path)
    with pytest.raises(RuntimeError):
        client.post(f"/sessions/{session_id}/messages", json={"text": "hi", "id": "turn-1"})
    turn = client.get(f"/sessions/{session_id}/pending").json()["turn"]
    assert (turn["done"], turn["reply"]) == (True, None)


def test_stop_ends_the_turn_at_the_next_step(client, monkeypatch, tmp_path):
    working, carry_on = threading.Event(), threading.Event()
    steps = []

    def fake_turn(messages, text, tools, approve, on_tool, model=None):
        messages.append({"role": "user", "content": text})
        messages.append({"role": "assistant", "tool_calls": [{"id": "a"}, {"id": "b"}]})
        working.set()
        carry_on.wait(5)
        messages.append({"role": "tool", "content": "cart.py", "tool_call_id": "a"})
        on_tool("list_files", {}, "cart.py")
        steps.append("after")

    monkeypatch.setattr(server, "agent_turn", fake_turn)
    session_id = start_session(client, tmp_path)
    turn, answer = start_turn(client, session_id)
    working.wait(5)
    assert client.post(f"/sessions/{session_id}/stop").status_code == 200
    carry_on.set()
    turn.join()

    assert steps == []
    assert (answer["status"], answer["stopped"], len(answer["tool_calls"])) == (200, True, 1)
    messages = server.SESSIONS[session_id]["message"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "tool", "tool", "assistant"]
    assert messages[4]["tool_call_id"] == "b"                           # every tool call has its answer
    assert client.post(f"/sessions/{session_id}/stop").status_code == 409   # nothing is running any more


def test_stop_also_answers_a_waiting_request(client, monkeypatch, tmp_path):
    def fake_turn(messages, text, tools, approve, on_tool, model=None):
        messages.append({"role": "user", "content": text})
        while True:                                                     # it would ask for ever
            allowed = approve("run_python", {"code": "1"})
            on_tool("run_python", {"code": "1"}, "ran" if allowed else server.DENIED)

    monkeypatch.setattr(server, "agent_turn", fake_turn)
    session_id = start_session(client, tmp_path)
    turn, answer = start_turn(client, session_id)
    waiting = wait_for_request(client, session_id)
    client.post(f"/sessions/{session_id}/stop")
    turn.join(5)

    assert not turn.is_alive()
    assert answer["tool_calls"] == [{"name": "run_python", "args": {"code": "1"}, "result": server.NOT_RUN}]
    assert client.post(f"/sessions/{session_id}/approve", json={"id": waiting["id"], "allow": True}).status_code == 409


def test_no_tool_starts_after_stop(client, monkeypatch, tmp_path):
    (tmp_path / "list.txt").write_text("milk\n")
    said = []

    def fake_turn(messages, text, tools, approve, on_tool, model=None):
        client.post(f"/sessions/{session_id}/stop")
        said.append(run_tool("append_file", {"path": "list.txt", "content": "eggs"}, tools, approve))
        on_tool("append_file", {}, said[0])

    monkeypatch.setattr(server, "agent_turn", fake_turn)
    session_id = start_session(client, tmp_path)
    server.SESSIONS[session_id]["tools"] = make_tools(server.SESSIONS[session_id]["sandbox"])
    client.post(f"/sessions/{session_id}/messages", json={"text": "hi"})
    assert (tmp_path / "list.txt").read_text() == "milk\n"
    assert server.NOT_RUN in said[0]


def test_stopping_a_fix_is_remembered(client, monkeypatch, tmp_path):
    (tmp_path / "test_cart.py").write_text("")

    def fake_fix(task, sandbox, approve, on_tool, model=None):
        client.post(f"/sessions/{session_id}/stop")
        on_tool("run_tests", {}, "1 failed")

    monkeypatch.setattr(server, "fix", fake_fix)
    session_id = start_session(client, tmp_path)
    assert client.post(f"/sessions/{session_id}/messages", json={"text": "/fix"}).json()["stopped"] is True
    assert [m["role"] for m in server.SESSIONS[session_id]["message"]] == ["system", "user", "assistant"]


def ask_once(monkeypatch, name, args, answers):
    """Make the agent ask for one tool, and keep what it was told."""
    def fake_turn(messages, text, tools, approve, on_tool, model=None):
        answers.append(approve(name, args))
        return "ok"

    monkeypatch.setattr(server, "agent_turn", fake_turn)


def test_more_time_to_answer(client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "APPROVAL_TIMEOUT", 1)
    answers = []
    ask_once(monkeypatch, "run_python", {}, answers)
    session_id = start_session(client, tmp_path)
    turn, _ = start_turn(client, session_id)
    request = wait_for_request(client, session_id)
    assert 0 < request["left"] <= 1 and request["can_extend"]

    path = f"/sessions/{session_id}"
    assert client.post(path + "/extend", json={"id": "another"}).status_code == 409
    time.sleep(0.6)
    assert client.post(path + "/extend", json={"id": request["id"]}).json() == {"left": 1}
    time.sleep(0.6)                                                     # past the first deadline, before the second
    assert client.post(path + "/approve", json={"id": request["id"], "allow": True}).status_code == 200
    turn.join()
    assert answers == [True]


def test_more_time_runs_out_too(client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "APPROVAL_TIMEOUT", 0.6)
    monkeypatch.setattr(server, "MAX_EXTENDS", 1)
    answers = []
    ask_once(monkeypatch, "run_python", {}, answers)
    session_id = start_session(client, tmp_path)
    turn, _ = start_turn(client, session_id)
    request = wait_for_request(client, session_id)
    path = f"/sessions/{session_id}/extend"
    assert client.post(path, json={"id": request["id"]}).status_code == 200
    assert wait_for_request(client, session_id)["can_extend"] is False
    assert client.post(path, json={"id": request["id"]}).status_code == 409
    turn.join(5)
    assert answers == [False]


def details_of(client, monkeypatch, workspace, name, args):
    """What the page is told about a request, besides its arguments."""
    ask_once(monkeypatch, name, args, [])
    session_id = start_session(client, workspace)
    turn, _ = start_turn(client, session_id)
    details = wait_for_request(client, session_id)["details"]
    client.post(f"/sessions/{session_id}/stop")
    turn.join()
    client.delete(f"/sessions/{session_id}")
    return details


def test_a_write_shows_what_it_replaces(client, monkeypatch, tmp_path):
    workspace = tmp_path / "session"
    workspace.mkdir()
    (workspace / "poem.txt").write_text("rain\n")
    (workspace / "photo.png").write_bytes(b"\xff\xd8\xff")
    (tmp_path / "secret.txt").write_text("secret")

    def details(path):
        return details_of(client, monkeypatch, workspace, "write_file", {"path": path, "content": "sun\n"})

    assert details("poem.txt") == {"exists": True, "current": "rain\n"}
    assert details("photo.png") == {"exists": True, "current": None}    # not text
    assert details("new.txt") == {"exists": False, "current": None}
    assert details("../secret.txt") == {"exists": False, "current": None}
    assert details(None) == {"exists": False, "current": None}


def test_an_edit_shows_whole_lines_around_the_change(client, monkeypatch, tmp_path):
    (tmp_path / "cart.py").write_text("one\ntwo\nthree\nfour = 4 - x\nfive\nsix\nseven\n")

    def details(old, new, path="cart.py"):
        return details_of(client, monkeypatch, tmp_path, "edit_file", {"path": path, "old": old, "new": new})

    assert details("4 - x", "4 * x\nmore") == {
        "line": 2,
        "was": "two\nthree\nfour = 4 - x\nfive\nsix",
        "now": "two\nthree\nfour = 4 * x\nmore\nfive\nsix",
    }
    assert details("one", "1") == {"line": 1, "was": "one\ntwo\nthree", "now": "1\ntwo\nthree"}
    assert details("nine", "9") == {}                                   # not in the file
    assert details("e", "E") == {}                                      # in it more than once
    assert details("one", "1", path="missing.py") == {}


def test_new_routes_need_a_key_and_a_session(client, tmp_path):
    session_id = start_session(client, tmp_path)
    routes = [("get", "/files", None), ("get", "/files/a.txt", None), ("post", "/stop", None), ("post", "/extend", {"id": "x"})]
    for method, path, body in routes:
        assert client.request(method, f"/sessions/{session_id}{path}", json=body, headers={"X-API-Key": "wrong"}).status_code == 401
        assert client.request(method, f"/sessions/unknown{path}", json=body).status_code == 404


def test_fix_accepts_javascript_tests(client, monkeypatch, tmp_path):
    monkeypatch.setattr(server, "fix", lambda *args, **more: "Fixed.")
    session_id = start_session(client, tmp_path)
    (tmp_path / "cart.js").write_text("")
    message = {"text": "/fix"}
    assert "no tests" in client.post(f"/sessions/{session_id}/messages", json=message).json()["reply"]
    (tmp_path / "cart.test.js").write_text("")
    assert client.post(f"/sessions/{session_id}/messages", json=message).json()["reply"] == "Fixed."
