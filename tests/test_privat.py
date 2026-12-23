"""Privat-Markierung bleibt und lässt sich aufheben, Schutz für .ssh und Löschbefehle, Zusammenfassen holt nichts zurück."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("LOKALAGENT_HOME", tempfile.mkdtemp(prefix="la-test-"))

from lokalagent import agent as agentmod, groups, netguard, privmark, store, tools  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.ws = tempfile.mkdtemp(prefix="la-ws-")
        self.addCleanup(shutil.rmtree, self.ws, ignore_errors=True)
        self.agent = store.get()["agents"][0]
        self.before = {c["id"] for c in store.chat_list()}
        self.addCleanup(self._clean)

    def _clean(self):
        for g in groups.all_groups():
            groups.dissolve(g["id"])
        for c in store.chat_list():
            if c["id"] not in self.before:
                groups.delete_chat(c["id"])

    def chat(self, title, content="Kunde Zebrafink GmbH zahlt spät", call="c1"):
        c = store.chat_new(self.agent["id"], title)
        c["messages"] = [{"role": "user", "content": "Lies die Datei", "ts": 1.0},
                         {"role": "assistant", "content": "", "tool_calls": [
                             {"id": call, "function": {"name": "read_file", "arguments": json.dumps({"path": title + ".txt"})}}]},
                         {"role": "tool", "name": "read_file", "tool_call_id": call, "content": content, "ts": 2.0}]
        store.chat_save(c)
        return c

    def project(self):
        g = groups.create("project", "Zuschnitt", self.ws, self.agent["id"])
        main = store.chat_get(g["chat"])
        main["messages"] = [{"role": "user", "content": "Was war?", "ts": 3.0}]
        store.chat_save(main)
        old = self.chat("angebot")
        groups.move(old, g["id"])
        return g, old

    def main_chat(self, g):
        return store.chat_get(g["chat"])


class KeptTest(Base):
    def check_still_private(self, g):
        main = self.main_chat(g)
        self.assertTrue(netguard.is_tainted(main))
        self.assertIn("Zebrafink", netguard.query_reason("Zebrafink GmbH Zahlung", main))     # Begriffe wirken weiter

    def test_stays_private_after_taking_out(self):
        g, old = self.project()
        groups.move(store.chat_get(old["id"]), "")
        self.check_still_private(g)

    def test_stays_private_after_delete_and_text_is_gone(self):
        g, old = self.project()
        groups.delete_chat(old["id"])
        self.check_still_private(g)
        with open(os.path.join(store.APPDIR, "private.json"), encoding="utf-8") as f:
            self.assertNotIn("zebrafink", f.read().lower())                 # nur Prüfsummen, kein Text

    def test_stays_private_after_dissolve(self):
        g, _ = self.project()
        groups.dissolve(g["id"])
        self.check_still_private(g)

    def test_unused_project_chat_inherits_nothing(self):
        g = groups.create("project", "Leer", self.ws, self.agent["id"])
        old = self.chat("angebot")
        groups.move(old, g["id"])
        groups.move(store.chat_get(old["id"]), "")
        self.assertFalse(netguard.is_tainted(self.main_chat(g)))


class LockTest(Base):
    def test_lift_and_restore(self):
        c = self.chat("angebot")
        netguard.lift(c, True)
        self.assertFalse(netguard.is_tainted(c))
        self.assertEqual(netguard.query_reason("Zebrafink GmbH", c), "")
        netguard.lift(c, False)
        self.assertTrue(netguard.is_tainted(c))

    def test_reading_again_locks_again(self):
        c = self.chat("angebot")
        netguard.lift(c, True)
        c["messages"].append({"role": "tool", "name": "read_file", "tool_call_id": "c2", "content": "Kunde Zebrafink GmbH zahlt spät", "ts": 9.0})
        self.assertTrue(netguard.is_tainted(c))           # derselbe Inhalt neu gelesen zählt wieder

    def test_lift_covers_kept_items(self):
        g, old = self.project()
        groups.delete_chat(old["id"])
        netguard.lift(self.main_chat(g), True)
        self.assertFalse(netguard.is_tainted(self.main_chat(g)))

    def test_record_goes_with_the_chat(self):
        c = self.chat("angebot")
        netguard.lift(c, True)
        groups.delete_chat(c["id"])
        self.assertEqual(privmark.record(c["id"]), {"kept": [], "lifted": []})

    def test_list_names_the_source(self):
        items = netguard.all_items(self.chat("angebot"))
        self.assertEqual([(i["kind"], i["label"]) for i in items], [("read", "angebot.txt")])


class BriefTest(Base):
    def run_brief(self, g, during):
        class Run:
            stop = mock.Mock(is_set=lambda: False)
            emit = staticmethod(lambda *a, **k: None)

        def summarize(*a, **k):
            during()
            return "Kurz"
        with mock.patch.object(agentmod, "summarize", summarize):
            agentmod.brief_archive(Run(), self.main_chat(g), self.agent, 8000, (None, "", {}))

    def test_deleted_chat_stays_deleted(self):
        g, old = self.project()
        self.run_brief(g, lambda: groups.delete_chat(old["id"]))
        self.assertIsNone(store.chat_get(old["id"]))

    def test_taken_out_chat_stays_out(self):
        g, old = self.project()
        self.run_brief(g, lambda: groups.move(store.chat_get(old["id"]), ""))
        self.assertNotIn("group", store.chat_get(old["id"]))

    def test_brief_is_saved(self):
        g, old = self.project()
        self.run_brief(g, lambda: None)
        self.assertEqual(store.chat_get(old["id"])["brief"]["text"], "Kurz")


class GuardTest(Base):
    def ctx(self, perm=3):
        ctx = tools.Ctx(dict(self.agent, workspace=self.ws, permission=perm), perm)
        ctx.chat = store.chat_new(self.agent["id"], "x")
        return ctx

    def test_ssh_folder_is_closed(self):
        home = tempfile.mkdtemp(prefix="la-home-")
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        os.makedirs(os.path.join(home, ".ssh"))
        with open(os.path.join(home, ".ssh", "id_test"), "w") as f:
            f.write("SCHLUESSEL")
        with mock.patch.object(tools, "SSH_DIR", lambda: os.path.realpath(os.path.join(home, ".ssh"))):
            ctx = self.ctx()
            with self.assertRaises(PermissionError):
                ctx.resolve(os.path.join(home, ".ssh", "id_test"))
            self.assertNotIn("SCHLUESSEL", tools.t_search_files({"pattern": "SCHL", "path": home}, ctx))

    def test_commands_ask(self):
        for cmd in ("type %USERPROFILE%\\.ssh\\id_ed25519", "cat ~/.ssh/id_rsa", "cd .ssh; ls", "git clean -fdx", "git -C x clean -f",
                    "find . -name '*.log' -delete", "curl -H 'X-LokalAgent: 1' http://127.0.0.1:8765/api/chats/1/private"):
            self.assertEqual(tools.classify("run_command", {"command": cmd}, self.ctx())[0], "ask", cmd)

    def test_harmless_commands_run(self):
        for cmd in ("git status", "git clean -n", "find . -name a", "python a.py", "type notes.ssh.txt", "dir my.sshkeys"):
            self.assertEqual(tools.classify("run_command", {"command": cmd}, self.ctx())[0], "auto", cmd)


if __name__ == "__main__":
    unittest.main()
