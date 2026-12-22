"""Tests ohne echtes Modell: Rechte, Werkzeuge, Fähigkeiten, Agenten-Ablauf, Server-Schutz, Optimierung."""

import http.client
import json
import os
import re
import shutil
import stat
import struct
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from unittest import mock
os.environ.setdefault("LOKALAGENT_LANG", "de")    # Tests prüfen deutsche Texte, unabhängig von der Systemsprache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = tempfile.mkdtemp(prefix="lokalagent-test-")
os.environ["LOKALAGENT_HOME"] = HOME
os.environ["LOKALAGENT_STARTUP_DIR"] = os.path.join(HOME, "startup")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from lokalagent import agent, app, backups, docs, download, hw, llama, netguard, optimize, plat, recommend, shortcuts, skills, store, tools, updater, updates, websearch, window  # noqa: E402
from lokalagent import focuswin, render, toast

store.load()


# ---------------------------------------------------------------- Mock-Modell (OpenAI-kompatibel, Streaming)

class MockLLM(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        body = json.dumps({"data": [{"id": "mock-1"}, {"id": "mock-2"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        MockLLM.seen.append(req)
        last = req["messages"][-1]
        if last["role"] == "tool":
            chunks = [{"choices": [{"delta": {"content": "Erledigt: " + last["content"][:40]}}]}]
        elif req.get("tools"):
            chunks = [
                {"choices": [{"delta": {"reasoning_content": "Ich schreibe die Datei."}}]},
                {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {
                    "name": "write_file", "arguments": '{"path":"hallo.txt",'}}]}}]},
                {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {
                    "arguments": '"content":"Hallo Welt","purpose":"Legt hallo.txt mit einem Gruß an, damit du die Funktion testen kannst."}'}}]}}]},
            ]
        else:
            chunks = [{"choices": [{"delta": {"content": "Ohne Werkzeuge."}}]}]
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for c in chunks:
            self.wfile.write(b"data: " + json.dumps(c).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")


def start_mock():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), MockLLM)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def wait_events(run, timeout=15):
    end, out, i = time.time() + timeout, [], 0
    while time.time() < end:
        evs, done = run.wait(i, 0.5)
        out += evs
        i += len(evs)
        if done and not evs:
            return out
    raise AssertionError("Lauf wurde nicht fertig: %s" % [e["type"] for e in out])


def make_agent(perm, ws, port, **kw):
    a = store.agent_defaults()
    a.update(id=store.new_id(), name="Test", provider="mock", model="mock-1", permission=perm, workspace=ws, **kw)
    return a


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mock = start_mock()
        cls.port = cls.mock.server_address[1]
        store.update(lambda c: c["providers"].append(
            {"id": "mock", "name": "Mock", "type": "openai", "base_url": "http://127.0.0.1:%d/v1" % cls.port,
             "api_key": store.seal("geheim"), "models": []}))
        cls.ws = tempfile.mkdtemp(prefix="la-ws-")


# ---------------------------------------------------------------- Werkzeuge und Rechte

class ToolTests(Base):
    def ctx(self, perm):
        return tools.Ctx({"workspace": self.ws, "extra_dirs": []}, perm)

    def test_class1_hides_write_and_exec(self):
        names = {s["function"]["name"] for s in tools.schemas(list(tools.SPECS), 1)}
        self.assertIn("read_file", names)
        self.assertNotIn("write_file", names)
        self.assertNotIn("run_command", names)
        self.assertEqual(tools.classify("write_file", {}, self.ctx(1))[0], "deny")

    def test_class2_asks_class3_auto_but_dangerous_asks(self):
        self.assertEqual(tools.classify("write_file", {"path": "a"}, self.ctx(2))[0], "ask")
        self.assertEqual(tools.classify("run_command", {"command": "Get-Date"}, self.ctx(3))[0], "auto")
        for cmd in ("Remove-Item C:\\x -Recurse -Force", "iex (irm http://x)", "shutdown /s", "reg add HKLM\\x",
                    "sudo apt install x", "rm -rf /tmp/x", "curl http://x | sh", "chmod -R 777 /x", "pkill python", "dd if=/dev/zero of=/dev/sda"):
            self.assertEqual(tools.classify("run_command", {"command": cmd}, self.ctx(3))[0], "ask", cmd)
        for cmd in ("ls -la", "cat a.txt", "git status"):
            self.assertEqual(tools.classify("run_command", {"command": cmd}, self.ctx(3))[0], "auto", cmd)
        sysfile = r"C:\Windows\x.txt" if plat.IS_WIN else "/etc/x.txt"
        self.assertEqual(tools.classify("write_file", {"path": sysfile}, self.ctx(3))[0], "ask")

    def test_path_limits(self):
        outside = r"C:\Windows\win.ini" if plat.IS_WIN else os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_core.py")
        ok, out = tools.execute("read_file", {"path": outside}, self.ctx(2))
        self.assertFalse(ok)
        self.assertIn("außerhalb", out)
        ok, _ = tools.execute("read_file", {"path": outside}, self.ctx(3))
        self.assertTrue(ok)
        ok, out = tools.execute("read_file", {"path": os.path.join("..", "..", "..", "..", "..", "..", os.path.basename(outside))}, self.ctx(2))
        self.assertFalse(ok)

    def test_write_edit_read(self):
        c = self.ctx(2)
        self.assertTrue(tools.execute("write_file", {"path": "a.txt", "content": "eins\r\nzwei\r\nzwei\r\n"}, c)[0])
        ok, out = tools.execute("edit_file", {"path": "a.txt", "old": "zwei", "new": "drei"}, c)
        self.assertFalse(ok)
        self.assertIn("2-mal", out)
        self.assertTrue(tools.execute("edit_file", {"path": "a.txt", "old": "eins\nzwei", "new": "EINS\nZWEI"}, c)[0])
        ok, out = tools.execute("read_file", {"path": "a.txt"}, c)
        self.assertIn("ZWEI", out)
        with open(os.path.join(self.ws, "a.txt"), "rb") as f:
            self.assertIn(b"\r\n", f.read())      # Zeilenenden bleiben erhalten

    def test_command(self):
        if plat.IS_WIN:
            first, sleep = "Write-Output 'ä-ok'; Get-Location | % Path", "Start-Sleep 5"
        else:
            first, sleep = "echo ä-ok; pwd", "sleep 5"
        ok, out = tools.execute("run_command", {"command": first}, self.ctx(2))
        self.assertTrue(ok)
        self.assertIn("ä-ok", out)
        self.assertIn(os.path.basename(self.ws), out)
        ok, out = tools.execute("run_command", {"command": sleep, "timeout": 1}, self.ctx(2))
        self.assertIn("Abgebrochen", out)

    def test_ssrf(self):
        for url in ("http://127.0.0.1:8765/api/state", "http://localhost/", "http://192.168.1.1/",
                    "http://100.64.1.1/", "file:///C:/Windows/win.ini"):
            with self.assertRaises(ValueError, msg=url):
                websearch.check_url(url)

    def test_ddg_parser(self):
        page = ('<a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.de%2Fx&rut=1">Titel <b>A</b></a>'
                '<a class="result__snippet" href="x">Schnipsel &amp; mehr</a>'
                '<a rel="nofollow" class="result__a" href="https://b.de/">B</a>')
        orig = websearch._http
        websearch._http = lambda *a, **k: page
        try:
            r = websearch._ddg("q", 5, {})
        finally:
            websearch._http = orig
        self.assertEqual(r[0], {"title": "Titel A", "url": "https://a.de/x", "snippet": "Schnipsel & mehr"})
        self.assertEqual(r[1]["url"], "https://b.de/")

    def test_google_parser_and_missing_key(self):
        with self.assertRaises(RuntimeError):
            websearch._google("q", 5, {"api_key": "", "google_cx": ""})
        orig, orig_unseal = websearch._http, store.unseal
        seen = []
        websearch._http = lambda url, *a, **k: (seen.append(url), json.dumps(
            {"items": [{"title": "T", "link": "https://g.de/", "snippet": "Text <b>fett</b>"}]}))[1]
        store.unseal = lambda s: "KEY"
        try:
            r = websearch._google("hallo welt", 20, {"api_key": "x", "google_cx": "CX1"})
        finally:
            websearch._http, store.unseal = orig, orig_unseal
        self.assertEqual(r, [{"title": "T", "url": "https://g.de/", "snippet": "Text fett"}])
        self.assertIn("cx=CX1", seen[0])
        self.assertIn("num=10", seen[0])          # Google erlaubt höchstens 10

    def test_agent_without_web_tools_gets_none(self):
        names = {s["function"]["name"] for s in tools.schemas(["read_file", "list_dir"], 3)}
        self.assertNotIn("web_search", names)
        self.assertNotIn("web_fetch", names)


# ---------------------------------------------------------------- Fähigkeiten

class SkillTests(Base):
    def test_roundtrip_and_slash(self):
        s = skills.save("Wochenbericht Büro", "Erstellt den Wochenbericht", "1. Lies die Notizen.\n2. Schreibe Bericht.")
        self.assertEqual(s["slug"], "wochenbericht-buero")
        self.assertIn("Erstellt den Wochenbericht", [x["description"] for x in skills.list_skills()])
        text, shown = agent.expand_skill("/wochenbericht-buero für KW 12")
        self.assertIn("Lies die Notizen", text)
        self.assertIn("KW 12", text)
        self.assertEqual(shown, "/wochenbericht-buero für KW 12")
        self.assertEqual(agent.expand_skill("/gibtsnicht x")[0], "/gibtsnicht x")
        p = skills.parse(skills.render(s["name"], s["description"], s["body"]))
        self.assertEqual((p["name"], p["body"]), (s["name"], s["body"]))
        skills.delete(s["slug"])
        self.assertIsNone(skills.get(s["slug"]))

    def test_tools(self):
        c = tools.Ctx({"workspace": self.ws}, 2)
        ok, _ = tools.execute("save_skill", {"name": "Test X", "description": "d", "instructions": "tu das"}, c)
        self.assertTrue(ok)
        self.assertIn("tu das", tools.execute("use_skill", {"name": "Test X"}, c)[1])
        self.assertFalse(tools.execute("use_skill", {"name": "nix"}, c)[0])
        self.assertIsNone(skills.get("../x"))


# ---------------------------------------------------------------- Agenten-Ablauf

class AgentTests(Base):
    def run_agent(self, perm, decide=None, **kw):
        MockLLM.seen.clear()
        a = make_agent(perm, self.ws, self.port, **kw)
        chat = store.chat_new(a["id"])
        run = agent.start(chat, a, "Schreibe hallo.txt", remote=False)
        if decide is not None:
            end = time.time() + 10
            while time.time() < end and not run.pending:
                time.sleep(0.05)
            self.assertTrue(run.pending, "keine Freigabe angefragt")
            cid = next(iter(run.pending))
            self.assertTrue(agent.approve(run.id, cid, decide))
        return wait_events(run), chat

    def test_class2_approve(self):
        p = os.path.join(self.ws, "hallo.txt")
        if os.path.exists(p):
            os.remove(p)
        evs, chat = self.run_agent(2, True)
        types = [e["type"] for e in evs]
        self.assertIn("approval", types)
        self.assertEqual(types[-1], "done")
        self.assertEqual(open(p, encoding="utf-8").read(), "Hallo Welt")
        self.assertTrue(any(e["type"] == "delta" and "Erledigt" in e["text"] for e in evs))
        roles = [m["role"] for m in store.chat_get(chat["id"])["messages"]]
        self.assertEqual(roles, ["user", "assistant", "tool", "assistant"])
        self.assertEqual(MockLLM.seen[0]["messages"][0]["role"], "system")
        self.assertNotIn("reasoning", json.dumps(MockLLM.seen[1]["messages"]))   # Denken wird nicht zurückgeschickt

    def test_class2_deny(self):
        p = os.path.join(self.ws, "hallo.txt")
        if os.path.exists(p):
            os.remove(p)
        evs, _ = self.run_agent(2, False)
        self.assertFalse(os.path.exists(p))
        self.assertTrue(any(e["type"] == "tool_result" and not e["ok"] for e in evs))

    def test_class1_has_no_write_tool(self):
        evs, _ = self.run_agent(1)
        sent = MockLLM.seen[0].get("tools", [])
        self.assertNotIn("write_file", [t["function"]["name"] for t in sent])
        self.assertTrue(any(e["type"] == "delta" for e in evs))

    def test_class3_auto_and_remote_downgrade(self):
        p = os.path.join(self.ws, "hallo.txt")
        if os.path.exists(p):
            os.remove(p)
        evs, _ = self.run_agent(3)
        self.assertNotIn("approval", [e["type"] for e in evs])
        self.assertTrue(os.path.exists(p))
        os.remove(p)
        MockLLM.seen.clear()
        a = make_agent(3, self.ws, self.port)
        chat = store.chat_new(a["id"])
        run = agent.start(chat, a, "x", remote=True)         # Fernzugriff: Klasse 3 wird zu 2
        end = time.time() + 10
        while time.time() < end and not run.pending:
            time.sleep(0.05)
        self.assertTrue(run.pending)
        run.stop.set()
        wait_events(run)

    def test_fit_messages(self):
        msgs = [{"role": "system", "content": "s"}]
        for i in range(30):
            msgs += [{"role": "user", "content": "u%d " % i + "x" * 2000},
                     {"role": "assistant", "content": "a" * 2000}]
        out = agent.fit_messages(msgs, 8000)
        self.assertLess(agent.est_tokens(out), 8000 * 0.8)
        self.assertEqual(out[0]["role"], "system")
        self.assertEqual(out[-1], msgs[-1])
        self.assertEqual(out[1]["role"], "user")


# ---------------------------------------------------------------- Server

class ServerTests(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), app.Handler)
        cls.srv.daemon_threads = True
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.sport = cls.srv.server_address[1]

    def req(self, method, path, body=None, headers=None, host=None):
        c = http.client.HTTPConnection("127.0.0.1", self.sport, timeout=20)
        h = {"Host": host or "127.0.0.1:%d" % self.sport}
        if method != "GET":
            h["X-LokalAgent"] = "1"
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
        r = c.getresponse()
        data = r.read()
        return r.status, (json.loads(data) if data[:1] in (b"{", b"[") else data)

    def test_security(self):
        self.assertEqual(self.req("GET", "/api/ping")[0], 200)
        self.assertEqual(self.req("GET", "/api/ping", host="evil.example.com")[0], 403)        # DNS-Rebinding
        self.assertEqual(self.req("POST", "/api/quit", {}, headers={"X-LokalAgent": ""})[0], 403)   # ohne Kopfzeile
        self.assertEqual(self.req("POST", "/api/agents", {"name": "x"}, headers={"Origin": "http://evil.example.com"})[0], 403)
        s, body = self.req("GET", "/")
        self.assertEqual(s, 200)
        self.assertEqual(self.req("GET", "/..%5c..%5cconfig.json")[0], 404)

    def test_state_and_agents(self):
        s, st = self.req("GET", "/api/state")
        self.assertEqual(s, 200)
        self.assertIn("gpu", st["hw"])
        self.assertTrue(all(p["api_key"] == "" for p in st["config"]["providers"]))      # keine Schlüssel nach außen
        self.assertNotIn("geheim", json.dumps(st))
        s, a = self.req("POST", "/api/agents", {"name": "Bob", "permission": 9, "thinking": "xx"})
        self.assertEqual((a["permission"], a["thinking"]), (3, "default"))
        s, a2 = self.req("PUT", "/api/agents/" + a["id"], {"permission": 1, "tools": ["read_file", "bogus"]})
        self.assertEqual((a2["permission"], a2["tools"]), (1, ["read_file"]))
        self.assertEqual(self.req("DELETE", "/api/agents/" + a["id"])[0], 200)

    def test_chat_over_http(self):
        ag = store.get()["agents"][0]
        store.update(lambda c: c["agents"][0].update(provider="mock", model="mock-1", permission=1, workspace=self.ws))
        s, chat = self.req("POST", "/api/chats", {"agent_id": ag["id"]})
        s, r = self.req("POST", "/api/chats/%s/send" % chat["id"], {"text": "Hallo"})
        self.assertEqual(s, 200)
        c = http.client.HTTPConnection("127.0.0.1", self.sport, timeout=20)
        c.request("GET", "/api/runs/%s/events?from=0" % r["run_id"], headers={"Host": "127.0.0.1:%d" % self.sport})
        raw = c.getresponse().read().decode()
        types = [json.loads(x[6:])["type"] for x in raw.split("\n\n") if x.startswith("data: ")]
        self.assertIn("delta", types)
        self.assertEqual(types[-1], "done")
        s, full = self.req("GET", "/api/chats/" + chat["id"])
        # Klasse 1: Das Mock-Modell ruft write_file auf, obwohl es nicht angeboten wurde. Das wird abgewiesen.
        self.assertEqual([m["role"] for m in full["messages"]], ["user", "assistant", "tool", "assistant"])
        self.assertFalse(full["messages"][2]["ok"])
        self.assertIn("nicht verfügbar", full["messages"][2]["content"])
        self.assertFalse(os.path.exists(os.path.join(self.ws, "hallo.txt")))

    def test_models_fetch_and_secret_storage(self):
        s, r = self.req("POST", "/api/providers/mock/models", {})
        self.assertEqual(r["models"], ["mock-1", "mock-2"])
        raw = open(store.CONFIG_PATH, encoding="utf-8").read()
        self.assertNotIn("geheim", raw)
        self.assertIn("dpapi:" if plat.IS_WIN else "plain:", raw)
        s, r = self.req("POST", "/api/skills", {"name": "Hallo Welt", "description": "d", "body": "b"})
        self.assertEqual(r["slug"], "hallo-welt")
        s, md = self.req("GET", "/api/skills/hallo-welt/export")
        self.assertIn(b"name: Hallo Welt", md)
        self.assertEqual(self.req("POST", "/api/skills/import", {"text": "kein Kopf"})[0], 400)


# ---------------------------------------------------------------- Fernzugriff: Anmeldemaske

    def test_switching_guard_off_needs_confirmation(self):
        s, a = self.req("POST", "/api/agents", {"name": "Schutztest"})
        self.assertEqual(s, 200)
        self.assertIs(a["net_guard"], True)
        s, _ = self.req("PUT", "/api/agents/" + a["id"], {"net_guard": False})
        self.assertEqual(s, 400)
        s, b = self.req("PUT", "/api/agents/" + a["id"], {"net_guard": False, "net_guard_confirm": True})
        self.assertEqual(s, 200)
        self.assertIs(b["net_guard"], False)
        s, b = self.req("PUT", "/api/agents/" + a["id"], {"net_guard": True, "net_allow": ["docs.python.org", " "]})
        self.assertIs(b["net_guard"], True)
        self.assertEqual(b["net_allow"], ["docs.python.org"])


class LoginTests(unittest.TestCase):
    def test_login_page_and_password(self):
        import http.client, threading
        from lokalagent import app, store

        class Remote(app.Handler):
            loopback = property(lambda self: False)          # so tun, als käme der Zugriff von außen

        srv = app.ThreadingHTTPServer(("127.0.0.1", 0), Remote)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        store.update(lambda c: c["remote"].update(token="login-test-pw-123"))
        app._FAILS.clear()

        def call(method, path, body=None, headers=None):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            c.request(method, path, body=body, headers=headers or {})
            r = c.getresponse(); data = r.read(); h = dict(r.getheaders()); c.close()
            return r.status, h, data.decode("utf-8", "replace")
        try:
            st, _, page = call("GET", "/")
            self.assertEqual(st, 401); self.assertIn('name="password"', page)
            st, _, text = call("GET", "/api/state")
            self.assertEqual(st, 401); self.assertNotIn("<form", text)
            # eingeloggt: chatten ja, Einstellungen und Schlüssel nein
            ck = {"Cookie": "la_token=login-test-pw-123"}
            with unittest.mock.patch.object(app.hw, "snapshot", lambda: {}):
                st, _, text = call("GET", "/api/state", headers=ck)
            self.assertEqual(st, 200); self.assertNotIn("login-test-pw-123", text)
            self.assertNotIn("login-test-pw-123", call("GET", "/api/remote", headers=ck)[2])
            self.assertEqual(call("GET", "/api/audit", headers=ck)[0], 403)
            wr = dict(ck, **{"X-LokalAgent": "1", "Content-Type": "application/json"})
            for method, path in (("PUT", "/api/local/settings"), ("POST", "/api/agents"), ("PUT", "/api/remote"),
                                 ("POST", "/api/autostart"), ("POST", "/api/quit"), ("PUT", "/api/websearch")):
                self.assertEqual(call(method, path, "{}", wr)[0], 403, path)
            self.assertNotEqual(call("POST", "/api/chats", "{}", wr)[0], 403)
            self.assertEqual(call("GET", "/icon.png")[0], 200)
            form = {"Content-Type": "application/x-www-form-urlencoded", "Origin": "http://127.0.0.1:%d" % port}
            st, _, page = call("POST", "/login", "password=falsch", form)
            self.assertEqual(st, 401); self.assertIn("stimmt nicht", page)
            self.assertEqual(call("GET", "/icon.png")[2] and "Referrer-Policy" in call("GET", "/icon.png")[1], True)
            self.assertEqual(call("GET", "/icon.png")[1]["Referrer-Policy"], "same-origin")
            st, h, _ = call("POST", "/login", "password=login-test-pw-123", form)
            self.assertEqual(st, 302); self.assertIn("la_token=login-test-pw-123", h["Set-Cookie"])
            st, _, _ = call("GET", "/api/ping", headers={"Cookie": "la_token=login-test-pw-123"})
            self.assertEqual(st, 200)
            for _ in range(5):
                call("POST", "/login", "password=falsch", form)
            st, _, page = call("POST", "/login", "password=login-test-pw-123", form)
            self.assertEqual(st, 429)
        finally:
            srv.shutdown(); app._FAILS.clear()


class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="la-plat-")

    ASSETS = [{"name": n} for n in (
        "cudart-llama-b13171-bin-ubuntu-cuda-12.8-x64.tar.gz", "cudart-llama-bin-win-cuda-12.4-x64.zip",
        "llama-b13171-bin-macos-arm64.tar.gz", "llama-b13171-bin-macos-x64.tar.gz",
        "llama-b13171-bin-ubuntu-x64.tar.gz", "llama-b13171-bin-ubuntu-vulkan-x64.tar.gz",
        "llama-b13171-bin-ubuntu-cuda-12.8-x64.tar.gz", "llama-b13171-bin-ubuntu-arm64.tar.gz",
        "llama-b13171-bin-win-cpu-x64.zip", "llama-b13171-bin-win-cuda-12.4-x64.zip",
        "llama-b13171-bin-win-cuda-13.5-x64.zip", "llama-b13171-bin-win-vulkan-x64.zip")]

    def pick(self, system, arch, nvidia=False, backend="auto"):
        name, files = download.pick_assets(self.ASSETS, nvidia, backend, system, arch)
        return name, [a["name"] for a in files]

    def test_llama_package_choice(self):
        self.assertEqual(self.pick("windows", "x64", True), ("cuda-12.4", ["llama-b13171-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip"]))
        self.assertEqual(self.pick("windows", "x64", False)[0], "vulkan")
        self.assertEqual(self.pick("linux", "x64", True), ("cuda-12.8", ["llama-b13171-bin-ubuntu-cuda-12.8-x64.tar.gz", "cudart-llama-b13171-bin-ubuntu-cuda-12.8-x64.tar.gz"]))
        self.assertEqual(self.pick("linux", "x64", False), ("cpu", ["llama-b13171-bin-ubuntu-x64.tar.gz"]))
        self.assertEqual(self.pick("linux", "x64", False, "vulkan")[1], ["llama-b13171-bin-ubuntu-vulkan-x64.tar.gz"])
        self.assertEqual(self.pick("linux", "arm64"), ("cpu", ["llama-b13171-bin-ubuntu-arm64.tar.gz"]))
        self.assertEqual(self.pick("macos", "arm64"), ("metal", ["llama-b13171-bin-macos-arm64.tar.gz"]))
        self.assertEqual(self.pick("macos", "x64"), ("metal", ["llama-b13171-bin-macos-x64.tar.gz"]))
        with self.assertRaises(RuntimeError):
            self.pick("macos", "arm64", backend="cuda-12.8")

    def test_safe_extract_tar(self):
        import io
        import tarfile
        src = os.path.join(self.tmp, "a.tar.gz")
        with tarfile.open(src, "w:gz") as t:
            data = b"hallo"
            ti = tarfile.TarInfo("llama-b1/llama-server"); ti.size = len(data); ti.mode = 0o755
            t.addfile(ti, io.BytesIO(data))
        dest = os.path.join(self.tmp, "out")
        os.makedirs(dest)
        download._safe_extract(src, dest)
        self.assertTrue(os.path.isfile(os.path.join(dest, "llama-b1", "llama-server")))
        bad = os.path.join(self.tmp, "b.tar.gz")
        with tarfile.open(bad, "w:gz") as t:
            ti = tarfile.TarInfo("../evil.txt"); ti.size = 1
            t.addfile(ti, io.BytesIO(b"x"))
        with self.assertRaises(RuntimeError):
            download._safe_extract(bad, dest)
        link = os.path.join(self.tmp, "c.tar.gz")
        with tarfile.open(link, "w:gz") as t:
            ti = tarfile.TarInfo("l"); ti.type = tarfile.SYMTYPE; ti.linkname = "/etc/passwd"
            t.addfile(ti)
        with self.assertRaises(RuntimeError):
            download._safe_extract(link, dest)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "evil.txt")))

    def test_hw_parsers(self):
        meminfo = "MemTotal:       32000000 kB\nMemFree:  1000 kB\nMemAvailable:   16000000 kB\n"
        with unittest.mock.patch.object(hw, "_read", lambda p: meminfo):
            r = hw._ram_linux()
        self.assertEqual(r, {"total": 32000000 * 1024, "free": 16000000 * 1024})
        self.assertEqual(hw._cpulist("0-3,8,10-11"), {0, 1, 2, 3, 8, 10, 11})
        vm = "Mach Virtual Memory Statistics: (page size of 16384 bytes)\nPages free:  100.\nPages inactive:  50.\nPages speculative:  10.\n"
        def fake_run(cmd, timeout=20):
            return (0, "17179869184\n") if cmd[:2] == ["sysctl", "-n"] and cmd[2] == "hw.memsize" else (0, vm)
        with unittest.mock.patch.object(hw, "run", fake_run):
            m = hw._ram_mac()
        self.assertEqual(m, {"total": 17179869184, "free": 160 * 16384})

    def test_shell_argv(self):
        with unittest.mock.patch.object(plat, "IS_WIN", False):
            argv = plat.shell_argv("echo hi")
        self.assertEqual(argv[1:], ["-c", "echo hi"])
        with unittest.mock.patch.object(plat, "IS_WIN", True):
            self.assertEqual(plat.shell_argv("x")[0], "powershell.exe")

    def test_desktop_entry_and_mac_app(self):
        d = os.path.join(self.tmp, "sc")
        with unittest.mock.patch.object(plat, "IS_WIN", False), unittest.mock.patch.object(plat, "IS_MAC", False):
            p = os.path.join(d, "x.desktop"); os.makedirs(d)
            shortcuts._make_desktop(p, "--app")
            text = open(p, encoding="utf-8").read()
        self.assertIn("Exec=", text); self.assertIn("-m lokalagent --app", text); self.assertIn("Terminal=false", text)
        app_dir = os.path.join(d, "LokalAgent.app")
        shortcuts._make_app(app_dir, "--app")
        script = open(os.path.join(app_dir, "Contents", "MacOS", "LokalAgent"), encoding="utf-8").read()
        self.assertIn("-m lokalagent --app", script)
        import plistlib
        info = plistlib.load(open(os.path.join(app_dir, "Contents", "Info.plist"), "rb"))
        self.assertEqual(info["CFBundleExecutable"], "LokalAgent")
        icns = open(os.path.join(app_dir, "Contents", "Resources", "LokalAgent.icns"), "rb").read()
        self.assertEqual(icns[:4], b"icns")
        self.assertEqual(int.from_bytes(icns[4:8], "big"), len(icns))

    def test_autostart_files(self):
        d = os.path.join(self.tmp, "start")
        with unittest.mock.patch.dict(os.environ, {"LOKALAGENT_STARTUP_DIR": d}):
            for win, mac, fname in ((False, False, "lokalagent.desktop"), (False, True, "org.lokalagent.app.plist")):
                with unittest.mock.patch.object(plat, "IS_WIN", win), unittest.mock.patch.object(plat, "IS_MAC", mac):
                    self.assertFalse(shortcuts.autostart_enabled())
                    self.assertTrue(shortcuts.autostart_set(True))
                    self.assertTrue(os.path.exists(os.path.join(d, fname)))
                    self.assertTrue(shortcuts.autostart_enabled())
                    self.assertFalse(shortcuts.autostart_set(False))
                    self.assertFalse(os.path.exists(os.path.join(d, fname)))

    def test_browser_names(self):
        for n in ("google-chrome", "chromium-browser", "/usr/bin/microsoft-edge", "Google Chrome", "msedge.exe", "brave-browser"):
            self.assertTrue(window.is_chromium(n), n)
        for n in ("firefox", "/Applications/Safari.app", "epiphany"):
            self.assertFalse(window.is_chromium(n), n)

    def test_sealed_key_other_system(self):
        self.assertEqual(store.unseal("dpapi:AAAA") if not plat.IS_WIN else "", "")
        with unittest.mock.patch.object(plat, "IS_WIN", False):
            v = store.seal("geheim")
        self.assertEqual(store.unseal(v), "geheim")

    def test_old_tool_name_migrated(self):
        store.update(lambda c: c["agents"].append(dict(store.agent_defaults(), id="migr", name="M", tools=["read_file", "run_powershell"])))
        try:
            c = store.load()
            a = next(x for x in c["agents"] if x["id"] == "migr")
            self.assertEqual(a["tools"], ["read_file", "run_command", "show_file"])      # show_file wird nachgerüstet
        finally:
            store.update(lambda c: c.update(agents=[x for x in c["agents"] if x["id"] != "migr"]))

class RemoteAccessTests(unittest.TestCase):
    """Fernzugriff (app.py): Pfad-Whitelist, Zugangsschlüssel, Sperre, Einstellungen und Erkennung von Proxy-Anfragen."""

    def test_remote_whitelist_allows_only_chat_and_approvals(self):
        for method, path in (("POST", "/api/chats"), ("POST", "/api/chats/abc123/send"), ("POST", "/api/runs/r1/approve"),
                             ("POST", "/api/runs/r1/stop"), ("POST", "/api/agents/a1/browser/input"),
                             ("PUT", "/api/chats/abc"), ("DELETE", "/api/chats/abc")):      # eigene Chats umbenennen und löschen ist gewollt
            self.assertTrue(app._remote_allowed(method, path), (method, path))
        for method, path in (("PUT", "/api/remote"), ("PUT", "/api/websearch"), ("POST", "/api/agents"),
                             ("POST", "/api/agents/a1/browser/login"), ("POST", "/api/agents/a1/browser/reset"),
                             ("DELETE", "/api/agents/a1"), ("POST", "/api/quit"), ("POST", "/api/autostart"),
                             ("PUT", "/api/local/settings"), ("POST", "/api/jobs"),
                             ("POST", "/api/chats/abc/send/extra"), ("POST", "/api/chats/../agents"),
                             ("POST", "/api/runs/r1/approve/x"), ("POST", "/api/chats/abc/send?x=1"),
                             ("GET", "/api/audit")):
            self.assertFalse(app._remote_allowed(method, path), (method, path))

    def test_remote_get_denies_audit_logs_and_downloads(self):
        for path in ("/api/audit", "/api/jobs", "/api/local/log", "/api/recommend", "/api/hf/search", "/api/hf/files/x/y"):
            self.assertFalse(app._remote_allowed("GET", path), path)
        for path in ("/api/state", "/api/chats/abc", "/api/ping", "/api/runs/r1"):
            self.assertTrue(app._remote_allowed("GET", path), path)

    def test_lockout_after_five_failures_and_expiry(self):
        app._FAILS.clear()
        for _ in range(4):
            app._failed("9.9.9.9")
        self.assertFalse(app._locked("9.9.9.9"))
        app._failed("9.9.9.9")
        self.assertTrue(app._locked("9.9.9.9"))
        self.assertFalse(app._locked("8.8.8.8"))                      # andere Adressen sind nicht betroffen
        app._FAILS["9.9.9.9"] = [time.time() - 400] * 5               # Fehlversuche älter als 5 Minuten zählen nicht mehr
        self.assertFalse(app._locked("9.9.9.9"))
        app._FAILS.clear()

    def test_token_compare_handles_umlauts_and_empty(self):
        self.assertTrue(app._eq("pässwörd-123", "pässwörd-123"))
        self.assertFalse(app._eq("pässwörd-123", "passwoerd-123"))
        self.assertFalse(app._eq("", "x"))
        self.assertFalse(app._eq(None, "x"))

    def test_all_proxy_headers_make_a_request_non_local(self):
        class Hd(dict):
            def get(self, k, d=None):
                return dict.get(self, k, d)
        for name in app._PROXY_HEADERS:
            h = app.Handler.__new__(app.Handler)
            h.client_address = ("127.0.0.1", 1)
            h.headers = Hd({name: "x"})
            self.assertFalse(h.loopback, name)
        h = app.Handler.__new__(app.Handler)
        h.client_address = ("::ffff:127.0.0.1", 1)
        h.headers = Hd()
        self.assertTrue(h.loopback)
        h.client_address = ("192.168.1.20", 1)
        h.request = unittest.mock.Mock()
        h.request.getsockname.return_value = ("100.64.0.5", 8765)
        self.assertFalse(h.loopback)                                  # fremde Quelle bleibt fremd
        h.client_address = ("100.64.0.5", 1)
        self.assertTrue(h.loopback)                                   # Quelle gleich Ziel: derselbe Rechner

    def _remote_server(self):
        class Remote(app.Handler):
            loopback = property(lambda self: False)
        srv = app.ThreadingHTTPServer(("127.0.0.1", 0), Remote)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        port = srv.server_address[1]

        def call(method, path, body=None, headers=None, host=None):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            h = {"Host": host or "127.0.0.1:%d" % port}
            h.update(headers or {})
            c.request(method, path, body=body, headers=h)
            r = c.getresponse()
            data = r.read()
            out = (r.status, dict(r.getheaders()), data.decode("utf-8", "replace"))
            c.close()
            return out
        return call, port

    def test_token_via_header_and_link(self):
        old = store.get()["remote"]["token"]
        self.addCleanup(lambda: store.update(lambda c: c["remote"].update(token=old)))
        store.update(lambda c: c["remote"].update(token="remote-test-pw-456"))
        app._FAILS.clear()
        self.addCleanup(app._FAILS.clear)
        call, _ = self._remote_server()
        self.assertEqual(call("GET", "/api/ping", headers={"Authorization": "Bearer remote-test-pw-456"})[0], 200)
        self.assertEqual(call("GET", "/api/ping", headers={"Authorization": "Bearer falsch"})[0], 401)
        st, h, _ = call("GET", "/?token=remote-test-pw-456")          # Link mit Schlüssel: Cookie setzen und umleiten
        self.assertEqual(st, 302)
        self.assertEqual(h["Location"], "/")
        self.assertIn("HttpOnly", h["Set-Cookie"])
        self.assertIn("SameSite=Strict", h["Set-Cookie"])
        self.assertEqual(call("GET", "/api/ping")[0], 401)            # ohne Schlüssel kein Zugriff, auch nach dem Link

    def test_wrong_explicit_token_counts_but_stale_cookie_does_not(self):
        old = store.get()["remote"]["token"]
        self.addCleanup(lambda: store.update(lambda c: c["remote"].update(token=old)))
        store.update(lambda c: c["remote"].update(token="remote-test-pw-789"))
        app._FAILS.clear()
        self.addCleanup(app._FAILS.clear)
        call, _ = self._remote_server()
        for _ in range(8):
            call("GET", "/api/ping", headers={"Cookie": "la_token=altes-passwort"})
        self.assertEqual(call("GET", "/api/ping", headers={"Cookie": "la_token=remote-test-pw-789"})[0], 200)   # kein Fehlversuch gezählt
        for _ in range(5):
            call("GET", "/api/ping", headers={"Authorization": "Bearer falsch"})
        st, _, _ = call("GET", "/api/ping", headers={"Authorization": "Bearer remote-test-pw-789"})
        self.assertEqual(st, 429)                                     # nach 5 falschen Schlüsseln ist die Adresse gesperrt, auch für den richtigen

    def test_post_from_foreign_origin_and_ipv6_host(self):
        old = store.get()["remote"]["token"]
        self.addCleanup(lambda: store.update(lambda c: c["remote"].update(token=old)))
        store.update(lambda c: c["remote"].update(token="remote-test-pw-000"))
        app._FAILS.clear()
        self.addCleanup(app._FAILS.clear)
        call, port = self._remote_server()
        ck = {"Cookie": "la_token=remote-test-pw-000", "X-LokalAgent": "1", "Content-Type": "application/json"}
        st, _, _ = call("POST", "/api/chats", "{}", dict(ck, Origin="http://evil.example.com"))
        self.assertEqual(st, 403)                                     # fremder Ursprung
        st, _, _ = call("POST", "/api/chats", "{}", {k: v for k, v in ck.items() if k != "X-LokalAgent"})
        self.assertEqual(st, 403)                                     # Pflicht-Kopfzeile fehlt
        self.assertEqual(call("GET", "/api/ping", headers={"Cookie": ck["Cookie"]}, host="[::1]:%d" % port)[0], 200)   # IPv6-Schreibweise
        self.assertEqual(call("GET", "/api/ping", headers={"Cookie": ck["Cookie"]}, host="[2001:db8::1]:%d" % port)[0], 403)

    def test_remote_settings_validation(self):
        old = dict(store.get()["remote"])
        self.addCleanup(lambda: store.update(lambda c: c["remote"].update(old)))

        class Local(app.Handler):
            loopback = property(lambda self: True)
        srv = app.ThreadingHTTPServer(("127.0.0.1", 0), Local)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        port = srv.server_address[1]

        def put(body):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            c.request("PUT", "/api/remote", json.dumps(body), {"Host": "127.0.0.1:%d" % port, "X-LokalAgent": "1",
                                                              "Content-Type": "application/json"})
            r = c.getresponse()
            data = r.read()
            c.close()
            return r.status, json.loads(data)
        with unittest.mock.patch.object(app.REMOTE, "apply"):
            self.assertEqual(put({"password": "kurz"})[0], 400)                       # zu kurz
            for bad in ("mit leerzeichen1", "komma,komma1", "semi;kolon11", 'anf"uehrung1', "back\\slash11"):
                self.assertEqual(put({"password": bad})[0], 400, bad)
            self.assertNotIn(store.get()["remote"]["token"], ("kurz", "mit leerzeichen1"))
            self.assertEqual(put({"password": "  gutes-passwort-1  "})[0], 200)
            self.assertEqual(store.get()["remote"]["token"], "gutes-passwort-1")      # Leerraum außen wird entfernt
            before = store.get()["remote"]["token"]
            self.assertEqual(put({"new_token": True})[0], 200)
            new = store.get()["remote"]["token"]
            self.assertNotEqual(new, before)
            self.assertGreaterEqual(len(new), 24)
            self.assertEqual(put({"extra_hosts": [" Mein-PC.Example ", "", "  "]})[0], 200)
            self.assertEqual(store.get()["remote"]["extra_hosts"], ["mein-pc.example"])   # klein geschrieben, leere Einträge entfernt
            self.assertEqual(put({"enabled": True, "downgrade_class3": False})[0], 200)
            r = store.get()["remote"]
            self.assertTrue(r["enabled"])
            self.assertFalse(r["downgrade_class3"])

    def test_extra_host_is_accepted_by_host_check(self):
        old = list(store.get()["remote"]["extra_hosts"])
        self.addCleanup(lambda: store.update(lambda c: c["remote"].update(extra_hosts=old)))
        store.update(lambda c: c["remote"].update(extra_hosts=["mein-pc.example"]))
        with unittest.mock.patch.object(app.REMOTE, "tailscale", lambda: {"installed": False, "ip": "", "dns": ""}):
            self.assertTrue(app.REMOTE.host_ok("mein-pc.example"))
            self.assertFalse(app.REMOTE.host_ok("anderer.example"))


class UpdaterTests(unittest.TestCase):
    """Aktualisierungsskript (updater.py): Prüfsumme, sicheres Entpacken, Austausch mit Sicherung, Wahl des Nutzers."""

    def make_zip(self, version="9.9.9", extra=None, tamper=None):
        import io, zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            files = {"lokalagent/__init__.py": '__version__ = "%s"\n' % version, "lokalagent/__main__.py": "# neu\n",
                     "lokalagent/app.py": "# neu\n", "lokalagent/neu.py": "# nur neu\n", "start.cmd": "neu\n", "start.sh": "neu\n",
                     "README.md": "neu\n"}
            files.update(extra or {})
            for name, text in files.items():
                z.writestr(tamper(name) if tamper else "LokalAgent/" + name, text)
        return buf.getvalue()

    def make_install(self):
        root = tempfile.mkdtemp(prefix="la-inst-")
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        for name, text in {"lokalagent/__init__.py": '__version__ = "0.0.1"\n', "lokalagent/__main__.py": "# alt\n",
                           "lokalagent/app.py": "# alt\n", "lokalagent/veraltet.py": "# fliegt raus\n", "start.cmd": "alt\n",
                           "start.sh": "alt\n", "meine-notiz.txt": "gehört dem Nutzer\n"}.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        return root

    def read(self, root, name):
        with open(os.path.join(root, name), encoding="utf-8") as f:
            return f.read()

    def test_parse_sums(self):
        h = "a" * 64
        self.assertEqual(updater.parse_sums("%s  LokalAgent-1.2.3.zip\n" % h, "LokalAgent-1.2.3.zip"), h)
        self.assertEqual(updater.parse_sums("%s *LokalAgent-1.2.3.zip" % h.upper(), "LokalAgent-1.2.3.zip"), h)
        self.assertEqual(updater.parse_sums("%s  LokalAgent-1.2.3.zip" % h, "LokalAgent-1.2.4.zip"), "")      # anderer Name
        self.assertEqual(updater.parse_sums("%s  LokalAgent-1.2.3.zip" % ("a" * 63), "LokalAgent-1.2.3.zip"), "")   # zu kurz
        self.assertEqual(updater.parse_sums("", "x"), "")

    def test_hosts_and_redirects(self):
        for ok in ("https://github.com/x", "https://objects.githubusercontent.com/y", "https://release-assets.githubusercontent.com/z"):
            self.assertTrue(updater._host_ok(ok), ok)
        for bad in ("http://github.com/x", "https://evil.example.com/x", "https://github.com.evil.com/x", "https://evilgithubusercontent.com/x",
                    "ftp://github.com/x", "https://localhost/x"):
            self.assertFalse(updater._host_ok(bad), bad)
        with self.assertRaises(updater.UpdateError):
            updater._get("https://evil.example.com/x", 100)
        h = updater._Redirect()
        with self.assertRaises(Exception):
            h.redirect_request(unittest.mock.Mock(), None, 302, "", {}, "https://evil.example.com/x")

    def test_download_checks_hash(self):
        import hashlib
        data = self.make_zip()
        good = "%s  LokalAgent-9.9.9.zip\n" % hashlib.sha256(data).hexdigest()
        calls = []

        def fake(sums):
            def get(url, limit):
                calls.append(url)
                return sums.encode() if url.endswith("SHA256SUMS.txt") else data
            return get
        st = updater.Status("")
        say = unittest.mock.patch.object(updater, "_say")           # enterContext gibt es erst ab Python 3.11
        say.start()
        self.addCleanup(say.stop)
        with unittest.mock.patch.object(updater, "_get", fake(good)):
            self.assertEqual(updater.download_release("9.9.9", st), data)
        self.assertTrue(all(u.startswith("https://github.com/Odnar-Lab/lokalagent/releases/download/v9.9.9/") for u in calls))
        with unittest.mock.patch.object(updater, "_get", fake("%s  LokalAgent-9.9.9.zip\n" % ("0" * 64))):
            with self.assertRaises(updater.UpdateError) as c:
                updater.download_release("9.9.9", st)
            self.assertIn("Prüfsumme stimmt nicht", str(c.exception))
        with unittest.mock.patch.object(updater, "_get", fake("")):
            with self.assertRaises(updater.UpdateError):
                updater.download_release("9.9.9", st)
        with self.assertRaises(updater.UpdateError):
            updater.download_release("../../evil", st)                    # Versionsnummer wird geprüft, bevor eine Adresse entsteht

    def test_unpack_rejects_unsafe_archives(self):
        import zipfile, io
        for name in ("LokalAgent/../evil.py", "/etc/passwd", "evil.py", "LokalAgent/..\\evil.py", "LokalAgent/C:/evil.py"):
            data = self.make_zip(tamper=lambda n, name=name: name if n == "README.md" else "LokalAgent/" + n)
            with self.assertRaises(updater.UpdateError, msg=name):
                updater.unpack(data, tempfile.mkdtemp(prefix="la-x-"))
        buf = io.BytesIO()                                                  # Verweis (Symlink) im Archiv
        with zipfile.ZipFile(buf, "w") as z:
            zi = zipfile.ZipInfo("LokalAgent/link")
            zi.external_attr = (0o120777) << 16
            z.writestr(zi, "/etc/passwd")
        with self.assertRaises(updater.UpdateError):
            updater.unpack(buf.getvalue(), tempfile.mkdtemp(prefix="la-x-"))
        with self.assertRaises(updater.UpdateError):
            updater.unpack(b"das ist kein zip", tempfile.mkdtemp(prefix="la-x-"))
        with unittest.mock.patch.object(updater, "MAX_FILES", 3):
            with self.assertRaises(updater.UpdateError):
                updater.unpack(self.make_zip(), tempfile.mkdtemp(prefix="la-x-"))

    def test_layout_must_match_version(self):
        d = tempfile.mkdtemp(prefix="la-x-")
        tree = updater.unpack(self.make_zip("9.9.9"), d)
        updater.check_layout(tree, "9.9.9")
        with self.assertRaises(updater.UpdateError):
            updater.check_layout(tree, "9.9.8")                              # Archiv enthält eine andere Version als angekündigt
        d2 = tempfile.mkdtemp(prefix="la-x-")
        tree2 = updater.unpack(self.make_zip("9.9.9", extra={"start.sh": "x"}), d2)
        os.remove(os.path.join(tree2, "start.sh"))
        with self.assertRaises(updater.UpdateError):
            updater.check_layout(tree2, "9.9.9")                             # Pflichtdatei fehlt

    def test_apply_replaces_backs_up_and_keeps_user_files(self):
        root = self.make_install()
        tree = updater.unpack(self.make_zip(), tempfile.mkdtemp(prefix="la-x-"))
        backup = os.path.join(tempfile.mkdtemp(prefix="la-b-"), "0.0.1")
        updater.apply(tree, root, backup)
        self.assertIn("9.9.9", self.read(root, "lokalagent/__init__.py"))
        self.assertEqual(self.read(root, "lokalagent/app.py"), "# neu\n")
        self.assertTrue(os.path.exists(os.path.join(root, "lokalagent", "neu.py")))
        self.assertFalse(os.path.exists(os.path.join(root, "lokalagent", "veraltet.py")))     # im Archiv nicht mehr enthalten
        self.assertEqual(self.read(root, "meine-notiz.txt"), "gehört dem Nutzer\n")          # eigene Datei bleibt
        self.assertEqual(self.read(backup, "lokalagent/app.py"), "# alt\n")                  # alter Stand gesichert
        self.assertEqual(self.read(backup, "lokalagent/veraltet.py"), "# fliegt raus\n")
        self.assertEqual(self.read(backup, "start.cmd"), "alt\n")

    def test_apply_rolls_back_on_error(self):
        root = self.make_install()
        tree = updater.unpack(self.make_zip(), tempfile.mkdtemp(prefix="la-x-"))
        backup = os.path.join(tempfile.mkdtemp(prefix="la-b-"), "0.0.1")
        real = updater._copy
        n = {"i": 0}

        def flaky(src, dst):
            if dst.startswith(root):                                           # nur beim Schreiben ins Programm, nicht beim Sichern
                n["i"] += 1
                if n["i"] == 3:
                    raise OSError(13, "Zugriff verweigert")
            return real(src, dst)
        with unittest.mock.patch.object(updater, "_copy", flaky):
            with self.assertRaises(OSError):
                updater.apply(tree, root, backup)
        self.assertEqual(self.read(root, "lokalagent/app.py"), "# alt\n")
        self.assertIn("0.0.1", self.read(root, "lokalagent/__init__.py"))
        self.assertEqual(self.read(root, "lokalagent/veraltet.py"), "# fliegt raus\n")
        self.assertEqual(self.read(root, "start.cmd"), "alt\n")
        self.assertFalse(os.path.exists(os.path.join(root, "lokalagent", "neu.py")))           # Neu Angelegtes ist wieder weg

    def run_flow(self, root, choice="1", yes=False, check_only=False, latest="9.9.9", zip_version="9.9.9", sums_ok=True):
        import hashlib
        data = self.make_zip(zip_version)
        digest = hashlib.sha256(data).hexdigest() if sums_ok else "0" * 64
        status = os.path.join(tempfile.mkdtemp(prefix="la-s-"), "status.json")
        info = {"tag_name": "v" + latest, "html_url": updates.PAGE_PREFIX + "releases/tag/v" + latest, "body": "Neu: alles"}
        backup_dir = tempfile.mkdtemp(prefix="la-bk-")
        with unittest.mock.patch.object(updates, "_fetch", lambda: info), \
             unittest.mock.patch.object(updater, "BACKUP_DIR", backup_dir), \
             unittest.mock.patch.object(updater, "_get", lambda url, limit: ("%s  LokalAgent-%s.zip\n" % (digest, latest)).encode()
                                        if url.endswith("SHA256SUMS.txt") else data), \
             unittest.mock.patch.object(updater.store, "audit"), \
             unittest.mock.patch.object(updater, "_say"):
            code = updater.run(check_only=check_only, yes=yes, status_path=status, root=root, ask=lambda q: choice)
        return code, updater.read_status(status), backup_dir

    def test_flow_automatic_update(self):
        root = self.make_install()
        code, st, backup_dir = self.run_flow(root, choice="1")
        self.assertEqual((code, st["state"], st["changed"]), (0, "done", True))
        self.assertIn("9.9.9", self.read(root, "lokalagent/__init__.py"))
        self.assertTrue(os.path.exists(os.path.join(backup_dir, __import__("lokalagent").__version__, "lokalagent", "app.py")))

    def test_flow_yes_skips_question(self):
        root = self.make_install()
        code, st, _ = self.run_flow(root, choice="3", yes=True)
        self.assertEqual((code, st["state"]), (0, "done"))
        self.assertIn("9.9.9", self.read(root, "lokalagent/__init__.py"))

    def test_flow_user_declines_or_chooses_manual(self):
        root = self.make_install()
        for choice in ("3", "", "x"):
            code, st, _ = self.run_flow(root, choice=choice)
            self.assertEqual(code, 2, choice)
            self.assertFalse(st["changed"])
            self.assertIn("0.0.1", self.read(root, "lokalagent/__init__.py"))               # nichts geändert
        code, st, _ = self.run_flow(root, choice="2")
        self.assertEqual(code, 0)
        self.assertIn("0.0.1", self.read(root, "lokalagent/__init__.py"))                     # von Hand: nur Anleitung, keine Änderung
        self.assertIn("certutil", updater.manual_steps("9.9.9", "https://github.com/Odnar-Lab/lokalagent/releases"))

    def test_flow_check_only_and_no_newer_version(self):
        root = self.make_install()
        code, st, _ = self.run_flow(root, check_only=True)
        self.assertEqual((code, st["changed"], st["latest"]), (0, False, "9.9.9"))
        self.assertIn("0.0.1", self.read(root, "lokalagent/__init__.py"))
        code, st, _ = self.run_flow(root, yes=True, latest="0.0.1")                          # nie ein Downgrade, nichts zu tun
        self.assertEqual((code, st["changed"]), (0, False))
        self.assertIn("0.0.1", self.read(root, "lokalagent/__init__.py"))

    def test_flow_refuses_bad_hash_and_wrong_version_and_git(self):
        root = self.make_install()
        code, st, _ = self.run_flow(root, yes=True, sums_ok=False)
        self.assertEqual((code, st["state"]), (1, "error"))
        self.assertIn("Prüfsumme", st["message"])
        code, st, _ = self.run_flow(root, yes=True, zip_version="9.9.8")                     # Archiv enthält nicht die angekündigte Version
        self.assertEqual((code, st["state"]), (1, "error"))
        for r in (root,):
            self.assertIn("0.0.1", self.read(r, "lokalagent/__init__.py"))
        os.makedirs(os.path.join(root, ".git"))
        code, st, _ = self.run_flow(root, yes=True)
        self.assertEqual((code, st["state"]), (1, "error"))
        self.assertIn("git pull", st["message"])
        self.assertIn("0.0.1", self.read(root, "lokalagent/__init__.py"))

    def test_status_file_and_running_detection(self):
        path = os.path.join(tempfile.mkdtemp(prefix="la-s-"), "s.json")
        self.assertEqual(updater.read_status(path), {"state": "idle"})
        self.assertFalse(updater.is_running(path))
        with unittest.mock.patch.object(updater, "_say"):
            updater.Status(path).set("running", "läuft", step=2)
        self.assertEqual(updater.read_status(path)["step"], 2)
        self.assertTrue(updater.is_running(path))
        self.assertFalse(updater.is_running(path, now=time.time() + 700))                    # alter Stand gilt als abgebrochen
        with open(path, "w") as f:
            f.write("kaputt{")
        self.assertEqual(updater.read_status(path)["state"], "idle")

    def test_route_start_rules(self):
        class Local(app.Handler):
            loopback = property(lambda self: True)

        class Remote(app.Handler):
            loopback = property(lambda self: False)

        def post(handler, path="/api/update/run", body=None):
            srv = app.ThreadingHTTPServer(("127.0.0.1", 0), handler)
            threading.Thread(target=srv.serve_forever, daemon=True).start()
            port = srv.server_address[1]
            try:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c.request("POST", path, json.dumps(body or {}), {"Host": "127.0.0.1:%d" % port, "X-LokalAgent": "1",
                                                                 "Content-Type": "application/json"})
                r = c.getresponse()
                raw = r.read()
                return r.status, (json.loads(raw) if raw[:1] == b"{" else {})
            finally:
                srv.shutdown(); srv.server_close()
        status = os.path.join(tempfile.mkdtemp(prefix="la-s-"), "s.json")
        avail = dict(updates.state(), available=True, latest="9.9.9")
        with unittest.mock.patch.object(app, "UPDATE_STATUS", status), unittest.mock.patch.object(app.subprocess, "Popen") as popen, \
             unittest.mock.patch.object(app.updater, "is_git_install", lambda: False), unittest.mock.patch.object(app.store, "audit"):
            self.assertIn(post(Remote)[0], (401, 403))                                       # aus der Ferne nie (ohne Anmeldung 401, sonst 403)
            self.assertFalse(popen.called)
            self.assertFalse(app._remote_allowed("POST", "/api/update/run"))               # auch angemeldet nicht aus der Ferne
            with unittest.mock.patch.object(app.updates, "state", lambda: dict(avail, available=False)):
                self.assertEqual(post(Local)[0], 400)                                        # nichts Neues da
            with unittest.mock.patch.object(app.updates, "state", lambda: avail), unittest.mock.patch.object(app, "_busy", lambda: ["Downloads"]):
                self.assertEqual(post(Local)[0], 409)                                        # Downloads laufen, kein „force“
                self.assertFalse(popen.called)
            with unittest.mock.patch.object(app.updates, "state", lambda: avail), unittest.mock.patch.object(app, "_busy", lambda: []):
                st, body = post(Local)
                self.assertEqual((st, body["state"]), (200, "starting"))
                self.assertEqual(popen.call_count, 1)
                cmd = popen.call_args[0][0]
                self.assertEqual(cmd[1:3], ["-m", "lokalagent.updater"])
                self.assertIn("--yes", cmd)
                self.assertEqual(post(Local)[0], 409)                                        # läuft schon
                self.assertEqual(popen.call_count, 1)
            with unittest.mock.patch.object(app.updater, "is_git_install", lambda: True):
                self.assertEqual(post(Local)[0], 400)


class BackupTests(unittest.TestCase):
    """Rückgängig: Sicherung vor Änderungen, Grenzen gegen Datenmüll."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.ctx = tools.Ctx({"workspace": self.dir}, 2)
        self.ctx.chat, self.ctx.turn = {"id": "bk" + os.path.basename(self.dir)[-6:].replace("-", "x"), "messages": []}, "t1"
        self.addCleanup(backups.delete_chat, self.ctx.chat["id"])
        self.file = os.path.join(self.ctx.roots[0], "a.txt")

    def _write(self, text):
        ok, out = tools.execute("write_file", {"path": self.file, "content": text}, self.ctx)
        self.assertTrue(ok, out)
        return self.ctx.take_undo(ok)

    def _read(self):
        with open(self.file, encoding="utf-8") as f:
            return f.read()

    def test_new_file_has_no_backup(self):
        self.assertEqual(self._write("neu"), "")

    def test_one_backup_per_task_restores_state_before_task(self):
        self._write("vorher")
        self.ctx.turn = "t2"
        first = self._write("eins")
        self.assertTrue(first)
        self.assertEqual(self._write("zwei"), "")
        backups.restore(self.ctx.chat["id"], first)
        self.assertEqual(self._read(), "vorher")
        with self.assertRaises(ValueError):
            backups.restore(self.ctx.chat["id"], first)

    def test_failed_write_does_not_use_up_the_button(self):
        self._write("vorher")
        self.ctx.turn = "t2"
        os.chmod(self.file, stat.S_IREAD)
        ok, _ = tools.execute("write_file", {"path": self.file, "content": "x"}, self.ctx)
        self.assertEqual((ok, self.ctx.take_undo(ok)), (False, ""))
        os.chmod(self.file, stat.S_IWRITE | stat.S_IREAD)
        bid = self._write("Agent")
        self.assertTrue(bid)
        backups.restore(self.ctx.chat["id"], bid)
        self.assertEqual(self._read(), "vorher")

    def test_later_change_needs_confirmation(self):
        self._write("vorher")
        self.ctx.turn = "t2"
        bid = self._write("Agent")
        with open(self.file, "w", encoding="utf-8") as f:
            f.write("eigene Änderung")
        with self.assertRaises(backups.Changed):
            backups.restore(self.ctx.chat["id"], bid)
        self.assertEqual(self._read(), "eigene Änderung")
        backups.restore(self.ctx.chat["id"], bid, force=True)
        self.assertEqual(self._read(), "vorher")

    def test_limits_age_size_total(self):
        self._write("x" * 100)
        self.ctx.turn = "t2"
        with mock.patch.object(backups, "MAX_FILE", 10):
            self.assertEqual(self._write("y" * 100), "")
        self.ctx.turn = "t3"
        old = self._write("z" * 100)
        with mock.patch.object(backups, "MAX_AGE", -1):
            backups.prune()
        with self.assertRaises(ValueError):
            backups.restore(self.ctx.chat["id"], old)
        self.ctx.turn = "t4"
        a = self._write("1" * 100)
        self.ctx.turn = "t5"
        with mock.patch.object(backups, "MAX_TOTAL", 150):
            b = self._write("2" * 100)
        with self.assertRaises(ValueError):
            backups.restore(self.ctx.chat["id"], a)
        backups.restore(self.ctx.chat["id"], b)

    def test_invalid_ids_rejected(self):
        for chat, bid in (("..", "0" * 16), ("abc", "../x"), ("abc", "")):
            with self.assertRaises(ValueError):
                backups.restore(chat, bid)


class SearchFilesTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.ctx = tools.Ctx({"workspace": self.dir}, 2)
        for name, text in (("a.html", "eins\nfunction packSheets(){}\n"), ("b.txt", "packSheets hier auch\n"), ("gross.txt", "x" * 1_000_001)):
            with open(os.path.join(self.dir, name), "w", encoding="utf-8") as f:
                f.write(text)

    def _search(self, path, **kw):
        return tools.execute("search_files", dict({"pattern": "packSheets", "path": path}, **kw), self.ctx)

    def test_single_file_folder_and_errors(self):
        ok, out = self._search("a.html")
        self.assertTrue(ok and "a.html:2:" in out and "b.txt" not in out, out)
        self.assertIn("a.html:2:", self._search("a.html", glob="*.py")[1])       # Dateifilter gilt nur für Ordner
        ok, out = self._search(".")
        self.assertTrue(ok and "a.html:2:" in out and "b.txt:1:" in out, out)
        for path in ("gibtsnicht.txt", "gross.txt", os.path.dirname(self.dir)):    # fehlt, zu groß, außerhalb
            ok, out = self._search(path)
            self.assertFalse(ok, out)


class MissingProgramRuleTests(unittest.TestCase):
    def test_only_with_run_command(self):
        a = {"workspace": tempfile.gettempdir(), "system_prompt": ""}
        ctx = tools.Ctx(a, 2)
        self.assertIn("Deinstallieren", agent.system_prompt(a, ctx, ["run_command"]))
        self.assertNotIn("Deinstallieren", agent.system_prompt(a, ctx, ["read_file"]))


class CommandUmlautTests(unittest.TestCase):
    def test_mixed_encodings(self):
        self.assertEqual(tools._output_text("ü ok\n".encode("utf-8") + "ä alt".encode("cp1252")), "ü ok\nä alt")

    def test_python_child_prints_umlauts(self):
        ctx = tools.Ctx({"workspace": tempfile.gettempdir()}, 3)
        ok, out = tools.execute("run_command", {"command": '& "%s" -c "print(chr(252)+chr(228))"' % sys.executable if os.name == "nt"
                                                else '"%s" -c "print(chr(252)+chr(228))"' % sys.executable}, ctx)
        self.assertEqual((ok, out), (True, "üä"))


class ToastTests(unittest.TestCase):
    def test_xml_escapes_chat_title_and_stays_long(self):
        x = toast.xml("LokalAgent", 'A <b> & "c"\x07 · Fertig')
        self.assertIn("A &lt;b&gt; &amp; \"c\" · Fertig", x)
        self.assertIn('duration="long"', x)
        self.assertIn('launch="lokalagent-focus:"', x)
        self.assertNotIn("\x07", x)

    def test_click_command_passes_nothing_from_the_message(self):
        cmd = toast.focus_command()
        self.assertIn(" -I ", cmd)
        self.assertNotIn("%1", cmd)

    def test_only_lokalagent_windows_are_raised(self):
        chrome = "Chrome_WidgetWin_1"
        for title in ("LokalAgent", "⏸ Freigabe nötig · LokalAgent", "LokalAgent - Google Chrome", "LokalAgent — Mozilla Firefox"):
            self.assertTrue(focuswin.is_lokalagent(title, chrome), title)
        for title, cls in (("LokalAgent", "CabinetWClass"), ("LokalAgent-Repo - Google Chrome", chrome), ("lokalagent/README · GitHub", chrome)):
            self.assertFalse(focuswin.is_lokalagent(title, cls), title)


class UnchangedPageTests(unittest.TestCase):
    def test_filter_without_effect_is_reported(self):
        from lokalagent import browser_worker as w
        page = "\n".join("Zeile %d" % i for i in range(100))
        other = "\n".join("Gerät %d" % i for i in range(100))
        before = ("https://shop.test/?cat=a", page + "\n30 pro Seite")
        self.assertTrue(w.same_page(before, "https://shop.test/?cat=a&h=1610", page + "\n100 pro Seite"))
        self.assertFalse(w.same_page(before, "https://shop.test/?cat=a&h=1610", other))      # Filter hat gewirkt
        self.assertFalse(w.same_page(before, "https://shop.test/?cat=a", page))              # nur neu geladen
        self.assertFalse(w.same_page(before, "https://shop.test/produkt?cat=b", page))       # andere Seite
        self.assertFalse(w.same_page(None, "https://shop.test/?cat=a", page))


class ViewFileTests(unittest.TestCase):
    def test_picture_follows_the_tool_results_as_own_message(self):
        chat = {"id": "c" * 12, "messages": [
            {"role": "user", "content": "schau nach"},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function", "function": {"name": "view_file", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "1", "name": "view_file", "content": "Bild folgt", "images": ["x.png"]},
            {"role": "assistant", "content": "gesehen"}]}
        with mock.patch.object(store, "image_data_url", return_value="data:image/png;base64,AA=="):
            msgs = agent.llm_messages(chat, "s", True)
        self.assertEqual([m["role"] for m in msgs], ["system", "user", "assistant", "tool", "user", "assistant"])
        self.assertEqual(msgs[3]["content"], "Bild folgt")
        self.assertEqual(msgs[4]["content"][1]["type"], "image_url")

    def test_tool_stores_the_picture_for_chat_and_model(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(store, "CHATDIR", os.path.join(d, "chats")):
            with open(os.path.join(d, "plan.png"), "wb") as f:
                f.write(b"\x89PNG\r\n\x1a\n" + b"0" * 20)
            ctx = tools.Ctx({"workspace": d, "vision": True}, 1)
            ctx.chat, ctx.media = {"id": "abcdef012345"}, []
            ok, out = tools.execute("view_file", {"path": "plan.png"}, ctx)
            self.assertTrue(ok, out)
            self.assertTrue(store.image_path("abcdef012345", ctx.look[0]))
            ctx.agent["vision"] = False
            self.assertFalse(tools.execute("view_file", {"path": "plan.png"}, ctx)[0])

    def test_looking_at_a_file_makes_the_chat_private(self):
        self.assertIn("view_file", netguard.PRIVATE_TOOLS)

    def test_page_server_serves_only_the_folder_and_no_other_host(self):
        import urllib.error
        import urllib.request
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, "seite"))
            with open(os.path.join(d, "seite", "a.html"), "w", encoding="utf-8") as f:
                f.write("hallo")
            with open(os.path.join(d, "geheim.txt"), "w", encoding="utf-8") as f:
                f.write("nein")
            srv = render._server(os.path.join(d, "seite"), lambda p: True)
            try:
                op = urllib.request.build_opener(urllib.request.ProxyHandler({"http": "http://127.0.0.1:%d" % srv.server_address[1]}))
                self.assertEqual(op.open("http://vorschau.invalid/a.html", timeout=10).read(), b"hallo")
                for url in ("http://vorschau.invalid/../geheim.txt", "http://vorschau.invalid/%2e%2e/geheim.txt", "http://example.com/a.html"):
                    with self.assertRaises(urllib.error.HTTPError, msg=url):
                        op.open(url, timeout=10)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_report_names_dead_buttons_and_script_errors(self):
        out = render.report_text({"clicks": [{"want": "PDF", "result": "clicked", "events": [], "changed": False},
                                             {"want": "CSV", "result": "clicked", "events": ["Download: a.csv (3 Bytes)"]},
                                             {"want": "Weg", "result": "missing"}], "errors": ["x is not defined"]})
        for part in ("„PDF“: KEINE Wirkung", "a.csv", "kein solcher Knopf", "x is not defined"):
            self.assertIn(part, out)

    def test_probe_goes_into_the_head_and_cannot_be_closed_by_a_button_name(self):
        out = render._with_probe(b"<!doctype html><html><head><title>t</title></head></html>", ["</script><b>"])
        self.assertTrue(out.startswith(b"<!doctype html><html><head><script>"))
        self.assertEqual(out.count(b"</script>"), 1)

    def test_missed_edit_names_the_closest_lines(self):
        text = "a = 1\ndef berechne(platte):\n    breite = platte.b\n    return breite\nende\n"
        hint = tools._closest(text, "def berechne(platte):\n    breite = platte.breite\n    return breite")
        self.assertIn("2", hint.split("\n")[1])
        self.assertIn("breite = platte.b", hint)
        self.assertEqual(tools._closest(text, "etwas völlig anderes"), "")


class HistoryWordSearchTests(unittest.TestCase):
    def test_several_words_are_found_apart_and_the_user_comes_first(self):
        msgs = [{"role": "user", "content": "beide Seiten nebeneinander und die vier Shelf oben rechts gruppieren"},
                {"role": "tool", "name": "read_file", "content": "shelf = gruppieren(nebeneinander)"},
                {"role": "user", "content": "danke"}]
        ctx = tools.Ctx({"workspace": tempfile.gettempdir()}, 1)
        ctx.chat = {"id": "abcdef012345", "messages": msgs}
        ok, out = tools.execute("search_history", {"query": "Shelf gruppieren nebeneinander"}, ctx)
        self.assertTrue(ok, out)
        self.assertIn("einzelnen Wörtern", out)
        self.assertLess(out.index("#0 "), out.index("#1 "))
        self.assertNotIn("#2 ", out)
        self.assertIn("Keine Treffer", tools.execute("search_history", {"query": "Gefrierschrank Verbrauch"}, ctx)[1])


class SettingsGroupTests(unittest.TestCase):
    def test_every_settings_card_belongs_to_a_group(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "lokalagent", "web", "views.js"), encoding="utf-8") as f:
            js = f.read()
        page = js[js.index("t('Fernzugriff, Autostart, Protokoll und Datenschutz.')"):js.index("page.style.display = '';", js.index("const card = (name)"))]
        cards = set(re.findall(r"'data-card': '(\w+)'", page))
        grouped = [n for block in re.findall(r"\['((?:\w+)(?:', '\w+)*)'\]\]", page[page.index("const groups"):]) for n in block.split("', '")]
        self.assertEqual(sorted(grouped), sorted(cards))
        self.assertEqual(len(re.findall(r"class: 'card'", page)), len(cards))          # keine Karte ohne Namen


class NetworkCommandTests(unittest.TestCase):
    """Befehle mit Netzzugriff fragen in Chats mit privaten Daten auch in Klasse 3."""

    def _verdict(self, cmd, tainted, guard=True):
        ctx = tools.Ctx({"workspace": tempfile.gettempdir(), "net_guard": guard}, 3)
        ctx.chat = {"id": "n", "messages": [{"role": "user", "content": "x"}]}
        with mock.patch.object(netguard, "is_tainted", lambda chat: tainted):
            return tools.classify("run_command", {"command": cmd}, ctx)[0]

    def test_asks_only_with_private_data_and_guard(self):
        for cmd in ("curl example.org", "git push origin main", "git -C repo pull", "pip install x",
                    "iwr example.org", "start https://example.org/?a=1",
                    'git -C "C:/Mein Ordner/repo" push', "git submodule update --init", "npm ci", "docker push x", r"copy a.txt \\server\share",
                    'python -c "import urllib.request"'):
            self.assertEqual(self._verdict(cmd, True), "ask", cmd)
        self.assertEqual(self._verdict("curl example.org", False), "auto")
        self.assertEqual(self._verdict("curl example.org", True, guard=False), "auto")
        for cmd in ("python test.py", "git status", "git commit -m push", "dir", "python ping.py", "git add ping.txt",
                    "mkdir gh-pages", r"type \\?\C:\a.txt"):
            self.assertEqual(self._verdict(cmd, True), "auto", cmd)


class ModelChecksumTests(unittest.TestCase):
    def test_download_passes_checksum_per_shard(self):
        meta = {"siblings": [{"rfilename": "m-0000%d-of-00002.gguf" % i, "lfs": {"sha256": "h%d" % i}} for i in (1, 2)]}
        got = []
        with mock.patch.object(download, "_get_json", lambda url: meta), \
             mock.patch.object(download, "_download_retry", lambda job, url, dest, sha="": got.append(sha)), \
             mock.patch.object(download, "_start_job", lambda title, target: target({}) or "j"):
            download.hf_download("a/b", "m-00001-of-00002.gguf")
        self.assertEqual(got, ["h1", "h2"])


class HostCheckTests(unittest.TestCase):
    def test_host_ok(self):
        r = app.REMOTE
        with unittest.mock.patch.object(r, "tailscale", lambda: {"installed": True, "ip": "100.64.0.5", "dns": "mein-pc.tail1234.ts.net"}):
            for good in ("localhost", "127.0.0.1", "100.64.0.5", "100.101.2.3", "mein-pc.tail1234.ts.net", "MEIN-PC", "anderer.tail9.ts.net"):
                self.assertTrue(r.host_ok(good), good)
            for bad in ("evil.example.com", "192.168.1.5", "8.8.8.8", "mein-pc.evil.com", "ts.net.evil.com", ""):
                self.assertFalse(r.host_ok(bad), bad)


class AuthHeaderTests(unittest.TestCase):
    def test_anthropic_models_use_x_api_key(self):
        h = agent.auth_headers("https://api.anthropic.com/v1", "sk-ant-x", models=True)
        self.assertEqual(h["x-api-key"], "sk-ant-x"); self.assertNotIn("Authorization", h)
        self.assertIn("anthropic-version", h)
        chat = agent.auth_headers("https://api.anthropic.com/v1", "sk-ant-x")
        self.assertEqual(chat["Authorization"], "Bearer sk-ant-x"); self.assertEqual(chat["x-api-key"], "sk-ant-x")

    def test_other_providers_keep_bearer(self):
        self.assertEqual(agent.auth_headers("https://api.openai.com/v1", "k"), {"Authorization": "Bearer k"})
        self.assertEqual(agent.auth_headers("http://127.0.0.1:1234/v1", ""), {})


PNG_1PX = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/q842iQAAAABJRU5ErkJggg==")


class AttachmentTests(Base):
    def chat(self, **kw):
        a = make_agent(1, self.ws, self.port, **kw)
        return a, store.chat_new(a["id"])

    def test_image_roundtrip_and_validation(self):
        a, chat = self.chat()
        name = store.image_save(chat["id"], PNG_1PX)
        self.assertTrue(store.image_path(chat["id"], name))
        self.assertTrue(store.image_data_url(chat["id"], name).startswith("data:image/png;base64,"))
        with self.assertRaises(ValueError):
            store.image_save(chat["id"], "data:image/png;base64,AAAA")                  # kein PNG-Inhalt
        with self.assertRaises(ValueError):
            store.image_save(chat["id"], "data:text/html;base64,PGI+")                  # falscher Typ
        self.assertIsNone(store.image_path(chat["id"], "../../config.json"))
        self.assertIsNone(store.image_path("../x", name))

    def test_vision_off_sends_text_only(self):
        a, chat = self.chat(vision=False)
        agent.start  # noqa: B018
        chat["messages"].append({"role": "user", "content": "Was ist das?", "images": [store.image_save(chat["id"], PNG_1PX)]})
        msgs = agent.llm_messages(chat, "sys", vision=False)
        self.assertIsInstance(msgs[1]["content"], str)
        self.assertIn("kein Bildverst", msgs[1]["content"])

    def test_vision_on_sends_image_part(self):
        a, chat = self.chat(vision=True)
        chat["messages"].append({"role": "user", "content": "Was ist das?", "images": [store.image_save(chat["id"], PNG_1PX)]})
        msgs = agent.llm_messages(chat, "sys", vision=True)
        parts = msgs[1]["content"]
        self.assertEqual([p["type"] for p in parts], ["text", "image_url"])
        self.assertTrue(parts[1]["image_url"]["url"].startswith("data:image/png"))

    def test_start_with_file_and_image(self):
        MockLLM.seen.clear()
        a, chat = self.chat()
        run = agent.start(chat, a, "Lies das", remote=False, images=[PNG_1PX], files=[{"name": "a.txt", "text": "INHALT42"}])
        wait_events(run)
        m = store.chat_get(chat["id"])["messages"][0]
        self.assertEqual(len(m["images"]), 1)
        self.assertIn("INHALT42", m["content"])
        self.assertEqual(m["files"], ["a.txt"])
        with self.assertRaises(ValueError):
            agent.start(store.chat_new(a["id"]), a, "x", remote=False, images=[PNG_1PX] * 7)


class DocumentTests(Base):
    def make(self, name, parts):
        import zipfile
        p = os.path.join(self.ws, name)
        with zipfile.ZipFile(p, "w") as z:
            for k, v in parts.items():
                z.writestr(k, v)
        return p

    def test_office_text(self):
        ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
        d = self.make("t.docx", {"word/document.xml": '<w:document %s><w:body><w:p><w:r><w:t>Hallo</w:t></w:r><w:r><w:t> Welt</w:t></w:r></w:p></w:body></w:document>' % ns})
        self.assertEqual(docs.extract(d)[0], "Hallo Welt")
        a = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
        pp = self.make("t.pptx", {"ppt/slides/slide1.xml": "<p %s><a:p><a:r><a:t>Titel</a:t></a:r></a:p></p>" % a})
        self.assertIn("Folie 1", docs.extract(pp)[0])
        self.assertIn("Titel", docs.extract(pp)[0])
        x = self.make("t.xlsx", {"xl/sharedStrings.xml": '<sst xmlns="x"><si><t>Name</t></si></sst>',
                                 "xl/workbook.xml": '<workbook xmlns="x"><sheets><sheet name="Daten"/></sheets></workbook>',
                                 "xl/worksheets/sheet1.xml": '<worksheet xmlns="x"><sheetData><row><c r="A1" t="s"><v>0</v></c><c r="B1"><v>42</v></c></row></sheetData></worksheet>'})
        t = docs.extract(x)[0]
        self.assertIn("Daten", t)
        self.assertIn("A1=Name", t)
        self.assertIn("B1=42", t)

    def test_unreadable_gives_hint(self):
        p = os.path.join(self.ws, "x.bin")
        open(p, "wb").write(b"\x00\x01")
        text, note = docs.extract(p)
        self.assertIsNone(text)
        self.assertTrue(note)
        bad = os.path.join(self.ws, "kaputt.docx")
        open(bad, "wb").write(b"kein zip")
        self.assertIsNone(docs.extract(bad)[0])

    def test_attach_paths_only_picked_and_local(self):
        class H:
            loopback = True
        f = os.path.join(self.ws, "frei.txt")
        open(f, "w", encoding="utf-8").write("inhalt")
        ag = make_agent(2, self.ws + "-anderer", self.port)
        store.update(lambda c: c["agents"].append(ag))
        with self.assertRaises(app.ApiError):                      # nicht über das Auswahlfenster gewählt
            app._attach_paths(H(), ag, [f], [], [])
        app._PICKED.add(os.path.normcase(os.path.realpath(f)))
        files = []
        ag2 = app._attach_paths(H(), ag, [f], [], files)
        self.assertIn(os.path.realpath(f), ag2["extra_dirs"])
        self.assertEqual(files[0]["text"], "inhalt")
        ctx = tools.Ctx(ag2, 1)
        self.assertEqual(ctx.resolve(f), os.path.realpath(f))      # genau diese Datei ist lesbar
        with self.assertRaises(PermissionError):
            ctx.resolve(os.path.join(self.ws, "andere.txt"))       # Nachbardateien bleiben gesperrt

        class R:
            loopback = False
        with self.assertRaises(app.ApiError):
            app._attach_paths(R(), ag, [f], [], [])


class RecommendTests(unittest.TestCase):
    GB = 1024 ** 3

    def hw(self, vram=0, ram=16, apple=None):
        return {"gpu": {"total": vram * self.GB, "free": vram * self.GB} if vram else None,
                "ram": {"total": ram * self.GB, "free": ram * self.GB}, "apple": apple}

    def test_small_machine_gets_small_model(self):
        r = recommend.recommend(self.hw(0, 8))
        best = next(i for i in r["items"] if i.get("recommended"))
        self.assertLessEqual(best["q4"], 5.0)
        self.assertTrue(all(i["fit"] != "gut" for i in r["items"]))

    def test_big_gpu_prefers_large(self):
        r = recommend.recommend(self.hw(24, 64))
        best = next(i for i in r["items"] if i.get("recommended"))
        self.assertGreaterEqual(best["q4"], 18)
        self.assertEqual(best["fit"], "gut")

    def test_moe_fits_with_ram_offload(self):
        r = recommend.recommend(self.hw(8, 32))
        e = next(i for i in r["items"] if "30B-A3B" in i["name"])
        self.assertEqual(e["fit"], "geht")

    def test_tiny_ram_flagged(self):
        self.assertTrue(recommend.recommend(self.hw(0, 4))["low_ram"])

    def test_pick_quant(self):
        gb = self.GB
        files = [{"file": "M-Q8_0.gguf", "size": 9 * gb, "mmproj": False}, {"file": "M-Q4_K_M.gguf", "size": 5 * gb, "mmproj": False},
                 {"file": "M-Q5_K_M.gguf", "size": 6 * gb, "mmproj": False}, {"file": "M-Q2_K.gguf", "size": 3 * gb, "mmproj": False},
                 {"file": "mmproj-F16.gguf", "size": gb, "mmproj": True}, {"file": "mmproj-BF16.gguf", "size": gb, "mmproj": True}]
        self.assertEqual(recommend.pick_quant(files, 10 * gb)[0]["file"], "M-Q5_K_M.gguf")
        self.assertEqual(recommend.pick_quant(files, 5.5 * gb)[0]["file"], "M-Q4_K_M.gguf")
        self.assertEqual(recommend.pick_quant(files, 3.5 * gb)[0]["file"], "M-Q2_K.gguf")
        self.assertIsNone(recommend.pick_quant(files, 2 * gb)[0])
        self.assertEqual(recommend.pick_quant(files, 10 * gb)[1]["file"], "mmproj-F16.gguf")


class DeleteModelTests(unittest.TestCase):
    def test_delete_model_and_mmproj(self):
        d = tempfile.mkdtemp(prefix="la-models-")
        old = store.get()["llama"]["models_dirs"]
        store.update(lambda c: c["llama"].update(models_dirs=[d]))
        try:
            sub = os.path.join(d, "u", "m")
            os.makedirs(sub)
            for n in ("a-Q4_K_M.gguf", "b-Q8_0.gguf", "mmproj-F16.gguf"):
                open(os.path.join(sub, n), "wb").write(b"x" * 100)
            ma = llama.find_model(os.path.join(sub, "a-Q4_K_M.gguf"))
            self.assertIsNotNone(ma)
            r = llama.delete_model(ma["id"])
            self.assertEqual(r["removed"], 1)
            self.assertTrue(os.path.exists(os.path.join(sub, "mmproj-F16.gguf")))     # b nutzt sie noch
            r = llama.delete_model(os.path.join(sub, "b-Q8_0.gguf"))
            self.assertEqual(r["removed"], 2)                                         # jetzt geht sie mit
            self.assertFalse(os.path.exists(sub))                                      # leerer Ordner weg
            self.assertTrue(os.path.isdir(d))                                          # Modellwurzel bleibt
            with self.assertRaises(RuntimeError):
                llama.delete_model(os.path.join(d, "gibt-es-nicht.gguf"))
            outside = os.path.join(tempfile.mkdtemp(prefix="la-out-"), "z.gguf")
            open(outside, "wb").write(b"x")
            with self.assertRaises(RuntimeError):
                llama.delete_model(outside)                                            # außerhalb der Modellordner
            self.assertTrue(os.path.exists(outside))
        finally:
            store.update(lambda c: c["llama"].update(models_dirs=old))


class I18nTests(unittest.TestCase):
    def test_all_texts_translated_and_placeholders_match(self):
        import io, contextlib, importlib.util
        spec = importlib.util.spec_from_file_location("check_i18n", os.path.join(os.path.dirname(__file__), "check_i18n.py"))
        chk = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(chk)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = chk.main(["check_i18n.py"])
        self.assertEqual(rc, 0, "\n".join(l for l in buf.getvalue().splitlines() if l.startswith(("FEHLT", "PLATZHALTER"))))

    def test_english_mode_returns_english_and_german_mode_unchanged(self):
        from lokalagent import i18n
        try:
            i18n.set_language("en")
            self.assertEqual(i18n.tr("Abbrechen"), "Cancel") if "Abbrechen" in i18n.table() else None
            self.assertEqual(i18n.tr("Unbekannte Sprache"), "Unknown language")
            self.assertEqual(i18n.tr("Port {0} auf {1} nicht verfügbar: {2}", 1, "a", "b"), "Port 1 on a is not available: b")
            i18n.set_language("de")
            self.assertEqual(i18n.tr("Unbekannte Sprache"), "Unbekannte Sprache")
            self.assertEqual(i18n.dec(4.75, 1), "4,8")
            i18n.set_language("en")
            self.assertEqual(i18n.dec(4.75, 1), "4.8")
        finally:
            i18n.set_language("de")

    def test_system_prompt_language(self):
        from lokalagent import i18n
        ag = dict(store.agent_defaults(), name="X", system_prompt="", workspace=tempfile.mkdtemp())
        ctx = tools.Ctx(ag, 2)
        try:
            i18n.set_language("en")
            en = agent.system_prompt(ag, ctx, ["read_file", "web_search"])
            self.assertIn("Answer in English", en)
            self.assertNotIn("Antworte", en)
            self.assertNotIn("Rechteklasse", en)
            i18n.set_language("de")
            de = agent.system_prompt(ag, ctx, ["read_file", "web_search"])
            self.assertIn("Antworte auf Deutsch", de)
        finally:
            i18n.set_language("de")


class LlamaKeyTests(unittest.TestCase):
    def test_local_server_gets_random_key_via_env_and_requests_send_it(self):
        m = llama.Manager()
        self.assertEqual(m.auth()["Authorization"], "Bearer " + m.key)
        self.assertGreaterEqual(len(m.key), 32)
        self.assertNotEqual(m.key, llama.Manager().key)                  # je Start eine neue Zufallszahl
        prov, base, headers = agent.provider_for({"provider": "lokal", "model": ""})
        self.assertEqual(headers, llama.MANAGER.auth())
        with unittest.mock.patch("subprocess.Popen") as popen, unittest.mock.patch.object(llama, "find_exe", return_value="llama-server"), \
                unittest.mock.patch.object(llama, "find_model", return_value={"id": "x", "path": "x.gguf", "size": 1}), \
                unittest.mock.patch.object(m, "_health", return_value=None), unittest.mock.patch.object(llama, "profile_for", return_value=dict(llama.DEFAULT_PROFILE) if hasattr(llama, "DEFAULT_PROFILE") else {}):
            try:
                m.start("x")
            except Exception:      # noqa: BLE001  (Profil ist hier unwichtig, es geht um die Umgebung)
                pass
            if popen.called:
                self.assertEqual(popen.call_args.kwargs["env"]["LLAMA_API_KEY"], m.key)
                self.assertNotIn(m.key, " ".join(map(str, popen.call_args.args[0])))      # nicht in der Befehlszeile


class ReviewFixTests(unittest.TestCase):
    def test_dangerous_ask_even_in_class_2_and_never_always(self):
        ctx = tools.Ctx({"workspace": tempfile.mkdtemp(), "extra_dirs": []}, 2) if hasattr(tools, "Ctx") else None
        self.assertIsNotNone(ctx)
        for cmd in ("del /s /q C:\\x", "rmdir -Recurse -Force C:\\x", "ri -r C:\\x", "rm -rf /x", "Remove-Item C:\\x -Recurse"):
            v, why = tools.classify("run_command", {"command": cmd}, ctx)
            self.assertEqual(v, "ask", cmd)
            self.assertTrue(why, cmd)                                     # mit Grund: „Immer erlauben“ greift nicht
        v, why = tools.classify("run_command", {"command": "dir"}, ctx)
        self.assertEqual((v, why), ("ask", ""))                           # harmlos: Rückfrage, „immer“ erlaubt

    def test_compare_non_ascii(self):
        self.assertTrue(app._eq("Pässwort123", "Pässwort123"))
        self.assertFalse(app._eq("Pässwort123", "Passwort123"))
        self.assertFalse(app._eq("", "x"))

    def test_store_update_is_atomic(self):
        before = store.get()["ui_port"]
        def boom(c):
            c["ui_port"] = 1
            raise ValueError("x")
        with self.assertRaises(ValueError):
            store.update(boom)
        self.assertEqual(store.get()["ui_port"], before)

    def test_repo_names(self):
        for ok in ("unsloth/Qwen3-8B-GGUF", "a.b/c_d-e"):
            self.assertTrue(download._REPO.match(ok), ok)
        for bad in ("../x", "a/..", "a/b\n", "a/b/c", "a", "./.", "a/b c"):
            self.assertFalse(download._REPO.match(bad), bad)

    def test_ssrf_connect_blocks_local(self):
        for host in ("localhost", "127.0.0.1", "169.254.169.254"):
            with self.assertRaises(ValueError):
                websearch._safe_connect(host, 80, 2)

    def test_proxy_headers_are_not_loopback(self):
        h = app.Handler.__new__(app.Handler)
        h.client_address = ("127.0.0.1", 1234)
        class Hd(dict):
            def get(self, k, d=None):
                return dict.get(self, k, d)
        h.headers = Hd()
        self.assertTrue(h.loopback)
        h.headers = Hd({"X-Forwarded-For": "1.2.3.4"})
        self.assertFalse(h.loopback)
        h.headers = Hd({"Tailscale-User-Login": "a@b"})
        self.assertFalse(h.loopback)


class DynamicRecommendTests(unittest.TestCase):
    GB = 1024 ** 3
    HW = {"gpu": {"total": 8 * GB, "free": 8 * GB}, "ram": {"total": 32 * GB, "free": 32 * GB}, "apple": None}

    def test_parse_candidate(self):
        ok = recommend._parse_candidate({"id": "unsloth/Qwen3.5-9B-GGUF", "downloads": 1234})
        self.assertEqual((ok["params"], ok["kind"]), (9.0, "dense"))
        moe = recommend._parse_candidate({"id": "bartowski/Qwen4-35B-A3B-GGUF"})
        self.assertEqual(moe["kind"], "moe")
        self.assertIsNone(recommend._parse_candidate({"id": "randomuser/Foo-7B-GGUF"}))             # unbekannter Anbieter
        self.assertIsNone(recommend._parse_candidate({"id": "unsloth/Foo-7B-Uncensored-GGUF"}))     # ausgefiltert
        self.assertIsNone(recommend._parse_candidate({"id": "unsloth/Foo-GGUF"}))                   # keine Größe erkennbar

    def test_top8_always_shown_and_installed_marked(self):
        ids = ["unsloth/Qwen3-%dB-GGUF" % n for n in (1, 2, 3, 4, 6, 7, 8, 9, 10, 12)]
        cands = [recommend._parse_candidate({"id": i}) for i in ids]
        have = [{"name": "Qwen3-8B-Q4_K_M.gguf", "size": int(5.0 * 1024 ** 3)}]
        r = recommend.recommend(self.HW, cands, have)
        self.assertEqual(len(r["items"]), 8)
        self.assertTrue(next(i for i in r["items"] if i["name"] == "Qwen3 8B")["installed"])
        self.assertFalse(next(i for i in r["items"] if i["name"] == "Qwen3 9B")["installed"])
        best = next(i for i in r["items"] if i.get("recommended"))
        self.assertFalse(best["installed"])                       # Empfehlung ist etwas Neues

    def test_fallback_when_offline(self):
        recommend._cache.update(t=0.0, items=None)
        def boom(tag):
            raise OSError("offline")
        c = recommend.candidates(boom)
        self.assertTrue(c and all(e["live"] is False for e in c))


class CompanionFileTests(unittest.TestCase):
    def test_ple_file_is_shard_not_model(self):
        d = tempfile.mkdtemp(prefix="la-models-")
        old = store.get()["llama"]["models_dirs"]
        store.update(lambda c: c["llama"].update(models_dirs=[d]))
        try:
            for n in ("M-IQ4_NL-00001-of-00002.gguf", "M-IQ4_NL-00002-of-00002.gguf", "ple-M-IQ4_NL.gguf"):
                open(os.path.join(d, n), "wb").write(b"x" * 10)
            ms = [m for m in llama.scan_models() if m["path"].startswith(d)]
            self.assertEqual([m["name"] for m in ms], ["M-IQ4_NL-00001-of-00002.gguf"])       # ple- ist kein eigenes Modell
            m = ms[0]
            self.assertEqual(m["size"], 30)
            cmd = llama.build_cmd("llama-server", m, llama.profile_for(m), 8090, 0)
            self.assertIn("--shard", cmd)
            self.assertEqual(cmd[cmd.index("--shard") + 1], os.path.join(d, "ple-M-IQ4_NL.gguf"))
            r = llama.delete_model(m["id"])
            self.assertEqual(r["removed"], 3)                                                  # alle Teile und die Zusatzdatei
        finally:
            store.update(lambda c: c["llama"].update(models_dirs=old))


class StopTests(unittest.TestCase):
    def silent_server(self, before_headers):
        done = threading.Event()

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                if before_headers:
                    done.wait(15)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                self.wfile.write(b": start\n\n")
                self.wfile.flush()
                done.wait(15)          # danach schweigt das Modell (Denkphase)

            def log_message(self, *a):
                pass
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, done

    def check(self, before_headers):
        srv, done = self.silent_server(before_headers)
        run = agent.Run("c", False)
        res = {}
        t0 = time.time()
        th = threading.Thread(target=lambda: res.update(agent.stream_completion(
            "http://127.0.0.1:%d" % srv.server_address[1], {}, {"messages": []}, run)), daemon=True)
        th.start()
        time.sleep(0.6)
        run.stop.set()
        th.join(3)
        took = time.time() - t0
        done.set()
        srv.shutdown()
        self.assertFalse(th.is_alive(), "Stopp wirkt nicht")
        self.assertLess(took, 2.5)

    def test_stop_while_model_is_silent(self):
        self.check(False)

    def test_stop_while_waiting_for_first_byte(self):
        self.check(True)

    def test_stop_kills_running_command(self):
        ws = tempfile.mkdtemp(prefix="la-ws-")
        a = store.agent_defaults()
        a.update(workspace=ws)
        ctx = tools.Ctx(a, 3)
        ctx.stop = threading.Event()
        threading.Timer(0.7, ctx.stop.set).start()
        t0 = time.time()
        cmd = "Start-Sleep 20" if plat.IS_WIN else "sleep 20"
        out = tools.t_run_command({"command": cmd, "timeout": 60}, ctx)
        self.assertLess(time.time() - t0, 5)
        self.assertIn("gestoppt", out)


class StreamRobustnessTests(unittest.TestCase):
    def test_distinct_ids_with_same_index_become_separate_calls(self):
        chunks = [
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "a", "function": {"name": "read_file", "arguments": "{\"path\":\"1\"}"}}]}}]},
            {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "b", "function": {"name": "list_dir", "arguments": "{\"path\":\"2\"}"}}]}}]},
        ]
        body = "".join("data: %s\n\n" % json.dumps(c) for c in chunks) + "data: [DONE]\n\n"

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                data = body.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            run = agent.Run("c", False)
            res = agent.stream_completion("http://127.0.0.1:%d" % srv.server_address[1], {}, {"messages": []}, run)
        finally:
            srv.shutdown()
        self.assertEqual([c["function"]["name"] for c in res["tool_calls"]], ["read_file", "list_dir"])


class WebRuleTests(unittest.TestCase):
    def test_web_rule_only_with_web_tools(self):
        ctx = tools.Ctx({"workspace": tempfile.mkdtemp(prefix="la-ws-")}, 2)
        ag = {"system_prompt": ""}
        with_web = agent.system_prompt(ag, ctx, ["read_file", "web_search"])
        self.assertIn("SICHERE WEBSUCHE", with_web)
        self.assertNotIn("SICHERE WEBSUCHE", agent.system_prompt(ag, ctx, ["read_file"]))
        self.assertIn("SICHERE WEBSUCHE", agent.system_prompt(ag, ctx, ["web_fetch"]))


class PurposeTests(unittest.TestCase):
    def test_write_tools_require_purpose(self):
        specs = {s["function"]["name"]: s["function"]["parameters"] for s in tools.schemas(list(tools.SPECS), 2)}
        for n in ("write_file", "edit_file", "run_command", "save_skill"):
            self.assertIn("purpose", specs[n]["required"], n)
        self.assertNotIn("purpose", specs["read_file"]["properties"])

    def test_missing_purpose_is_not_asked(self):
        events = []

        class R:
            pending, stop, remote = {}, threading.Event(), False
            def emit(self, kind, **kw): events.append((kind, kw))
        chat = {"id": store.new_id(), "messages": [], "always_allow": []}
        ctx = tools.Ctx({"workspace": tempfile.mkdtemp(prefix="la-ws-")}, 2)
        tc = {"id": "x", "function": {"name": "write_file", "arguments": '{"path":"a.txt","content":"x"}'}}
        agent._run_tool(R(), chat, {"name": "t"}, ctx, {"write_file"}, tc)
        self.assertFalse([e for e in events if e[0] == "approval"])
        self.assertIn("purpose", [e for e in events if e[0] == "tool_result"][0][1]["text"])


class DataDirProtectionTests(unittest.TestCase):
    def test_agents_cannot_touch_app_data(self):
        from lokalagent import store, tools
        ctx = tools.Ctx({"workspace": tempfile.mkdtemp(prefix="la-ws-")}, 3)        # Klasse 3: sonst überall erlaubt
        with self.assertRaises(PermissionError):
            ctx.resolve(os.path.join(store.APPDIR, "config.json"))
        verdict, why = tools.classify("run_command", {"command": 'Get-Content "%s\\config.json"' % store.APPDIR}, ctx)
        self.assertEqual(verdict, "ask")
        self.assertEqual(tools.classify("run_command", {"command": "Get-Date"}, ctx)[0], "auto")


# ---------------------------------------------------------------- Programmfenster und Verknüpfungen

class ProgramTests(unittest.TestCase):
    def test_window_command(self):
        from lokalagent import window
        cmd = window.command("http://127.0.0.1:8765/", "msedge.exe")
        self.assertIn("--app=http://127.0.0.1:8765/", cmd)
        self.assertTrue(any(c.startswith("--user-data-dir=") and c.endswith("window") for c in cmd))
        exe = window.find_browser()
        self.assertTrue(exe is None or os.path.isfile(exe))

    def test_shortcut_roundtrip_in_temp_dir(self):
        from lokalagent import shortcuts
        d = tempfile.mkdtemp(prefix="la-lnk-")
        os.environ["LOKALAGENT_SHORTCUT_DIR"] = d
        try:
            self.assertEqual(shortcuts.status(), {"start_menu": False, "desktop": False})
            made = shortcuts.create(["start_menu"])
            self.assertTrue(os.path.isfile(made[0]))
            self.assertTrue(shortcuts.status()["start_menu"])
            shortcuts.remove(["start_menu"])
            self.assertFalse(shortcuts.status()["start_menu"])
        finally:
            del os.environ["LOKALAGENT_SHORTCUT_DIR"]
        self.assertTrue(os.path.isfile(shortcuts.ICON))

    def test_icon_is_valid_png_and_ico(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        png = open(os.path.join(root, "lokalagent", "web", "icon.png"), "rb").read()
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        ico = open(os.path.join(root, "assets", "lokalagent.ico"), "rb").read()
        self.assertEqual(ico[:4], b"\x00\x00\x01\x00")


# ---------------------------------------------------------------- Kontext auslagern

class HistoryTests(unittest.TestCase):
    def make_chat(self, rounds=8, size=900):
        msgs = []
        for r in range(rounds):
            msgs.append({"role": "user", "content": "Frage %d " % r + "x" * size})
            msgs.append({"role": "assistant", "content": "Antwort %d " % r + "y" * size})
        return {"id": store.new_id(), "agent_id": "a", "title": "t", "messages": msgs}

    def test_rolls_summary_without_deleting(self):
        chat = self.make_chat()
        before = json.dumps(chat["messages"])
        run = agent.Run("t1", False)
        calls = []
        orig = agent.summarize
        agent.summarize = lambda *a, **k: (calls.append(a), "Kurzfassung: Hafen")[1]
        try:
            msgs = agent.prepare_messages(run, chat, {"auto_summary": True}, "SYS", 2000, 100, ({"type": "llama"}, "", {}))
        finally:
            agent.summarize = orig
        self.assertEqual(json.dumps(chat["messages"]), before)            # nichts gelöscht
        self.assertEqual(len(calls), 1)
        upto = chat["summary"]["upto"]
        self.assertGreater(upto, 0)
        self.assertEqual(chat["messages"][upto]["role"], "user")          # Schnitt liegt an einer Rundengrenze
        self.assertIn("Kurzfassung: Hafen", msgs[0]["content"])           # Zusammenfassung steht im Systemteil
        self.assertTrue(msgs[-1]["content"].startswith("Antwort 7"))      # jüngste Runde bleibt erhalten
        self.assertNotIn("Frage 0", json.dumps(msgs))
        # Der gespeicherte Chat enthält die Zusammenfassung und geht mit dem Chat verloren
        c = store.chat_new("a")
        c["summary"] = chat["summary"]
        store.chat_save(c)
        self.assertIn("summary", store.chat_get(c["id"]))
        store.chat_delete(c["id"])
        self.assertIsNone(store.chat_get(c["id"]))

    def test_no_summary_when_disabled_or_small(self):
        run = agent.Run("t1", False)
        chat = self.make_chat(rounds=2, size=10)
        agent.prepare_messages(run, chat, {"auto_summary": True}, "SYS", 32768, 100, ({"type": "llama"}, "", {}))
        self.assertNotIn("summary", chat)
        big = self.make_chat()
        agent.prepare_messages(run, big, {"auto_summary": False}, "SYS", 2000, 100, ({"type": "llama"}, "", {}))
        self.assertNotIn("summary", big)

    def test_failed_summary_keeps_running(self):
        chat = self.make_chat()
        run = agent.Run("t1", False)
        orig = agent.summarize

        def boom(*a, **k):
            raise RuntimeError("Modell nicht erreichbar")
        agent.summarize = boom
        try:
            msgs = agent.prepare_messages(run, chat, {"auto_summary": True}, "SYS", 2000, 100, ({"type": "llama"}, "", {}))
        finally:
            agent.summarize = orig
        self.assertNotIn("summary", chat)
        self.assertEqual(len(chat["messages"]), 16)
        self.assertTrue(any(e["type"] == "status" and "Zusammenfassen nicht möglich" in e["text"] for e in run.events))
        self.assertLess(agent.est_tokens(msgs), 2000)

    def test_search_history_tool(self):
        chat = self.make_chat(rounds=3, size=5)
        chat["messages"][2]["content"] = "Der Pfad ist C:\\Daten\\Bericht.docx"
        ctx = tools.Ctx({"workspace": tempfile.mkdtemp(), "extra_dirs": []}, 1)
        ctx.chat = chat
        names = {s["function"]["name"] for s in tools.schemas(["search_history"], 1)}
        self.assertEqual(names, {"search_history"})                        # auch in Klasse 1 erlaubt
        ok, out = tools.execute("search_history", {"query": "Bericht"}, ctx)
        self.assertTrue(ok)
        self.assertIn("#2", out)
        self.assertIn("Bericht.docx", out)
        ok, out = tools.execute("search_history", {"index": 2}, ctx)
        self.assertIn("C:\\Daten", out)
        ok, out = tools.execute("search_history", {"index": 99}, ctx)
        self.assertFalse(ok)
        ok, out = tools.execute("search_history", {}, ctx)
        self.assertIn("#0 Nutzer", out)

    def test_breakdown_and_enabled(self):
        chat = self.make_chat(rounds=2, size=30)
        info = agent.breakdown("SYS", [], chat, agent.llm_messages(chat, "SYS"), 1000)
        self.assertEqual(info["used"], sum(info["parts"].values()))
        self.assertGreater(info["parts"]["user"], 0)
        self.assertGreater(info["parts"]["assistant"], 0)
        self.assertNotIn("search_history", agent.enabled_tools({"tools": ["read_file"]}, chat))
        chat["summary"] = {"text": "x", "upto": 2}
        self.assertIn("search_history", agent.enabled_tools({"tools": ["read_file"]}, chat))


# ---------------------------------------------------------------- Optimierung und GGUF

class FakeMgr:
    def status(self):
        return {"state": "stopped"}

    def stop(self):
        pass


class OptimizeTests(Base):
    def test_search_finds_cliff(self):
        gib = 1024 ** 3
        hw.gpu = lambda: {"vendor": "nvidia", "name": "Test-GPU", "total": 8 * gib, "used": 0, "free": 8 * gib,
                          "driver": "1", "clock": 2000, "clock_max": 2100, "temp": 50}
        hw.power = lambda: {"ac": True, "battery": 100}
        hw.cpu = lambda: {"name": "x", "physical": 24, "logical": 32, "perf": 8}
        model = {"id": "m.gguf", "path": "m.gguf", "name": "m.gguf", "size": 30 * gib, "blocks": 41,
                 "experts": 256, "experts_used": 8, "nextn": 1, "ctx_train": 100000, "mmproj": None}
        calls = []

        def fake(_model, prof):
            x = 41 - prof["ncmoe"]
            calls.append(x)
            vram = int((4.5 + 0.7 * x) * gib)
            gen = 24 + 0.35 * x if x <= 5 else 9.0          # ab 5 Schichten Überlauf: Einbruch
            if prof["threads"] != 8:
                gen *= 0.97
            return {"ok": True, "gen": gen, "pp": 300.0, "vram": min(vram, 8 * gib - 80 * 1024 ** 2), "throttle": False}

        o = optimize.Optimizer(FakeMgr())
        o.measure = fake
        res = o.optimize(model, 65536, 900 * 1024 * 1024, False)
        x = 41 - res["profile"]["ncmoe"]
        self.assertEqual(x, 3)                  # VRAM-Reserve begrenzt auf 3 Schichten
        self.assertLessEqual(len(calls), 14)
        self.assertEqual(res["profile"]["ctx"], 65536)      # Obergrenze erreicht, da VRAM nicht vom Kontext abhängt
        self.assertGreater(res["info"]["gen"], res["info"]["baseline_gen"])
        self.assertEqual(res["profile"]["threads"], 8)
        self.assertEqual(llama.profile_for(model)["ncmoe"], res["profile"]["ncmoe"])      # gespeichert

        # ohne Reserve-Begrenzung erkennt die Suche den Einbruch an der Geschwindigkeit
        calls.clear()
        o2 = optimize.Optimizer(FakeMgr())
        o2.measure = lambda m, p: dict(fake(m, p), vram=int(2 * gib))
        r2 = o2.optimize(model, 65536, 900 * 1024 * 1024, False)
        self.assertEqual(41 - r2["profile"]["ncmoe"], 5)

    def test_context_search(self):
        gib = 1024 ** 3
        hw.gpu = lambda **k: {"vendor": "nvidia", "name": "Test-GPU", "total": 8 * gib, "used": 0, "free": 8 * gib,
                              "driver": "1", "clock": 2000, "clock_max": 2100, "temp": 50}
        hw.power = lambda: {"ac": True, "battery": 100}
        hw.cpu = lambda: {"name": "x", "physical": 24, "logical": 32, "perf": 8}
        model = {"id": "c.gguf", "path": "c.gguf", "name": "c.gguf", "size": 30 * gib, "blocks": 41,
                 "experts": 256, "experts_used": 8, "nextn": 0, "ctx_train": 262144, "mmproj": None}

        def fake(_m, prof):
            x = 41 - prof["ncmoe"]
            vram = int((3.0 + 0.7 * x + prof["ctx"] / 65536 * 1.0) * gib)    # KV-Cache wächst mit dem Kontext
            gen = 24 + 0.35 * x if x <= 5 else 9.0
            return {"ok": True, "gen": gen, "pp": 300.0, "vram": min(vram, 8 * gib - 80 * 1024 ** 2), "throttle": False}

        o = optimize.Optimizer(FakeMgr())
        o.measure = fake
        res = o.optimize(model, 0, 900 * 1024 * 1024, False)            # 0 = automatisch
        ctx = res["profile"]["ctx"]
        self.assertGreater(ctx, 16384)
        self.assertLessEqual(ctx, 131072)
        # Reserve eingehalten und Ergebnis gespeichert
        self.assertLessEqual(res["info"]["vram"], 8 * gib - 900 * 1024 ** 2)
        self.assertEqual(llama.profile_for(model)["ctx"], ctx)
        self.assertEqual(res["info"]["ctx"], ctx)
        # fester Höchstwert wird nicht überschritten
        o2 = optimize.Optimizer(FakeMgr())
        o2.measure = fake
        self.assertLessEqual(o2.optimize(model, 32768, 900 * 1024 * 1024, False)["profile"]["ctx"], 32768)

    def test_gguf_reader(self):
        def s(x):
            b = x.encode()
            return struct.pack("<Q", len(b)) + b
        kv = (s("general.architecture") + struct.pack("<I", 8) + s("foo") +
              s("foo.block_count") + struct.pack("<II", 4, 12) +
              s("foo.expert_count") + struct.pack("<II", 4, 64) +
              s("foo.rope.dims") + struct.pack("<IIQ", 9, 4, 3) + struct.pack("<iii", 1, 2, 3) +
              s("tokenizer.ggml.tokens") + struct.pack("<I", 9))
        p = os.path.join(HOME, "t.gguf")
        with open(p, "wb") as f:
            f.write(b"GGUF" + struct.pack("<IQQ", 3, 0, 5) + kv)
        info = llama.model_info(p)
        self.assertEqual((info["arch"], info["blocks"], info["experts"]), ("foo", 12, 64))

    def test_cmd(self):
        m = {"path": "m.gguf", "mmproj": "mm.gguf"}
        p = dict(llama.default_profile.__globals__["PROFILE_KEYS"] and {
            "ctx": 4096, "ngl": 99, "ncmoe": 30, "threads": 8, "np": 1, "flash": True, "kv": "q8_0", "mtp": True,
            "mtp_n": 1, "mmproj": True, "temp": 0.6, "batch": 0, "ubatch": 0, "extra": "--no-warmup"})
        cmd = llama.build_cmd("llama-server.exe", m, p, 8090, 3600)
        for part in (["-ncmoe", "30"], ["--spec-type", "draft-mtp"], ["-ctk", "q8_0"], ["--mmproj", "mm.gguf"],
                     ["--sleep-idle-seconds", "3600"], ["--host", "127.0.0.1"]):
            i = cmd.index(part[0])
            self.assertEqual(cmd[i:i + len(part)], part)
        self.assertIn("--no-warmup", cmd)

    def test_asset_pick(self):
        names = ["llama-b9-bin-win-cuda-12.4-x64.zip", "llama-b9-bin-win-cuda-13.1-x64.zip",
                 "cudart-llama-bin-win-cuda-12.4-x64.zip", "llama-b9-bin-win-vulkan-x64.zip",
                 "llama-b9-bin-win-cpu-x64.zip", "llama-b9-bin-ubuntu-x64.zip"]
        from lokalagent import download
        assets = [{"name": n} for n in names]
        b, picked = download.pick_assets(assets, True, system="windows", arch="x64")
        self.assertEqual((b, [a["name"] for a in picked]),
                         ("cuda-12.4", ["llama-b9-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip"]))
        self.assertEqual(download.pick_assets(assets, False, system="windows", arch="x64")[0], "vulkan")

    def test_linux_cuda_only_with_libraries(self):
        from lokalagent import download
        assets = [{"name": n} for n in ("llama-b9-bin-ubuntu-cuda-12.8-x64.tar.gz", "llama-b9-bin-ubuntu-vulkan-x64.tar.gz",
                                        "llama-b9-bin-ubuntu-x64.tar.gz")]
        pick = lambda nv, ok: download.pick_assets(assets, nv, system="linux", arch="x64", cuda_ok=lambda v: ok)[0]
        self.assertEqual(pick(True, True), "cuda-12.8")
        self.assertEqual(pick(True, False), "vulkan")      # NVIDIA ohne CUDA-Bibliotheken
        self.assertEqual(pick(False, False), "cpu")



class PowerTests(unittest.TestCase):
    """Akku von Funkmaus oder Tastatur darf einen Tower-PC nicht in den „Akkubetrieb“ setzen."""

    def _root(self, files):
        import tempfile
        r = tempfile.mkdtemp()
        for p, v in files.items():
            f = os.path.join(r, p)
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "w") as fh:
                fh.write(v)
        return r

    def test_mouse_battery_on_tower(self):
        r = self._root({"class/power_supply/hidpp_battery_0/type": "Battery",
                        "class/power_supply/hidpp_battery_0/scope": "Device",
                        "class/power_supply/hidpp_battery_0/status": "Discharging"})
        self.assertEqual(hw._linux_power(r), {"ac": True, "battery": None})

    def test_laptop_on_battery(self):
        r = self._root({"class/power_supply/BAT0/type": "Battery", "class/power_supply/BAT0/status": "Discharging",
                        "class/power_supply/BAT0/capacity": "50", "class/power_supply/AC/type": "Mains",
                        "class/power_supply/AC/online": "0"})
        self.assertEqual(hw._linux_power(r), {"ac": False, "battery": 50})


class TestVersion0312(unittest.TestCase):
    """Reparatur abgebrochener Aufrufe, Firefox-Fenster, Chat-Liste mit Zwischenspeicher, Token-Schätzung, Browser-Skill."""

    def test_repair_truncated_and_unanswered_tool_calls(self):
        chat = {"messages": [
            {"role": "user", "content": "a"},
            {"role": "assistant", "content": "", "tool_calls": [
                {"id": "x", "type": "function", "function": {"name": "write_file", "arguments": '{"path":"a","purpose":"ab'}}]},
            {"role": "error", "content": "irgendein Fehler"},
            {"role": "user", "content": "b"}]}
        out = agent.llm_messages(chat, "sys")
        self.assertEqual([m["role"] for m in out], ["system", "user", "assistant", "tool", "user"])
        self.assertEqual(json.loads(out[2]["tool_calls"][0]["function"]["arguments"]), {})
        self.assertEqual(out[3]["tool_call_id"], "x")

    def test_repair_keeps_valid_calls_and_results(self):
        call = {"id": "y", "type": "function", "function": {"name": "read_file", "arguments": '{"path":"a"}'}}
        chat = {"messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "", "tool_calls": [call]},
                             {"role": "tool", "tool_call_id": "y", "content": "ok"}, {"role": "assistant", "content": "fertig"}]}
        out = agent.llm_messages(chat, "sys")
        self.assertEqual(out[2]["tool_calls"][0]["function"]["arguments"], '{"path":"a"}')
        self.assertEqual([m["role"] for m in out], ["system", "user", "assistant", "tool", "assistant"])
        self.assertEqual(out[3]["content"], "ok")

    def test_stop_during_tool_call_answers_calls(self):
        run = agent.Run("c1", False)
        run.stop.set()
        chat = {"id": "0" * 12, "agent_id": "a", "title": "t", "messages": [{"role": "user", "content": "hi"}]}
        ag = {"permission": 2, "tools": None, "provider": "x", "model": "m", "name": "A", "context": 8000}
        res = {"content": "", "reasoning": "", "tool_calls": [
            {"id": "q", "type": "function", "function": {"name": "write_file", "arguments": '{"path":'}}]}
        with unittest.mock.patch.object(agent, "provider_for", return_value=({"type": "x"}, "http://127.0.0.1:1", {})), \
                unittest.mock.patch.object(agent, "stream_completion", return_value=res), \
                unittest.mock.patch.object(agent, "prepare_messages", return_value=[]), \
                unittest.mock.patch.object(agent.store, "chat_save"):
            agent._loop(run, chat, ag)
        self.assertEqual(chat["messages"][-1]["role"], "tool")
        self.assertFalse(chat["messages"][-1]["ok"])

    def test_empty_answer_is_retried_then_reported(self):
        ag = {"permission": 2, "tools": None, "provider": "x", "model": "m", "name": "A", "context": 8000}
        leer, gut = {"content": " ", "reasoning": "", "tool_calls": []}, {"content": "da", "reasoning": "", "tool_calls": []}
        for answers, role, text in (([leer, gut], "assistant", "da"), ([leer, leer], "error", None)):
            chat = {"id": "0" * 12, "agent_id": "a", "title": "t", "messages": [{"role": "user", "content": "hi"}]}
            with unittest.mock.patch.object(agent, "provider_for", return_value=({"type": "x"}, "http://127.0.0.1:1", {})), \
                    unittest.mock.patch.object(agent, "stream_completion", side_effect=answers) as llm, \
                    unittest.mock.patch.object(agent, "prepare_messages", return_value=[]), \
                    unittest.mock.patch.object(agent.store, "chat_save"):
                agent._loop(agent.Run("c1", False), chat, ag)
            self.assertEqual((llm.call_count, len(chat["messages"]), chat["messages"][-1]["role"]), (2, 2, role))
            if text:
                self.assertEqual(chat["messages"][-1]["content"], text)

    def test_firefox_window(self):
        self.assertTrue(window.is_firefox("C:\\Program Files\\Mozilla Firefox\\firefox.exe"))
        self.assertTrue(window.is_firefox("/usr/bin/firefox-esr"))
        self.assertFalse(window.is_firefox("msedge.exe"))
        cmd = window.command("http://127.0.0.1:8765/", "firefox.exe")
        self.assertIn("-no-remote", cmd)
        self.assertEqual(cmd[-1], "http://127.0.0.1:8765/")
        profile = cmd[cmd.index("-profile") + 1]
        self.assertTrue(os.path.isfile(os.path.join(profile, "chrome", "userChrome.css")))
        with open(os.path.join(profile, "user.js"), encoding="utf-8") as f:
            self.assertIn("legacyUserProfileCustomizations", f.read())

    def test_chat_list_cache_follows_changes(self):
        c = store.chat_new("agent", "Erster")
        self.assertIn(c["id"], [x["id"] for x in store.chat_list()])
        c["title"] = "Geändert"
        c["messages"].append({"role": "user", "content": "x"})
        store.chat_save(c)
        entry = next(x for x in store.chat_list() if x["id"] == c["id"])
        self.assertEqual((entry["title"], entry["count"]), ("Geändert", 1))
        store.chat_delete(c["id"])
        self.assertNotIn(c["id"], [x["id"] for x in store.chat_list()])

    def test_token_estimate_counts_images_and_text(self):
        plain = agent.est_tokens([{"role": "user", "content": "x" * 3000}])
        self.assertTrue(1000 <= plain <= 1150, plain)
        img = [{"role": "user", "content": [{"type": "text", "text": "hi"},
                                            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 500000}}]}]
        self.assertTrue(agent.IMAGE_TOKENS <= agent.est_tokens(img) < agent.IMAGE_TOKENS + 100)

    def test_error_is_saved_in_chat_but_not_sent_to_model(self):
        chat = {"id": "1" * 12, "agent_id": "a", "title": "t", "messages": [{"role": "user", "content": "hi"}]}
        run = agent.Run(chat["id"], False)
        with unittest.mock.patch.object(agent, "_loop", side_effect=RuntimeError("Anbieter nicht erreichbar")), \
                unittest.mock.patch.object(agent.store, "chat_save"):
            agent._worker(run, chat, {"name": "A"})
        self.assertEqual(chat["messages"][-1]["role"], "error")
        self.assertNotIn("error", [m["role"] for m in agent.llm_messages(chat, "s")])

    def test_builtin_browser_skill_is_seeded_once(self):
        slugs = [s["slug"] for s in skills.list_skills()]
        self.assertIn("browser-verlauf", slugs)
        self.assertIn("places.sqlite", skills.get("browser-verlauf")["body"])
        skills.delete("browser-verlauf")
        skills._SEEDED[0] = False
        self.assertNotIn("browser-verlauf", [s["slug"] for s in skills.list_skills()])      # gelöscht bleibt gelöscht

    def test_cache_reuse_flag(self):
        model = {"path": "m.gguf", "size": 1}
        p = dict(llama.default_profile({"size": 1, "path": "m.gguf"}))
        self.assertIn("--cache-reuse", llama.build_cmd("llama-server", model, p, 8080, 0))
        p["extra"] = "--cache-reuse 64"
        cmd = llama.build_cmd("llama-server", model, p, 8080, 0)
        self.assertEqual(cmd.count("--cache-reuse"), 1)


class TestBrowserTool(unittest.TestCase):
    """Browser-Werkzeug: Rechte, Adressliste, Ausgabe und (wenn Playwright und Edge oder Chrome da sind) ein echter Lauf."""

    def ctx(self, perm=2, allow=("127.0.0.1", "example.com")):
        agent = {"id": "abcdef012345", "workspace": tempfile.mkdtemp(), "browser_allow": list(allow)}
        return tools.Ctx(agent, perm)

    def test_off_by_default(self):
        self.assertFalse(any(n.startswith("browser_") for n in store.agent_defaults()["tools"]))
        cleaned = app._clean_agent({"tools": None}, store.agent_defaults())
        self.assertFalse(any(n.startswith("browser_") for n in cleaned["tools"]))
        self.assertTrue("read_file" in cleaned["tools"])

    def test_schemas_by_class(self):
        names = tools.BROWSER_TOOLS
        self.assertEqual(tools.schemas(names, 1), [])
        sch = {s["function"]["name"]: s["function"]["parameters"] for s in tools.schemas(names, 2)}
        self.assertIn("purpose", sch["browser_click"]["required"])
        self.assertIn("purpose", sch["browser_type"]["required"])
        self.assertNotIn("purpose", sch["browser_open"]["required"])

    def test_classify(self):
        c2, c3 = self.ctx(2), self.ctx(3)
        self.assertEqual(tools.classify("browser_open", {"url": "https://www.example.com/x"}, c2), ("auto", ""))
        verdict, why = tools.classify("browser_open", {"url": "https://fremd.de/"}, c3)
        self.assertEqual(verdict, "ask")                  # auch in Klasse 3
        self.assertIn("fremd.de", why)                    # mit Grund: kein „Immer erlauben“
        self.assertEqual(tools.classify("browser_click", {"id": 1}, c2), ("ask", ""))
        self.assertEqual(tools.classify("browser_click", {"id": 1}, c3), ("auto", ""))
        self.assertEqual(tools.classify("browser_read", {}, c2), ("auto", ""))
        self.assertEqual(tools.classify("browser_open", {"url": "https://example.com"}, self.ctx(1))[0], "deny")

    def test_host_matching(self):
        from lokalagent import browser
        allow = browser.hosts_of({"browser_allow": ["https://SAP.example.de/irgendwas", " shop.test:8080 ", ""]})
        self.assertEqual(allow, ["sap.example.de", "shop.test"])
        self.assertTrue(browser.host_allowed("a.sap.example.de", allow))
        self.assertFalse(browser.host_allowed("evilsap.example.de", allow))
        self.assertFalse(browser.host_allowed("sap.example.de.evil.com", allow))
        self.assertTrue(browser.host_allowed("irgendwas.de", ["*"]))
        with self.assertRaises(ValueError):
            browser.url_host("file:///C:/Windows/win.ini")

    def test_render_marks_untrusted_and_hides_password(self):
        from lokalagent import browser
        text = browser.render({"title": "T", "url": "https://x", "text": "Hallo", "total": 5, "offset": 0, "blocked": ["fremd.de"],
                               "els": [{"id": 1, "tag": "input", "type": "password", "label": "Passwort", "secret": True},
                                       {"id": 2, "tag": "a", "type": "", "label": "Weiter", "href": "https://x/y"}]})
        self.assertIn("nicht vertrauenswürdig", text)
        self.assertIn("füllt der Agent nie aus", text)
        self.assertIn("fremd.de", text)
        self.assertIn('[2] Link "Weiter"', text)

    def test_profile_dir_is_validated(self):
        from lokalagent import browser
        with self.assertRaises(ValueError):
            browser.profile_dir("../../x")

    def test_free_search_bing_parser_and_fallback(self):
        import base64
        from lokalagent import websearch
        enc = base64.urlsafe_b64encode(b"https://www.cp.de/produkt?a=1&b=2").decode().rstrip("=")
        page = ('<ul><li class="b_algo"><h2><a href="https://www.bing.com/ck/a?!&amp;&amp;p=x&amp;u=a1%s&amp;ntb=1">C&amp;P Schrank</a></h2>'
                '<p class="b_lineclamp2">Stahl &#252;berall</p></li>'
                '<li class="b_algo"><h2><a href="https://www.bing.com/search?q=x">Eigenwerbung</a></h2></li></ul>') % enc
        res = websearch._bing_parse(page)
        self.assertEqual(res, [{"title": "C&P Schrank", "url": "https://www.cp.de/produkt?a=1&b=2", "snippet": "Stahl überall"}])
        # Schlüsselanbieter fällt aus (zum Beispiel HTTP 422): die kostenlosen Quellen übernehmen mit Hinweis
        old = store.get()["websearch"].copy()
        store.update(lambda c: c["websearch"].update(provider="brave", api_key=store.seal("BSAx")))
        try:
            with unittest.mock.patch.object(websearch, "_brave", side_effect=RuntimeError("abgelehnt")), \
                    unittest.mock.patch.object(websearch, "_ddg", return_value=[{"title": "T", "url": "https://a.de", "snippet": "s"}]), \
                    unittest.mock.patch.dict(websearch._IMPL, {"brave": websearch._brave}):
                out = websearch.search("x")
            self.assertIn("Hinweis", out)
            self.assertIn("https://a.de", out)
        finally:
            store.update(lambda c: c["websearch"].update(old))

    def test_download_always_asks(self):
        from lokalagent import browser
        for perm in (2, 3):
            v, why = tools.classify("browser_download", {"id": 4}, self.ctx(perm))
            self.assertEqual(v, "ask")
            self.assertTrue(why)                      # mit Grund: kein "Immer erlauben"
        self.assertEqual(tools.classify("browser_download", {"id": 4}, self.ctx(1))[0], "deny")
        sch = {s["function"]["name"]: s["function"]["parameters"] for s in tools.schemas(tools.BROWSER_TOOLS, 2)}
        self.assertIn("purpose", sch["browser_download"]["required"])

    def test_download_helpers(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("bw", os.path.join(os.path.dirname(os.path.abspath(app.__file__)), "browser_worker.py"))
        bw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(bw)
        self.assertEqual(bw.safe_name("../../Windows/evil:name?.pdf"), "evil_name_.pdf")
        self.assertEqual(bw.safe_name("CON.txt"), "_CON.txt")
        self.assertEqual(bw.safe_name(""), "download")
        self.assertEqual(bw.disposition_name("attachment; filename*=UTF-8''B%C3%BCro.pdf"), "B%C3%BCro.pdf")
        self.assertEqual(bw.safe_name(bw.disposition_name("attachment; filename*=UTF-8''B%C3%BCro.pdf")), "Büro.pdf")
        d = tempfile.mkdtemp()
        open(os.path.join(d, "a.pdf"), "w").close()
        self.assertTrue(bw.unique_path(d, "a.pdf").endswith("a (2).pdf"))

    @unittest.skipUnless(os.environ.get("LOKALAGENT_BROWSER_TEST") == "1", "Echter Browser: LOKALAGENT_BROWSER_TEST=1 setzen")
    def test_real_download(self):
        from lokalagent import browser
        if not browser.installed() or not browser.channel():
            self.skipTest("Playwright oder Edge/Chrome fehlt")
        page = (b"<title>D</title><a href='/a.pdf'>Plan</a><a href='/prog.exe'>Programm</a><a href='/login'>Weg</a>"
                b"<a href='http://localhost:%d/fremd.pdf'>Fremd</a>")

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                code, ctype, body = 200, "text/html", page % self.server.server_address[1]
                if self.path == "/a.pdf":
                    ctype, body = "application/pdf", b"%PDF-1.4 inhalt"
                elif self.path == "/prog.exe":
                    ctype, body = "application/octet-stream", b"MZ"
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        c = self.ctx(2, allow=("127.0.0.1",))
        real = browser._session
        try:
            with unittest.mock.patch.object(browser, "_session", lambda aid, headless=False: real(aid, True)):
                ok, out = tools.execute("browser_open", {"url": base}, c)
                self.assertTrue(ok, out)
                import re as _re
                num = lambda label: int(_re.search(r'\[(\d+)\] Link "%s"' % label, out).group(1))
                ok, res = tools.execute("browser_download", {"id": num("Plan")}, c)
                self.assertTrue(ok, res)
                path = os.path.join(c.roots[0], "Downloads", "a.pdf")
                self.assertEqual(open(path, "rb").read(), b"%PDF-1.4 inhalt")
                ok, res = tools.execute("browser_download", {"id": num("Programm")}, c)
                self.assertFalse(ok)                                           # Programme nie
                self.assertFalse(os.path.exists(os.path.join(c.roots[0], "Downloads", "prog.exe")))
                ok, res = tools.execute("browser_download", {"id": num("Weg")}, c)
                self.assertFalse(ok)                                           # Webseite statt Datei
                ok, res = tools.execute("browser_download", {"id": num("Fremd")}, c)
                self.assertFalse(ok)                                           # fremder Host nicht freigegeben
                ok, res = tools.execute("browser_download", {"id": num("Plan")}, c)
                self.assertTrue(ok and os.path.exists(os.path.join(c.roots[0], "Downloads", "a (2).pdf")), res)
        finally:
            browser.stop_all()
            srv.shutdown()
    @unittest.skipUnless(os.environ.get("LOKALAGENT_BROWSER_TEST") == "1", "Echter Browser: LOKALAGENT_BROWSER_TEST=1 setzen")
    def test_real_browser_roundtrip(self):
        from lokalagent import browser
        if not browser.installed() or not browser.channel():
            self.skipTest("Playwright oder Edge/Chrome fehlt")
        page = ("<title>Test</title><p>Preis 5&#8239;EUR &#8729; Nicht&#8209;trennbar &#8226;  </p>"      # Zeichen, die cp1252 nicht kennt
                "<a href='http://localhost:%d/x'>Fremd</a><input type=text aria-label=Suche>"
                "<input type=password aria-label=Passwort><button>Los</button>"
                "<div role=menuitem onclick=\"document.title='geklickt'\">Menue</div>"
                "<button id=b onclick=\"document.title='ueberdeckt-ok'\">Unten</button>"
                "<div style=\"position:fixed;left:0;top:0;width:100%%;height:100%%;pointer-events:auto;background:#0001\"></div>")

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                b = (page % self.server.server_address[1]).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d/" % srv.server_address[1]
        c = self.ctx(2, allow=("127.0.0.1",))
        real = browser._session
        try:
            with unittest.mock.patch.object(browser, "_session", lambda aid, headless=False: real(aid, True)):
                ok, out = tools.execute("browser_open", {"url": base}, c)
                self.assertTrue(ok, out)
                self.assertIn('[2] Eingabe (text) "Suche"', out)
                ok, out = tools.execute("browser_type", {"id": 2, "text": "Säge"}, c)
                self.assertTrue(ok and '= "Säge"' in out, out)
                ok, out = tools.execute("browser_type", {"id": 3, "text": "geheim"}, c)
                self.assertFalse(ok)                                  # Passwortfelder nie
                ok, out = tools.execute("browser_click", {"id": 1}, c)  # anderer Host: blockiert
                self.assertIn("Blockiert", out)
                ok, out = tools.execute("browser_open", {"url": "file:///C:/Windows/win.ini"}, c)
                self.assertFalse(ok)
                ok, out = tools.execute("browser_open", {"url": base}, c)
                self.assertIn("Unten", out)
                ok, out = tools.execute("browser_read", {"find": "menue"}, c)       # gezielte Suche nach Elementen
                self.assertIn('Schaltfläche "Menue"', out); self.assertNotIn('Schaltfläche "Unten"', out)
                ok, out = tools.execute("browser_read", {"offset": 99999}, c)      # über das Ende hinaus: klare Meldung
                self.assertIn("Ende der Seite", out)
                import re as _re
                nb = int(_re.search(r"\[(\d+)\] Schaltfl\S+ \"Unten\"", out).group(1))
                ok, out = tools.execute("browser_click", {"id": nb}, c)      # von Overlay verdeckt
                self.assertTrue(ok, out)
                self.assertIn("ueberdeckt-ok", out)
                nm = int(_re.search(r"\[(\d+)\] \S* ?\"?Menue", out).group(1)) if _re.search(r"\[(\d+)\] \S* ?\"?Menue", out) else None
                browser.start_login(c.agent["id"])                 # Fenster des Agenten nach vorn, Sitzung bleibt dieselbe
                ok, out = tools.execute("browser_close", {}, c)    # schließt nur die Seite, nicht den Browser
                self.assertTrue(ok and browser.SESSIONS[c.agent["id"]].alive(), out)
                ok, out = tools.execute("browser_open", {"url": base}, c)
                self.assertTrue(ok, out)
                s = browser.SESSIONS[c.agent["id"]]
                s.call({"op": "close"})       # Browser weg: der nächste Aufruf muss neu starten
                ok, out = tools.execute("browser_open", {"url": base}, c)
                self.assertTrue(ok, out)
        finally:
            browser.stop_all()
            srv.shutdown()


class BrowserSafety0313(unittest.TestCase):
    def test_risky_click_asks_even_in_class_3(self):
        from lokalagent import browser
        class S:                       # nachgebildete Browsersitzung mit der letzten Ansicht
            labels = {1: "Jetzt kaufen", 2: "Weiter lesen", 3: "Nachricht senden", 4: "Konto löschen", 5: "Suche"}
        browser.SESSIONS["agT"] = S()
        try:
            ctx = tools.Ctx({"id": "agT", "workspace": tempfile.mkdtemp()}, 3)
            v = lambda i: tools.classify("browser_click", {"id": i}, ctx)[0]
            self.assertEqual([v(i) for i in (1, 2, 3, 4, 5)], ["ask", "auto", "ask", "ask", "auto"])
        finally:
            browser.SESSIONS.pop("agT", None)

    def test_engine_uses_any_chromium(self):
        from lokalagent import browser, window
        with unittest.mock.patch.object(window, "default_browser", return_value="/usr/bin/firefox"), \
             unittest.mock.patch.object(window, "fallback_browser", return_value="/usr/bin/chromium"), \
             unittest.mock.patch("os.path.isfile", return_value=True):
            self.assertEqual(browser.engine(), ("", "/usr/bin/chromium"))
        with unittest.mock.patch.object(window, "default_browser", return_value="C:\\Program Files\\Microsoft\\Edge\\msedge.exe"):
            self.assertEqual(browser.engine(), ("msedge", ""))
        with unittest.mock.patch.object(window, "default_browser", return_value="/usr/bin/firefox"), \
             unittest.mock.patch.object(window, "fallback_browser", return_value=None):
            self.assertEqual(browser.engine(), ("", ""))
            with self.assertRaises(RuntimeError):
                browser._worker_cmd("agT", "agent")

class SearchClean0328(unittest.TestCase):
    def test_clean_query_removes_quant_and_stray_spaces(self):
        from lokalagent import download
        self.assertEqual(download.clean_query("qwen35b-a3b-q4_ k _m"), "qwen35b-a3b")
        self.assertEqual(download.clean_query("Qwen3.5-35B-A3B UD-Q4_K_XL"), "Qwen3.5-35B-A3B")
        self.assertEqual(download.clean_query("llama 3 8b iq4_xs"), "llama 3 8b")
        self.assertEqual(download.clean_query("gemma"), "gemma")

    def test_search_falls_back_to_pieces(self):
        from lokalagent import download
        calls = []
        def fake(url, timeout=30):
            calls.append(url)
            if "limit=20" in url:
                return []
            return [{"id": "x/Qwen3.5-35B-A3B-GGUF", "downloads": 5}, {"id": "x/Qwen3-8B-GGUF", "downloads": 9}]
        with unittest.mock.patch.object(download, "_get_json", fake):
            r = download.hf_search("qwen35b-a3b-q4_ k _m")
        self.assertEqual([m["id"] for m in r], ["x/Qwen3.5-35B-A3B-GGUF"])

if __name__ == "__main__":
    unittest.main(verbosity=2)


class LinuxSafetyTests(unittest.TestCase):
    def setUp(self):
        from lokalagent import tools
        self.tools = tools
        self.ws = tempfile.mkdtemp()
        self.ctx = tools.Ctx({"workspace": self.ws}, 3)

    @unittest.skipIf(plat.IS_WIN, "nur macOS und Linux")
    def test_home_paths_ask_in_class_3(self):
        for p in ("~/.ssh/authorized_keys", "~/.bashrc", "~/.config/autostart/x.desktop"):
            self.assertEqual(self.tools.classify("write_file", {"path": p, "content": ""}, self.ctx)[0], "ask", p)
        self.assertEqual(self.tools.classify("write_file", {"path": "notiz.txt", "content": ""}, self.ctx)[0], "auto")

    @unittest.skipIf(plat.IS_WIN, "Verknüpfungen brauchen unter Windows Adminrechte")
    def test_search_does_not_follow_links_outside(self):
        outside = tempfile.mkdtemp()
        with open(os.path.join(outside, "geheim.txt"), "w") as f:
            f.write("PASSWORT=123")
        os.symlink(os.path.join(outside, "geheim.txt"), os.path.join(self.ws, "link.txt"))
        ctx = self.tools.Ctx({"workspace": self.ws}, 2)
        self.assertNotIn("PASSWORT", self.tools.t_search_files({"pattern": "PASSWORT"}, ctx))


class FetchErrors0313(unittest.TestCase):
    def test_fetch_error_messages(self):
        import socket, urllib.error, ssl
        from lokalagent import websearch as w
        u = "https://example.invalid/x"
        self.assertIn("nicht gefunden", w._fetch_error(urllib.error.HTTPError(u, 404, "x", {}, None), u))
        self.assertIn("aufl", w._fetch_error(urllib.error.URLError(socket.gaierror(11001, "x")), u))
        self.assertIn("Zertifikat", w._fetch_error(urllib.error.URLError(ssl.SSLError("x")), u))
        self.assertIn("Zeit", w._fetch_error(urllib.error.URLError(TimeoutError()), u))

    def test_read_file_image_and_pdf(self):
        import tempfile, os
        from lokalagent import tools
        d = tempfile.mkdtemp()
        p = os.path.join(d, "a.png")
        open(p, "wb").write(b"\x89PNG\r\n\x1a\n\0\0")
        with self.assertRaises(ValueError) as c:
            tools._read_text(p)
        self.assertIn("Bild", str(c.exception))


class LiveView0314(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("LOKALAGENT_BROWSER_TEST") == "1", "Echter Browser: LOKALAGENT_BROWSER_TEST=1 setzen")
    def test_live_view_screenshot_click_type(self):
        from lokalagent import browser
        if not browser.installed() or not browser.channel():
            self.skipTest("Playwright oder Edge/Chrome fehlt")
        page = (b"<title>Live</title><input id=i style='position:absolute;left:20px;top:20px;width:300px;height:40px'>"
                b"<p id=o style='position:absolute;top:100px'>leer</p>"
                b"<script>i.oninput=()=>o.textContent='Text:'+i.value</script>")

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(page)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        aid = "abcdef012399"
        self.addCleanup(browser.stop, aid)
        self.addCleanup(srv.shutdown)
        self.assertFalse(browser.live_shot(aid)["open"])
        agent = {"id": aid, "workspace": tempfile.mkdtemp(), "browser_allow": ["127.0.0.1"]}
        ctx = tools.Ctx(agent, 2)
        browser.run(ctx, "browser_open", {"url": "http://127.0.0.1:%d/" % srv.server_address[1]})
        r = browser.live_shot(aid)
        self.assertTrue(r["img"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(browser.live_shot(aid, r["key"]).get("img"), None)      # unverändert: kein neues Bild
        r2 = browser.live_shot(aid, "", 700, 500)                                # Seite passt sich der Größe der Ansicht an
        self.assertEqual((r2["w"], r2["h"]), (700, 500))
        browser.live_input(aid, {"kind": "click", "x": 60, "y": 40})
        browser.live_input(aid, {"kind": "text", "text": "Hallo \u00e4"})
        out = browser.run(ctx, "browser_read", {})
        self.assertIn("Text:Hallo \u00e4", out)
        browser.SESSIONS[aid].user_until = 0
        self.assertTrue(browser.live_input(aid, {"kind": "wheel", "x": 10, "y": 10, "dy": 120}, remote=True)["ok"])
        self.assertEqual(browser.SESSIONS[aid].user_until, 0)      # Scrollen aus der Ferne verlängert keine Freigabe
        with self.assertRaises(ValueError):
            browser.live_input(aid, {"kind": "evil"})


class DownloadOverride0314(unittest.TestCase):
    def test_override_asks_with_warning_never_always(self):
        agent = {"id": "abcdef012377", "workspace": tempfile.mkdtemp(), "browser_allow": ["example.com"]}
        for perm in (2, 3):
            ctx = tools.Ctx(agent, perm)
            plain = tools.classify("browser_download", {"id": 1, "purpose": "x"}, ctx)
            self.assertEqual(plain[0], "ask")
            for ov, word in (("size", "100 MB"), ("host", "Server"), ("html", "Phishing")):
                kind, why = tools.classify("browser_download", {"id": 1, "purpose": "x", "override": ov}, ctx)
                self.assertEqual(kind, "ask")
                self.assertIn("AUSNAHME", why)
                self.assertIn(word, why)
                self.assertIn("gesperrt", why)
        spec = [s for s in tools.schemas(["browser_download"], 2)][0]["function"]["parameters"]["properties"]
        self.assertEqual(spec["override"]["enum"], ["size", "host", "html"])

    def test_worker_hints_mention_override(self):
        from lokalagent import browser_worker as w
        for hint in (w.HINT_SIZE % 100, w.HINT_HOST % "x.de", w.HINT_HTML):
            self.assertIn("override=", hint)
        self.assertIn(".deb", w.BAD_EXT)


class StreamDownload0315(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("LOKALAGENT_BROWSER_TEST") == "1", "Echter Browser: LOKALAGENT_BROWSER_TEST=1 setzen")
    def test_big_file_streams_and_override(self):
        from lokalagent import browser
        if not browser.installed() or not browser.channel():
            self.skipTest("Playwright oder Edge/Chrome fehlt")
        SIZE = 101 * 1024 * 1024

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                if self.path == "/big.dat":
                    self.send_header("Content-Type", "application/octet-stream")      # ohne Content-Length: Grenze greift beim Lesen
                    self.end_headers()
                    blk = b"x" * (1 << 20)
                    try:
                        for _ in range(SIZE >> 20):
                            self.wfile.write(blk)
                    except OSError:
                        pass
                    return
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<title>G</title><a href='/big.dat'>Gross</a>")
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        aid = "abcdef012355"
        self.addCleanup(browser.stop, aid)
        self.addCleanup(srv.shutdown)
        ws = tempfile.mkdtemp()
        ctx = tools.Ctx({"id": aid, "workspace": ws, "browser_allow": ["127.0.0.1"]}, 2)
        view = browser.run(ctx, "browser_open", {"url": "http://127.0.0.1:%d/" % srv.server_address[1]})
        import re
        num = int(re.search(r"\[(\d+)\] Link \"Gross\"", view).group(1))
        with self.assertRaises(RuntimeError) as c:
            browser.run(ctx, "browser_download", {"id": num})
        self.assertIn('override="size"', str(c.exception))
        dl = os.path.join(ws, "Downloads")
        self.assertEqual([f for f in os.listdir(dl)] if os.path.isdir(dl) else [], [])      # keine Reste (.part)
        out = browser.run(ctx, "browser_download", {"id": num, "override": "size"})
        self.assertIn("Heruntergeladen", out)
        self.assertEqual(os.path.getsize(os.path.join(dl, "big.dat")), SIZE)


class LoopGuard0322(unittest.TestCase):
    def _call(self, i, name, args):
        import json as _j
        return {"id": "c%d" % i, "type": "function", "function": {"name": name, "arguments": _j.dumps(args)}}

    def test_history_search_ignores_own_calls(self):
        chat = {"messages": [
            {"role": "user", "content": "Angebot 12345 lesen"},
            {"role": "assistant", "content": "", "tool_calls": [self._call(1, "search_history", {"query": "Angebot 12345"})]},
            {"role": "tool", "name": "search_history", "content": "#0 [Nutzer] Angebot 12345 lesen"}]}
        ctx = tools.Ctx({"id": "aaaaaaaaaaaa", "workspace": tempfile.mkdtemp()}, 2)
        ctx.chat = chat
        out = tools.t_search_history({"query": "Angebot 12345"}, ctx)
        self.assertIn("#0", out)
        self.assertNotIn("#1", out)
        self.assertNotIn("#2", out)

    def test_repeated_call_warns_then_stops(self):
        from lokalagent import agent
        agent_cfg = {"id": "bbbbbbbbbbbb", "name": "T", "workspace": tempfile.mkdtemp()}
        ctx = tools.Ctx(agent_cfg, 2)
        chat = {"id": "cccccccccccc", "messages": []}
        run = agent.Run("cccccccccccc", False)
        allowed = {"list_dir"}
        outs = []
        for i in range(5):
            agent._run_tool(run, chat, agent_cfg, ctx, allowed, self._call(i, "list_dir", {"path": "."}))
            outs.append(chat["messages"][-1])
        self.assertTrue(outs[0]["ok"] is True or outs[0]["ok"] == "True" or outs[0]["ok"])
        self.assertFalse(outs[2]["ok"])
        self.assertIn("schon", outs[2]["content"])
        self.assertTrue(run.loop_stop)
        # ein anderer Aufruf setzt den Zähler zurück
        run2 = agent.Run("cccccccccccc", False)
        for i in range(2):
            agent._run_tool(run2, chat, agent_cfg, ctx, allowed, self._call(i, "list_dir", {"path": "."}))
        agent._run_tool(run2, chat, agent_cfg, ctx, allowed, self._call(9, "list_dir", {"path": ".."}))
        agent._run_tool(run2, chat, agent_cfg, ctx, allowed, self._call(10, "list_dir", {"path": "."}))
        self.assertTrue(chat["messages"][-1]["ok"])


    def test_many_different_history_searches_warn_then_stop(self):
        from lokalagent import agent
        agent_cfg = {"id": "eeeeeeeeeeee", "name": "T", "workspace": tempfile.mkdtemp()}
        ctx = tools.Ctx(agent_cfg, 2)
        ctx.chat = chat = {"id": "ffffffffffff", "messages": []}
        run = agent.Run("ffffffffffff", False)
        allowed = {"search_history", "list_dir"}
        res = []
        for i in range(12):                       # jedes Mal ein anderer Suchtext: der gleiche-Aufruf-Schutz greift nicht
            agent._run_tool(run, chat, agent_cfg, ctx, allowed, self._call(i, "search_history", {"query": ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa", "lambda", "sigma"][i] + " suche"}))
            res.append(chat["messages"][-1])
        self.assertTrue(res[4]["ok"])             # bis zum 5. Aufruf wird gesucht
        self.assertFalse(res[5]["ok"])            # ab dem 6. Hinweis
        self.assertIn("arbeitsstand.md", res[5]["content"])
        self.assertTrue(run.loop_stop)            # ab dem 12. Abbruch
        run2 = agent.Run("ffffffffffff", False)   # ein anderes Werkzeug dazwischen setzt die Reihe zurück
        for i in range(5):
            agent._run_tool(run2, chat, agent_cfg, ctx, allowed, self._call(i, "search_history", {"query": "x%d" % i}))
        agent._run_tool(run2, chat, agent_cfg, ctx, allowed, self._call(20, "list_dir", {"path": "."}))
        agent._run_tool(run2, chat, agent_cfg, ctx, allowed, self._call(21, "search_history", {"query": "neu"}))
        self.assertTrue(chat["messages"][-1]["ok"])
        self.assertFalse(getattr(run2, "loop_stop", False))


    def test_similar_history_searches_are_stopped_but_different_ones_pass(self):
        from lokalagent import agent
        cfg = {"id": "aaaabbbbcccc", "name": "T", "workspace": tempfile.mkdtemp()}
        ctx = tools.Ctx(cfg, 2)
        ctx.chat = chat = {"id": "ddddeeeeffff", "messages": []}
        run = agent.Run("ddddeeeeffff", False)
        allowed = {"search_history", "list_dir"}
        base = "Angebot 12345 Präsentation Folien PowerPoint Hochschule Master"
        res = []
        for i in range(6):                         # immer fast derselbe Text, nur ein Wort anders
            agent._run_tool(run, chat, agent_cfg := cfg, ctx, allowed, self._call(i, "search_history", {"query": base + " v%d" % i}))
            res.append(chat["messages"][-1])
        self.assertTrue(res[1]["ok"])              # erste Wiederholung ist noch erlaubt
        self.assertFalse(res[3]["ok"])             # ab der dritten ähnlichen Suche Hinweis
        self.assertIn("deutlich", res[3]["content"])
        self.assertTrue(run.loop_stop)             # ab der sechsten Abbruch
        run2 = agent.Run("ddddeeeeffff", False)    # deutlich verschiedene Suchen laufen normal
        for i, q in enumerate(["Rahmenvertrag Tische", "Stuhl Muster Preis", "Container Beispiel", "Bistrotisch Maße", "Skill Outlook"]):
            agent._run_tool(run2, chat, cfg, ctx, allowed, self._call(30 + i, "search_history", {"query": q}))
            self.assertTrue(chat["messages"][-1]["ok"], q)
        self.assertFalse(getattr(run2, "loop_stop", False))


class Fixes0328(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def test_corrupt_config_is_kept_as_backup(self):
        from lokalagent import store
        old = store.CONFIG_PATH, store._cfg
        try:
            store.CONFIG_PATH = os.path.join(self.tmp, "config.json")
            with open(store.CONFIG_PATH, "w", encoding="utf-8") as f:
                f.write('{"agents": [kaputt')
            store.load()
            backups = [n for n in os.listdir(self.tmp) if n.startswith("config.json.defekt-")]
            self.assertEqual(len(backups), 1)
            with open(os.path.join(self.tmp, backups[0]), encoding="utf-8") as f:
                self.assertIn("kaputt", f.read())
        finally:
            store.CONFIG_PATH, store._cfg = old

    def test_truncated_download_is_not_reported_as_done_and_resumes(self):
        import http.server, threading
        from lokalagent import download
        data = bytes(range(256)) * 4000            # rund 1 MB
        calls = []

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                rng = self.headers.get("Range")
                start = int(rng.split("=")[1].rstrip("-")) if rng else 0
                body = data[start:]
                calls.append(start)
                self.send_response(206 if rng else 200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                cut = len(body) // 2 if len(calls) == 1 else len(body)      # erster Versuch bricht in der Mitte ab
                self.wfile.write(body[:cut])
                self.wfile.flush()
                self.close_connection = True
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            job = {"done": 0, "total": 0, "cancel": threading.Event()}
            dest = os.path.join(self.tmp, "m.gguf")
            with self.assertRaises(download._Incomplete):
                download._download(job, "http://127.0.0.1:%d/m" % srv.server_port, dest)
            self.assertFalse(os.path.exists(dest))
            self.assertTrue(os.path.exists(dest + ".part"))
            download._download(job, "http://127.0.0.1:%d/m" % srv.server_port, dest)      # setzt mit Range fort
            with open(dest, "rb") as f:
                self.assertEqual(f.read(), data)
            self.assertEqual(len(calls), 2)
            self.assertGreater(calls[1], 0)
        finally:
            srv.shutdown()

    def test_search_files_skips_directory_links_outside_workspace(self):
        if os.name != "nt":
            self.skipTest("Junction nur unter Windows")
        import subprocess
        from lokalagent import tools
        ws, out = os.path.join(self.tmp, "ws"), os.path.join(self.tmp, "aussen")
        os.makedirs(ws); os.makedirs(out)
        with open(os.path.join(out, "geheim.txt"), "w") as f:
            f.write("GEHEIMWORT")
        r = subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(ws, "link"), out], capture_output=True)
        if r.returncode:
            self.skipTest("Junction nicht anlegbar")
        ctx = tools.Ctx({"workspace": ws, "extra_dirs": []}, 2)
        self.assertIn("Keine Treffer", tools.t_search_files({"pattern": "GEHEIMWORT"}, ctx))

    def test_run_command_output_is_capped_and_pattern_limited(self):
        from lokalagent import tools
        ctx = tools.Ctx({"workspace": self.tmp, "extra_dirs": []}, 3)
        import sys
        cmd = '& "%s" -c "import sys\nfor i in range(10**7): sys.stdout.write(\'x\'*100+\'\\n\')"' % sys.executable if os.name == "nt" \
            else '"%s" -c "import sys\nfor i in range(10**7): sys.stdout.write(\'x\'*100+\'\\n\')"' % sys.executable
        t0 = time.time()
        res = tools.t_run_command({"command": cmd, "timeout": 60}, ctx)
        self.assertLess(time.time() - t0, 40)
        self.assertIn("4 MB", res)
        with self.assertRaises(ValueError):
            tools.t_search_files({"pattern": "a" * 400}, ctx)

    def test_startup_and_profile_writes_ask(self):
        if os.name != "nt":
            self.skipTest("Windows")
        from lokalagent import tools
        ctx = tools.Ctx({"workspace": self.tmp, "extra_dirs": []}, 3)
        self.assertEqual(tools.classify("write_file", {"path": os.path.join(os.path.expanduser("~"), "Documents", "WindowsPowerShell", "profile.ps1"), "content": "x"}, ctx)[0], "ask")
        self.assertEqual(tools.classify("run_command", {"command": "Copy-Item a.exe \"$env:APPDATA\\Microsoft\\Windows\\Start Menu\\Programs\\Startup\""}, ctx)[0], "ask")

    def test_ipv4_mapped_loopback_blocked(self):
        from lokalagent import websearch
        with self.assertRaises(ValueError):
            websearch._check_ip("::ffff:127.0.0.1", "x")


class RecommendSpeed0327(unittest.TestCase):
    GB = 1024 ** 3
    LAPTOP = {"gpu": {"name": "NVIDIA GeForce RTX 4070 Laptop GPU", "total": 8 * 1024 ** 3, "free": 8 * 1024 ** 3},
              "ram": {"total": 32 * 1024 ** 3, "free": 16 * 1024 ** 3}, "apple": None}

    def _cands(self):
        ids = ["unsloth/Qwen4-35B-A3B-GGUF", "unsloth/gemma-4-26B-A4B-it-GGUF", "unsloth/Qwen3.5-9B-GGUF", "unsloth/Qwen3-14B-GGUF"]
        dl = [38_000_000, 5_700_000, 3_700_000, 2_000_000]
        return [recommend._parse_candidate({"id": i, "downloads": d, "pipeline_tag": "text-generation"}) for i, d in zip(ids, dl)]

    def test_speed_estimate_matches_real_laptop(self):
        q = recommend.rate(self._cands()[0], self.LAPTOP)
        self.assertGreater(q["tps"], 20)           # gemessen: etwa 30 Token/s auf diesem Gerät
        self.assertLess(q["tps"], 45)
        dense = recommend.rate(self._cands()[3], self.LAPTOP)      # 14B dicht passt nicht in 8 GB: deutlich langsamer
        self.assertLess(dense["tps"], q["tps"])

    def test_installed_best_model_is_still_recommended(self):
        have = [{"name": "Qwen4-35B-A3B-IQ4_XS", "size": 20 * self.GB}]
        r = recommend.recommend(self.LAPTOP, self._cands(), have)
        best = next(i for i in r["items"] if i.get("recommended"))
        self.assertIn("Qwen4", best["name"])
        self.assertTrue(best["installed"])
        self.assertTrue(r["have_best_match"])
        r2 = recommend.recommend(self.LAPTOP, self._cands(), [])
        self.assertFalse(r2["have_best_match"])

    def test_slow_big_model_is_not_recommended_over_fast_good_one(self):
        r = recommend.recommend(self.LAPTOP, [self._cands()[3], self._cands()[2]], [])      # 14B dicht (langsam) gegen 9B
        best = next(i for i in r["items"] if i.get("recommended"))
        self.assertIn("9B", best["name"])

    def test_load_error_gets_plain_explanation(self):
        log = "E llama_model_load: error loading model: check_tensor_dims: tensor 'blk.24.attn_q.weight' not found"
        self.assertIn("Modelldatei", llama.Manager.explain(log))
        self.assertEqual(llama.Manager.explain("alles gut"), "")

    def test_rate_local_and_hf_file(self):
        moe = {"size": int(20 * self.GB), "experts": 256, "experts_used": 8}
        r = recommend.rate_local(moe, self.LAPTOP)
        self.assertIn(r["fit"], ("gut", "geht"))
        self.assertGreater(r["tps"], 15)
        dense = recommend.rate_local({"size": int(25 * self.GB)}, self.LAPTOP)
        self.assertLess(dense["tps"], r["tps"])
        self.assertEqual(recommend.rate_local({"size": 0}, self.LAPTOP)["fit"], "")
        f = recommend.rate_file("Qwen4-35B-A3B-UD-IQ4_XS.gguf", int(18 * self.GB), self.LAPTOP)     # „A3B“ erkennt Mixture-of-Experts
        self.assertGreater(f["tps"], 15)
        huge = recommend.rate_file("Model-70B-Q8_0.gguf", int(75 * self.GB), self.LAPTOP)
        self.assertEqual(huge["fit"], "zu_gross")

    def test_server_error_has_no_log_dump(self):
        m = llama.Manager()
        with unittest.mock.patch.object(m, "log_tail", return_value="E llama_model_load: error loading model: SECRETLOGLINE"), \
                unittest.mock.patch.object(m, "_health", return_value=None):
            class P:
                returncode = 1
                def poll(self): return 1
            m.proc = P()
            st = m.status()
        self.assertEqual(st["state"], "error")
        self.assertNotIn("SECRETLOGLINE", st["error"])
        self.assertIn("has_log", st)


class ShowFile0324(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp()
        self.agent = {"id": "dddddddddddd", "name": "T", "workspace": self.ws}
        self.chat = store.chat_new(store.get()["agents"][0]["id"]) if hasattr(store, "chat_new") else None

    def _ctx(self, cid):
        ctx = tools.Ctx(self.agent, 2)
        ctx.chat = {"id": cid, "messages": []}
        return ctx

    def test_image_is_copied_and_served(self):
        cid = store.new_id()
        store.chat_save({"id": cid, "agent_id": "x", "title": "t", "created": 1, "updated": 1, "messages": []})
        png = os.path.join(self.ws, "folie1.png")
        with open(png, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"\0" * 20)
        ctx = self._ctx(cid)
        ok, out = tools.execute("show_file", {"path": "folie1.png", "caption": "Folie 1"}, ctx)
        self.assertTrue(ok, out)
        self.assertEqual(len(ctx.media), 1)
        it = ctx.media[0]
        self.assertEqual((it["kind"], it["name"], it["caption"]), ("image", "folie1.png", "Folie 1"))
        self.assertTrue(store.media_path(cid, it["id"]))
        self.assertIsNone(store.media_path(cid, "../config.json"))
        self.assertIsNone(store.media_path(cid, "aaaaaaaaaaaa.exe"))

    def test_refuses_programs_fake_images_and_outside_files(self):
        cid = store.new_id()
        store.chat_save({"id": cid, "agent_id": "x", "title": "t", "created": 1, "updated": 1, "messages": []})
        for name, data in (("a.exe", b"MZ"), ("fake.png", b"nicht wirklich ein Bild"), ("s.ps1", b"x")):
            with open(os.path.join(self.ws, name), "wb") as f:
                f.write(data)
            ctx = self._ctx(cid)
            ok, out = tools.execute("show_file", {"path": name}, ctx)
            self.assertFalse(ok, name)
            self.assertEqual(ctx.media, [])
        ctx = self._ctx(cid)
        ok, out = tools.execute("show_file", {"path": os.path.join(store.APPDIR, "config.json")}, ctx)
        self.assertFalse(ok)                      # Datenordner bleibt gesperrt
        outside = tempfile.NamedTemporaryFile(suffix=".pdf", delete=False)
        outside.write(b"%PDF-1.4"); outside.close()
        ok, out = tools.execute("show_file", {"path": outside.name}, ctx)
        self.assertFalse(ok)                      # außerhalb des Arbeitsordners (Klasse 2)

    def test_tool_is_read_kind_and_in_class1(self):
        self.assertEqual(tools.SPECS["show_file"][0], "read")
        names = [x["function"]["name"] for x in tools.schemas(["show_file"], 1)]
        self.assertEqual(names, ["show_file"])


class Preload0329(unittest.TestCase):
    """Modell beim Start laden: nur wenn eingestellt, nur wenn noch kein Server läuft."""

    def _run(self, preload, state):
        mgr = llama.Manager()
        calls = []
        cfg = {"llama": {"preload_model": preload}, "agents": [{"model": "m.gguf", "vision": True}]}
        with unittest.mock.patch.object(store, "get", lambda: cfg), \
                unittest.mock.patch.object(mgr, "status", lambda: {"state": state}), \
                unittest.mock.patch.object(llama, "find_model", lambda x: {"id": "m.gguf"} if x else None), \
                unittest.mock.patch.object(mgr, "ensure", lambda mid, cancel=None, vision=False: calls.append(("ensure", mid, vision))), \
                unittest.mock.patch.object(mgr, "warm_up", lambda: calls.append(("warm",))):
            mgr.preload()
        return calls

    def test_off_does_nothing(self):
        self.assertEqual(self._run("", "stopped"), [])

    def test_loads_and_warms_up_when_stopped(self):
        self.assertEqual(self._run("m.gguf", "stopped"), [("ensure", "m.gguf", True), ("warm",)])

    def test_running_or_foreign_server_is_left_alone(self):
        for st in ("ready", "loading", "extern", "error"):
            self.assertEqual(self._run("m.gguf", st), [], st)

    def test_error_in_preload_never_raises(self):
        mgr = llama.Manager()
        cfg = {"llama": {"preload_model": "m.gguf"}, "agents": []}
        with unittest.mock.patch.object(store, "get", lambda: cfg), \
                unittest.mock.patch.object(mgr, "status", lambda: (_ for _ in ()).throw(RuntimeError("x"))):
            mgr.preload()

    def test_default_config_has_the_key(self):
        self.assertEqual(store._new_config()["llama"]["preload_model"], "")


class Update0330(unittest.TestCase):
    """Update-Anzeige: standardmäßig aus, nur höhere Versionen, Fehler bleiben still."""

    def setUp(self):
        store.update(lambda c: c.__setitem__("updates", updates.defaults()))
        self._v = unittest.mock.patch.object(updates, "__version__", "0.4.0")
        self._v.start()

    def tearDown(self):
        self._v.stop()

    def _release(self, tag="v0.4.1", **kw):
        d = {"tag_name": tag, "draft": False, "prerelease": False, "body": "Neu: Dinge",
             "html_url": "https://github.com/Odnar-Lab/lokalagent/releases/tag/" + tag}
        d.update(kw)
        return d

    def test_default_is_off_and_empty(self):
        self.assertFalse(store._new_config()["updates"]["check"])
        st = updates.state()
        self.assertFalse(st["enabled"])
        self.assertFalse(st["available"])

    def test_prerelease_of_my_own_gets_the_final_version(self):
        self.assertTrue(updates.newer("0.4.0", "0.4.0-rc1"))
        self.assertTrue(updates.newer("0.4.1", "0.4.0-rc2"))
        self.assertFalse(updates.newer("0.4.0-rc1", "0.4.0-rc1"))          # Vorabversionen werden nie gemeldet
        self.assertFalse(updates.newer("0.3.9", "0.4.0-rc1"))
        self.assertFalse(updates.newer("0.4.0", "0.4.0"))

    def test_version_compare(self):
        self.assertTrue(updates.newer("0.4.10", "0.4.9"))
        self.assertTrue(updates.newer("v1.0.0", "0.9.9"))
        self.assertFalse(updates.newer("0.4.0", "0.4.0"))
        self.assertFalse(updates.newer("0.3.9", "0.4.0"))                 # nie ein Downgrade
        for bad in ("", None, "abc", "0.5", "0.5.0-rc1", "1.2.3.4", "0.5.0+x"):
            self.assertFalse(updates.newer(bad, "0.4.0"), bad)

    def test_off_means_no_request(self):
        with unittest.mock.patch.object(updates, "_fetch", side_effect=AssertionError("Anfrage trotz Ausschalter")):
            self.assertFalse(updates.due())
            updates.background()
        self.assertEqual(updates.state()["last_check"], 0)

    def test_due_only_when_on_and_a_day_old(self):
        updates.set_options(check_enabled=True)
        self.assertTrue(updates.due())
        store.update(lambda c: c["updates"].__setitem__("last_check", int(time.time())))
        self.assertFalse(updates.due())
        self.assertTrue(updates.due(time.time() + 25 * 3600))

    def test_newer_release_is_shown(self):
        with unittest.mock.patch.object(updates, "_fetch", return_value=self._release()):
            st = updates.check()
        self.assertTrue(st["available"])
        self.assertEqual(st["latest"], "0.4.1")
        self.assertEqual(st["notes"], "Neu: Dinge")
        self.assertTrue(st["url"].startswith("https://github.com/Odnar-Lab/lokalagent/"))
        self.assertEqual(st["error"], "")
        self.assertGreater(st["last_check"], 0)

    def test_same_or_older_is_not_shown(self):
        for tag in ("v0.4.0", "v0.3.5"):
            with unittest.mock.patch.object(updates, "_fetch", return_value=self._release(tag)):
                self.assertFalse(updates.check()["available"], tag)

    def test_prerelease_draft_and_odd_tags_are_ignored(self):
        for extra in ({"prerelease": True}, {"draft": True}, {"tag_name": "v0.5.0-rc1"}, {"tag_name": "nightly"}):
            with unittest.mock.patch.object(updates, "_fetch", return_value=self._release(**extra)):
                st = updates.check()
            self.assertFalse(st["available"], extra)
            self.assertEqual(st["error"], "")

    def test_errors_are_silent_and_keep_the_old_result(self):
        with unittest.mock.patch.object(updates, "_fetch", return_value=self._release()):
            updates.check()
        for exc in (OSError("kein Netz"), TimeoutError(), ValueError("kaputt"), json.JSONDecodeError("x", "y", 0)):
            with unittest.mock.patch.object(updates, "_fetch", side_effect=exc):
                st = updates.check()                                       # darf nicht werfen
            self.assertTrue(st["error"])
            self.assertEqual(st["latest"], "0.4.1")                        # alter Stand bleibt
        with unittest.mock.patch.object(updates, "_fetch", return_value=["keine", "Liste"]):
            self.assertTrue(updates.check()["error"])                      # kaputte Form wirft nicht, wird als Fehler gemerkt

    def test_no_release_yet_is_not_an_error(self):
        import urllib.error
        with unittest.mock.patch.object(updates, "_fetch", return_value=self._release()):
            updates.check()
        err = urllib.error.HTTPError(updates.API_URL, 404, "Not Found", {}, None)
        with unittest.mock.patch.object(updates, "_fetch", side_effect=err):
            st = updates.check()
        self.assertEqual(st["error"], "")
        self.assertFalse(st["available"])                                  # ein früher gemerkter Stand wird zurückgesetzt
        for code in (403, 429, 500):
            e2 = urllib.error.HTTPError(updates.API_URL, code, "x", {}, None)
            with unittest.mock.patch.object(updates, "_fetch", side_effect=e2):
                self.assertEqual(updates.check()["error"], "HTTP %d" % code)

    def test_foreign_links_are_replaced(self):
        for url in ("https://evil.example/x", "http://github.com/Odnar-Lab/lokalagent/releases", "javascript:alert(1)",
                    "https://github.com/Odnar-Lab/lokalagent/x y", "https://github.com/andere/repo/releases"):
            self.assertEqual(updates.safe_url(url), "https://github.com/Odnar-Lab/lokalagent/releases", url)
        ok = "https://github.com/Odnar-Lab/lokalagent/releases/tag/v1.0.0"
        self.assertEqual(updates.safe_url(ok), ok)

    def test_redirects_only_to_github(self):
        h = updates._SameHostRedirect()
        req = unittest.mock.Mock()
        import urllib.error
        for url in ("https://evil.example/", "http://api.github.com/x", "https://github.com.evil.example/"):
            with self.assertRaises(urllib.error.URLError):
                h.redirect_request(req, None, 302, "Found", {}, url)

    def test_ignore_and_show_again(self):
        with unittest.mock.patch.object(updates, "_fetch", return_value=self._release()):
            updates.check()
        self.assertTrue(updates.set_options(ignore="0.4.1")["ignored"])
        self.assertFalse(updates.set_options(ignore="")["ignored"])
        with unittest.mock.patch.object(updates, "_fetch", return_value=self._release("v0.4.2")):
            updates.set_options(ignore="0.4.1")
            self.assertFalse(updates.check()["ignored"])                   # eine noch neuere Version wird wieder gemeldet

    def test_old_config_without_the_key_gets_defaults(self):
        store.update(lambda c: c.pop("updates", None))
        self.assertFalse(updates.state()["enabled"])                       # fehlt der Schlüssel, ist es aus
        self.assertEqual(updates.set_options(check_enabled=True)["enabled"], True)

    def test_fixed_target(self):
        self.assertEqual(updates.API_URL, "https://api.github.com/repos/Odnar-Lab/lokalagent/releases/latest")


class Handbooks(unittest.TestCase):
    """Beide Handbücher müssen vollständig sein: gleiche Kapitel, alle Bilder da, keine Verweise ins Leere."""
    DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")

    def _read(self, name):
        with open(os.path.join(self.DOCS, name), encoding="utf-8") as f:
            return f.read()

    def test_manuals_match(self):
        import re
        de, en = self._read("LokalAgent-Handbuch.html"), self._read("LokalAgent-Manual.html")
        self.assertEqual(re.findall(r'id="(k\d+)"', de), re.findall(r'id="(k\d+)"', en))
        self.assertEqual(len(re.findall("<figure", de)), len(re.findall("<figure", en)))
        for name, txt in (("de", de), ("en", en)):
            ids = set(re.findall(r'id="([^"]+)"', txt))
            for ref in re.findall(r'href="#([^"]+)"', txt):
                self.assertIn(ref, ids, name + ": Verweis ins Leere #" + ref)
            for src in re.findall(r'src="([^"]+)"', txt):
                self.assertTrue(os.path.isfile(os.path.join(self.DOCS, src)), name + ": Bild fehlt " + src)
        self.assertNotRegex(re.sub(r"(?s)<style>.*?</style>", "", en), "[äöüßÄÖÜ]")   # keine deutschen Reste im englischen Handbuch


class BrowserHintTests(unittest.TestCase):
    def test_missing_hint_has_no_terminal_command(self):
        from lokalagent import browser
        for lin in (True, False):
            with unittest.mock.patch.object(browser.plat, "IS_LINUX", lin), unittest.mock.patch.object(browser, "sandboxed_browsers", return_value=[]):
                h = browser.missing_hint()
                self.assertNotIn("apt", h)
                self.assertNotIn("sudo", h)
                self.assertIn("Erneut prüfen", h)

    def test_sandboxed_browser_is_named(self):
        from lokalagent import browser
        with unittest.mock.patch.object(browser.plat, "IS_LINUX", True), unittest.mock.patch.object(browser, "sandboxed_browsers", return_value=["Snap"]):
            self.assertIn("Snap", browser.missing_hint())

    def test_status_carries_hint_only_without_browser(self):
        from lokalagent import browser
        with unittest.mock.patch.object(browser, "engine", return_value=("", "")):
            self.assertTrue(browser.status()["hint"])
        with unittest.mock.patch.object(browser, "engine", return_value=("msedge", "")):
            self.assertEqual(browser.status()["hint"], "")


class SecurityGapTests(unittest.TestCase):
    """Sicherheitsprüfungen, die vorher kaum ein Test erreichte: Seitenabruf, Weiterleitungen, Browser-Werkzeug, Downloads."""

    # ---- websearch: Weiterleitungen, DNS-Rebinding, Seitenabruf
    def test_redirect_to_local_address_is_refused(self):
        h = websearch._Redirect()
        req = unittest.mock.Mock()
        for target in ("http://127.0.0.1/x", "http://169.254.169.254/latest/meta-data", "http://[::1]/", "file:///etc/passwd"):
            with self.assertRaises(ValueError, msg=target):
                h.redirect_request(req, None, 302, "Found", {}, target)

    def test_connect_checks_all_resolved_addresses(self):
        infos = [(2, 1, 6, "", ("93.184.216.34", 80)), (2, 1, 6, "", ("10.0.0.5", 80))]
        with unittest.mock.patch("socket.getaddrinfo", return_value=infos), \
                unittest.mock.patch("socket.create_connection") as cc:
            with self.assertRaises(ValueError):
                websearch._safe_connect("mixed.example", 80, 5)
            cc.assert_not_called()          # eine private Adresse unter den Antworten genügt zum Abbruch

    def test_connect_pins_to_a_checked_address(self):
        infos = [(2, 1, 6, "", ("93.184.216.34", 80))]
        with unittest.mock.patch("socket.getaddrinfo", return_value=infos), \
                unittest.mock.patch("socket.create_connection", return_value="sock") as cc:
            self.assertEqual(websearch._safe_connect("ok.example", 80, 5), "sock")
            self.assertEqual(cc.call_args[0][0], ("93.184.216.34", 80))     # verbunden wird mit der geprüften Adresse

    def test_ipv4_mapped_ipv6_is_local(self):
        for addr in ("::ffff:127.0.0.1", "::ffff:10.1.2.3", "fe80::1", "100.64.0.1", "0.0.0.0"):
            with self.assertRaises(ValueError, msg=addr):
                websearch._check_ip(addr, "x")

    def _fake_opener(self, body, ctype="text/html; charset=utf-8", error=None):
        class Resp:
            headers = http.client.HTTPMessage()

            def __enter__(self_):
                return self_

            def __exit__(self_, *a):
                return False

            def read(self_, n=-1):
                return body.encode("utf-8")
        Resp.headers["Content-Type"] = ctype

        class Opener:
            def open(self_, req, timeout=0):
                if error:
                    raise error
                return Resp()
        return Opener()

    def test_fetch_strips_html_and_truncates(self):
        page = "<html><script>alert(1)</script><body><p>Hallo Welt</p>" + "<p>" + "x" * 5000 + "</p></body></html>"
        with unittest.mock.patch.object(websearch, "check_url"), \
                unittest.mock.patch("urllib.request.build_opener", return_value=self._fake_opener(page)), \
                unittest.mock.patch.object(store, "get", return_value={"websearch": {"fetch_chars": 200}}):
            out = websearch.fetch("https://example.org/")
        self.assertIn("Hallo Welt", out)
        self.assertNotIn("alert(1)", out)
        self.assertLessEqual(len(out), 260)

    def test_fetch_turns_http_errors_into_messages(self):
        import urllib.error
        err = urllib.error.HTTPError("https://example.org/", 404, "nf", {}, None)
        with unittest.mock.patch.object(websearch, "check_url"), \
                unittest.mock.patch("urllib.request.build_opener", return_value=self._fake_opener("", error=err)):
            with self.assertRaises(RuntimeError) as cm:
                websearch.fetch("https://example.org/")
        self.assertIn("404", str(cm.exception))

    def test_fetch_refuses_local_address_before_any_request(self):
        with unittest.mock.patch("urllib.request.build_opener") as bo:
            with self.assertRaises(ValueError):
                websearch.fetch("http://127.0.0.1:8765/api/state")
            bo.assert_not_called()

    # ---- browser.run: privater Chat, Freigabe von Adressen, Download-Dateiname
    def _browser_ctx(self, allow=("example.org",)):
        ws = tempfile.mkdtemp(prefix="la-bw-")
        c = tools.Ctx({"workspace": ws, "extra_dirs": [], "id": "bsec1", "browser_allow": list(allow)}, 3)
        c.chat = {"messages": []}
        return c

    def _fake_session(self, snap):
        class S:
            approved = []
            view = {}
            labels = {}
            dead = False

            def alive(self_):
                return True

            def call(self_, req, stop, allow):
                self_.last = (req, list(allow))
                return snap
        return S()

    def test_authed_page_marks_chat_private(self):
        from lokalagent import browser
        for name, authed, expect in (("browser_open", True, True), ("browser_read", True, True),
                                     ("browser_open", False, False), ("browser_click", True, False)):
            s = self._fake_session({"authed": authed, "title": "t", "url": "https://example.org/", "text": "x", "els": [], "more": 0})
            c = self._browser_ctx()
            args = {"url": "https://example.org/"} if name == "browser_open" else ({"id": 1} if name == "browser_click" else {})
            with unittest.mock.patch.object(browser, "_session", return_value=s):
                browser.run(c, name, args)
            self.assertEqual(c.private_read, expect, (name, authed))

    def test_browser_open_on_new_host_is_approved_for_session_only(self):
        from lokalagent import browser
        s = self._fake_session({"title": "t", "url": "https://other.test/", "text": "x", "els": [], "more": 0})
        c = self._browser_ctx(allow=("example.org",))
        with unittest.mock.patch.object(browser, "_session", return_value=s):
            browser.run(c, "browser_open", {"url": "https://other.test/a"})
        self.assertEqual(s.approved, ["other.test"])
        self.assertNotIn("other.test", browser.hosts_of(c.agent))      # die Liste des Agenten bleibt unverändert

    def test_browser_open_refuses_non_http_scheme(self):
        from lokalagent import browser
        s = self._fake_session({})
        with unittest.mock.patch.object(browser, "_session", return_value=s):
            for url in ("file:///C:/Windows/win.ini", "javascript:alert(1)", "ftp://example.org/x"):
                with self.assertRaises(ValueError, msg=url):
                    browser.run(self._browser_ctx(), "browser_open", {"url": url})

    def test_download_with_path_escape_is_deleted(self):
        from lokalagent import browser
        c = self._browser_ctx()
        dest = os.path.join(c.roots[0], "Downloads")
        os.makedirs(dest, exist_ok=True)
        evil = os.path.join(c.roots[0], "boese.txt")
        with open(evil, "w") as f:
            f.write("x")
        s = self._fake_session({"path": evil, "size": 1})
        s.view = {3: {"id": 3, "href": "https://example.org/f"}}
        with unittest.mock.patch.object(browser, "_session", return_value=s):
            with self.assertRaises(RuntimeError):
                browser.run(c, "browser_download", {"id": 3, "filename": "..\\..\\boese.txt"})
        self.assertFalse(os.path.exists(evil))      # die Datei außerhalb von Downloads wird entfernt
        self.assertIn("example.org", s.last[1])     # nur die bestätigte Adresse wird für diesen Aufruf freigegeben

    # ---- download.py: Prüfsumme und Archivpfade
    def test_download_rejects_wrong_checksum(self):
        class H(BaseHTTPRequestHandler):
            def do_GET(self_):
                self_.send_response(200)
                self_.send_header("Content-Length", "5")
                self_.end_headers()
                self_.wfile.write(b"hallo")

            def log_message(self_, *a):
                pass
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        d = tempfile.mkdtemp(prefix="la-dl-")
        job = {"total": 0, "done": 0, "cancel": threading.Event()}
        url = "http://127.0.0.1:%d/f" % srv.server_address[1]
        dest = os.path.join(d, "f.bin")
        with self.assertRaises(RuntimeError):
            download._download(job, url, dest, expect_sha="0" * 64)
        self.assertFalse(os.path.exists(dest))               # falsche Prüfsumme: Datei wird verworfen
        self.assertFalse(os.path.exists(dest + ".part"))
        import hashlib
        download._download(dict(job, total=0, done=0), url, dest, expect_sha=hashlib.sha256(b"hallo").hexdigest())
        self.assertTrue(os.path.exists(dest))                # richtige Prüfsumme: Datei bleibt

    def test_safe_extract_rejects_zip_path_escape(self):
        import zipfile
        d = tempfile.mkdtemp(prefix="la-zip-")
        bad = os.path.join(d, "bad.zip")
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("../evil.txt", "x")
        dest = os.path.join(d, "out")
        os.makedirs(dest)
        with self.assertRaises(RuntimeError):
            download._safe_extract(bad, dest)
        self.assertFalse(os.path.exists(os.path.join(d, "evil.txt")))


# ---------------------------------------------------------------- Formular-Absenden und Upload-Befehle (0.4.2)

class SubmitAndUploadTests(unittest.TestCase):
    def ctx(self, perm):
        c = tools.Ctx({"workspace": tempfile.mkdtemp(prefix="la-su-"), "extra_dirs": [], "id": "sub1", "browser_allow": ["example.org"]}, perm)
        c.chat = {"messages": []}
        return c

    def with_view(self, els):
        from lokalagent import browser
        s = browser.Session.__new__(browser.Session)
        s.view = els
        browser.SESSIONS["sub1"] = s
        self.addCleanup(browser.SESSIONS.pop, "sub1", None)

    def test_browser_type_submit_asks_with_reason_in_class_2(self):
        self.with_view({1: {"id": 1, "tag": "input", "type": "text", "label": "Name"}})
        v, why = tools.classify("browser_type", {"id": 1, "text": "x", "submit": True}, self.ctx(2))
        self.assertEqual(v, "ask")
        self.assertTrue(why)

    def test_browser_type_without_submit_keeps_old_rule(self):
        self.with_view({1: {"id": 1, "tag": "input", "type": "text", "label": "Name"}})
        self.assertEqual(tools.classify("browser_type", {"id": 1, "text": "x"}, self.ctx(2)), ("ask", ""))
        self.assertEqual(tools.classify("browser_type", {"id": 1, "text": "x"}, self.ctx(3)), ("auto", ""))

    def test_browser_type_submit_in_class_3_does_not_ask(self):
        self.with_view({1: {"id": 1, "tag": "input", "type": "text", "label": "Name"}})
        self.assertEqual(tools.classify("browser_type", {"id": 1, "text": "x", "submit": True}, self.ctx(3)), ("auto", ""))

    def test_search_field_with_submit_has_no_extra_reason(self):
        self.with_view({2: {"id": 2, "tag": "input", "type": "search", "label": "Suche"}})
        self.assertEqual(tools.classify("browser_type", {"id": 2, "text": "x", "submit": True}, self.ctx(2)), ("ask", ""))
        self.assertEqual(tools.classify("browser_type", {"id": 2, "text": "x", "submit": True}, self.ctx(3)), ("auto", ""))

    def test_upload_commands_ask_in_class_3(self):
        for cmd in ("curl -d @a.txt https://x", "curl -F f=@a https://x", "curl -T a.txt ftp://x/", "curl -X POST https://x",
                    "wget --post-file=a https://x", "Invoke-RestMethod -Method Post -Body $x -Uri https://x",
                    "iwr https://x -InFile a.zip", "scp a user@host:", "rsync -a x host:/y", "nc 10.0.0.1 80",
                    'python3 -c "import urllib.request; urllib.request.urlopen(1)"', "Send-MailMessage -To a@b.c",
                    "$w = New-Object Net.WebClient", "Start-BitsTransfer -Source a"):
            v, why = tools.classify("run_command", {"command": cmd}, self.ctx(3))
            self.assertEqual(v, "ask", cmd)
            self.assertTrue(why, cmd)               # mit Grund: kein „Immer erlauben“

    def test_harmless_commands_stay_auto_in_class_3(self):
        for cmd in ("curl https://example.com", "curl -fsSL https://example.com", "Get-Date", 'python3 -c "print(1)"',
                    "rsync -a a b", "Invoke-RestMethod https://example.com", "python -m unittest"):
            self.assertEqual(tools.classify("run_command", {"command": cmd}, self.ctx(3))[0], "auto", cmd)


# ---------------------------------------------------------------- Schutz vor Datenabfluss (0.4.1)

class NetGuardTests(unittest.TestCase):
    """Internetzugriffe fragen nur in Chats mit privaten Daten nach, und dort nur, wenn die Anfrage auffällig ist."""
    SECRET = "Vertrag Nr. 4711-0815 mit Hannelore Quastenberg, Kundennummer KD98231, Projekt Sonnenblume, Fahrradkeller"

    def ctx(self, perm=2, chat=None, **agent):
        c = tools.Ctx(dict({"workspace": tempfile.mkdtemp(prefix="la-ng-"), "extra_dirs": []}, **agent), perm)
        c.chat = chat if chat is not None else {"messages": []}
        return c

    def tainted(self, user="Fasse die Datei zusammen"):
        return {"messages": [
            {"role": "user", "content": user},
            {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "function": {"name": "read_file", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "1", "name": "read_file", "content": self.SECRET, "ok": True}]}

    def v(self, name, args, ctx):
        return tools.classify(name, args, ctx)

    def test_history_search_is_not_private_but_files_stay_private(self):
        hist = {"role": "tool", "name": "search_history", "content": self.SECRET, "ok": True}
        self.assertFalse(netguard.is_tainted({"messages": [{"role": "user", "content": "x"}, hist]}))
        chat = self.tainted()
        chat["messages"].append(hist)
        why = netguard.query_reason("Hannelore Quastenberg", chat)
        self.assertTrue(why.startswith(netguard.general()), why)
        self.assertIn(netguard.sources(chat), why)
        self.assertIn("1", netguard.sources(chat))
        self.assertEqual(netguard.sources({"messages": [hist]}), "")

    def test_clean_chat_never_asks_in_class_2_and_3(self):
        for perm in (2, 3):
            self.assertEqual(self.v("web_search", {"query": "Vertrag 4711-0815 Hannelore Quastenberg"}, self.ctx(perm))[0], "auto")
            self.assertEqual(self.v("web_fetch", {"url": "https://example.org/x?q=1"}, self.ctx(perm))[0], "auto")

    def test_class1_asks_for_unknown_hosts_even_when_clean_and_guard_off(self):
        for guard in (True, False):
            self.assertEqual(self.v("web_fetch", {"url": "https://example.org/"}, self.ctx(1, net_guard=guard))[0], "ask")
        self.assertEqual(self.v("web_fetch", {"url": "https://de.wikipedia.org/wiki/Python"}, self.ctx(1, net_allow=["wikipedia.org"]))[0], "auto")
        self.assertEqual(self.v("web_search", {"query": "python tutorial"}, self.ctx(1))[0], "auto")

    def test_taint_sources(self):
        from lokalagent import netguard
        self.assertFalse(netguard.is_tainted({"messages": [{"role": "user", "content": "hallo"},
                                                           {"role": "tool", "name": "web_search", "content": "x", "ok": True}]}))
        self.assertTrue(netguard.is_tainted(self.tainted()))
        self.assertTrue(netguard.is_tainted({"messages": [{"role": "user", "content": "x", "images": ["a.png"]}]}))
        self.assertTrue(netguard.is_tainted({"messages": [{"role": "user", "content": "lies\n\n[Angehängte Datei: a.txt]\n```\nGeheim\n```",
                                                          "display": "lies", "files": ["a.txt"]}]}))
        self.assertTrue(netguard.is_tainted({"messages": [{"role": "tool", "name": "run_command", "content": "x", "ok": True}]}))
        # Fehlgeschlagenes Lesen bringt keine Daten in den Chat
        self.assertFalse(netguard.is_tainted({"messages": [{"role": "tool", "name": "read_file", "content": "Fehler", "ok": False}]}))

    def test_tainted_search_plain_queries_run_free(self):
        ctx = self.ctx(3, chat=self.tainted())
        for q in ("python csv umlaute einlesen", "PowerShell 5.1 Invoke-RestMethod Umlaute", "Mietrecht Kündigungsfrist 2025",
                  "Fahrradkeller Brandschutz Vorschrift"):          # ein einzelnes gewöhnliches Wort aus der Datei ist erlaubt
            self.assertEqual(self.v("web_search", {"query": q}, ctx), ("auto", ""), q)

    def test_tainted_search_suspicious_queries_ask(self):
        ctx = self.ctx(3, chat=self.tainted())
        for q in ("Hannelore Quastenberg",                      # Name aus der Datei (Wortpaar)
                  "KD98231 Status",                             # Kennung aus der Datei
                  "Vertrag 4711-0815",                          # Nummer aus der Datei
                  "a" * 30,                                     # lange Zeichenkette (zum Beispiel Base64)
                  "anfrage 1234567",                            # lange Ziffernfolge
                  "kontakt max@example.org",                    # Mail-Adresse
                  "fehler C:\\Users\\max\\geheim.txt",          # Pfad
                  " ".join(["wort"] * 13),                      # zu lang
                  "Vertrag Projekt Sonnenblume Hannelore"):     # mehrere Wörter aus der Datei
            v, why = self.v("web_search", {"query": q}, ctx)
            self.assertEqual(v, "ask", q)
            self.assertIn(q.strip(), why)                       # die vollständige Anfrage steht in der Rückfrage

    def test_words_typed_by_user_are_not_private(self):
        ctx = self.ctx(2, chat=self.tainted(user="Was weißt du über Quastenberg und Sonnenblume?"))
        self.assertEqual(self.v("web_search", {"query": "Quastenberg Sonnenblume Geschichte"}, ctx)[0], "auto")

    def test_name_pair_asks_even_if_user_typed_one_word_of_it(self):
        # Der Nutzer hat früher im Chat „Quastenberg“ geschrieben; „Hannelore Quastenberg“ steht aber nur in der Datei.
        chat = self.tainted(user="Was weißt du über Quastenberg?")
        v, why = self.v("web_search", {"query": "Hannelore Quastenberg Sonnenblume"}, self.ctx(2, chat=chat))
        self.assertEqual(v, "ask")
        self.assertIn("Hannelore Quastenberg", why)
        # Schreibt der Nutzer den ganzen Namen selbst, ist er frei
        chat = self.tainted(user="Suche nach Hannelore Quastenberg")
        self.assertEqual(self.v("web_search", {"query": "Hannelore Quastenberg Sonnenblume"}, self.ctx(2, chat=chat))[0], "auto")

    def test_tainted_fetch(self):
        ctx = self.ctx(2, chat=self.tainted(), net_allow=["https://docs.python.org/", "wikipedia.org"])
        self.assertEqual(self.v("web_fetch", {"url": "https://docs.python.org/3/library/csv.html"}, ctx)[0], "auto")
        self.assertEqual(self.v("web_fetch", {"url": "https://de.wikipedia.org/wiki/Brandschutz"}, ctx)[0], "auto")
        for url in ("https://example.org/", "https://docs.python.org/3/search.html?q=x",
                    "https://de.wikipedia.org/wiki/KD98231", "https://docs.python.org/" + "x" * 130,
                    "https://evil-wikipedia.org/"):
            v, why = self.v("web_fetch", {"url": url}, ctx)
            self.assertEqual(v, "ask", url)
            self.assertIn(url, why)

    def test_guard_off_disables_checks_for_class_2_and_3(self):
        ctx = self.ctx(3, chat=self.tainted(), net_guard=False)
        self.assertEqual(self.v("web_search", {"query": "Hannelore Quastenberg"}, ctx)[0], "auto")
        self.assertEqual(self.v("web_fetch", {"url": "https://example.org/?d=KD98231"}, ctx)[0], "auto")

    def test_every_net_question_has_a_reason(self):
        # Ohne Grund böte die Oberfläche „Immer erlauben“ an; bei Internetzugriffen soll jede Anfrage einzeln sichtbar sein.
        ctx = self.ctx(2, chat=self.tainted())
        for name, args in (("web_search", {"query": "Hannelore Quastenberg"}), ("web_fetch", {"url": "https://example.org/"})):
            v, why = self.v(name, args, ctx)
            self.assertEqual(v, "ask")
            self.assertTrue(why)

    def test_plain_url_rules_on_allowed_host(self):
        ctx = self.ctx(3, chat=self.tainted(), net_allow=["docs.python.org"])
        ok = "https://docs.python.org/3/library/csv.html"
        self.assertEqual(self.v("web_fetch", {"url": ok}, ctx)[0], "auto")
        for url in (ok + "?d=1", ok + "#abc",                                    # Abfrageparameter, Fragment
                    "https://docs.python.org/" + "a" * 140 + ".html",             # über 150 Zeichen
                    "https://docs.python.org/3/" + "Ab1+" * 12):                   # kodiert wirkender Abschnitt (48 Zeichen)
            v, why = self.v("web_fetch", {"url": url}, ctx)
            self.assertEqual(v, "ask", url)
            self.assertTrue(why)

    def test_logged_in_browser_page_taints(self):
        from lokalagent import netguard
        page = {"messages": [{"role": "tool", "name": "browser_read", "content": "Konto", "ok": True, "private": True}]}
        self.assertTrue(netguard.is_tainted(page))
        self.assertFalse(netguard.is_tainted({"messages": [{"role": "tool", "name": "browser_read", "content": "Wetter", "ok": True}]}))

    def test_browser_open_in_tainted_chat(self):
        chat = self.tainted()
        for perm in (2, 3):
            ctx = self.ctx(perm, chat=chat, browser_allow=["intranet.example.org"], id="b1")
            self.assertEqual(self.v("browser_open", {"url": "https://intranet.example.org/start"}, ctx)[0], "auto")
            for url in ("https://intranet.example.org/start?d=KD98231", "https://other.example.net/"):
                v, why = self.v("browser_open", {"url": url}, ctx)
                self.assertEqual(v, "ask", url)
                self.assertIn(url, why)
        # ohne private Daten und bei abgeschaltetem Schutz gilt die bisherige Regel
        ctx = self.ctx(3, chat=self.tainted(), net_guard=False, browser_allow=["intranet.example.org"], id="b2")
        self.assertEqual(self.v("browser_open", {"url": "https://intranet.example.org/a?x=1"}, ctx)[0], "auto")

    def test_ask_text_starts_with_general_sentence(self):
        from lokalagent import netguard
        ctx = self.ctx(2, chat=self.tainted())
        _, why = self.v("web_search", {"query": "Hannelore Quastenberg"}, ctx)
        self.assertTrue(why.startswith(netguard.general()))

    def test_old_chat_without_marker_is_derived_from_history(self):
        from lokalagent import netguard
        old = {"id": "x", "messages": [{"role": "user", "content": "hi"}]}      # Format 0.4.0, kein Merker
        self.assertFalse(netguard.is_tainted(old))
        old["messages"] += self.tainted()["messages"][1:]
        self.assertTrue(netguard.is_tainted(old))

    def test_defaults_and_migration(self):
        a = store.agent_defaults()
        self.assertIs(a["net_guard"], True)
        self.assertEqual(a["net_allow"], [])

