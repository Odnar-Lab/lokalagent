"""Ordner, Projekte, Mehrfachaktionen und die Meldung zur Bild-Datei."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

os.environ.setdefault("LOKALAGENT_HOME", tempfile.mkdtemp(prefix="la-test-"))

from lokalagent import agent as agentmod, download, groups, llama, netguard, store, tools, vision  # noqa: E402


class GroupsTest(unittest.TestCase):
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
            if c["id"] not in self.before:          # nur die eigenen Testchats
                store.chat_delete(c["id"])

    def chat(self, title, text, private=False):
        c = store.chat_new(self.agent["id"], title)
        c["messages"].append({"role": "user", "content": text})
        if private:
            c["messages"].append({"role": "tool", "name": "read_file", "content": "Geheimwort Zebrafink", "tool_call_id": "x"})
        store.chat_save(c)
        return c

    def project(self, *chats):
        g = groups.create("project", "Zuschnitt", self.ws, self.agent["id"])
        for c in chats:
            groups.move(c, g["id"])
        return g, store.chat_get(g["chat"])

    def test_folder_only_sorts(self):
        c = self.chat("a", "hallo")
        g = groups.create("folder", "Büro")
        groups.move(c, g["id"])
        self.assertFalse(groups.is_archived(c))
        self.assertIsNone(groups.project_of(c))
        self.assertEqual({x["id"]: x["group"] for x in store.chat_list()}[c["id"]], g["id"])

    def test_moving_keeps_the_order(self):
        c = self.chat("a", "hallo")
        before = store.chat_get(c["id"])["updated"]
        groups.move(c, groups.create("folder", "F")["id"])
        self.assertEqual(store.chat_get(c["id"])["updated"], before)

    def test_archive_is_closed_and_comes_back(self):
        c = self.chat("alt", "Platten berechnen")
        g, main = self.project(c)
        self.assertTrue(groups.is_archived(c))
        self.assertFalse(groups.is_archived(main))
        with self.assertRaises(RuntimeError):
            agentmod.start(c, self.agent, "weiter", remote=False)
        groups.move(c, "")
        self.assertFalse(groups.is_archived(store.chat_get(c["id"])))

    def test_project_chat_stays(self):
        _, main = self.project()
        with self.assertRaises(ValueError):
            groups.move(main, "")

    def test_workspace_of_project(self):
        _, main = self.project()
        self.assertEqual(groups.apply_agent(main, self.agent)["workspace"], os.path.realpath(self.ws))

    def test_default_workspace_name(self):
        path = groups.default_workspace("Zuschnitt: 2027")
        self.assertIn("Zuschnitt_ 2027", os.path.basename(path))
        self.assertNotIn(":", os.path.basename(path))

    def test_workspace_must_not_reach_data_folder(self):
        for bad in (store.APPDIR, os.path.dirname(store.APPDIR), "relativ"):
            with self.assertRaises(ValueError):
                groups.create("project", "x", bad, self.agent["id"])
        self.assertEqual(groups.all_groups(), [])

    def test_knowledge_lists_old_chats(self):
        c = self.chat("Schnittplan", "Bitte drei Platten planen")
        _, main = self.project(c)
        block = groups.knowledge(main, 32768)
        self.assertIn("Schnittplan", block)
        self.assertIn("drei Platten", block)
        self.assertIn(c["id"], block)

    def test_search_reaches_archive(self):
        c = self.chat("Schnittplan", "Die Säge hat 3 mm Blattbreite")
        _, main = self.project(c)
        ctx = mock.Mock(chat=main)
        self.assertIn(c["id"], tools.t_search_history({"query": "Blattbreite"}, ctx))
        self.assertIn("3 mm", tools.t_search_history({"chat": c["id"], "index": 0}, ctx))
        with self.assertRaises(ValueError):
            tools.t_search_history({"chat": "000000000000", "query": "x"}, ctx)

    def test_private_archive_taints_project_chat(self):
        c = self.chat("privat", "lies die Datei", private=True)
        _, main = self.project(c)
        self.assertTrue(netguard.is_tainted(main))
        self.assertIn("Zebrafink", netguard.private_data(main)[1])
        groups.move(c, "")
        self.assertFalse(netguard.is_tainted(main))

    def test_deleting_project_chat_keeps_archive(self):
        c = self.chat("alt", "x")
        _, main = self.project(c)
        groups.forget(main)
        store.chat_delete(main["id"])
        self.assertEqual(groups.all_groups(), [])
        self.assertNotIn("group", store.chat_get(c["id"]))


def _model(name, mmproj=None, repo="wer/was"):
    return {"id": name, "name": name, "mmproj": mmproj, "repo": repo, "path": name}


class VisionTest(unittest.TestCase):
    BASE = "Qwen4-35B-A3B-Q4.gguf"
    MM = os.path.join("x", "mmproj-Qwen4-35B-A3B-f16.gguf")

    def test_sibling_by_name(self):
        other = _model(self.BASE, self.MM)
        self.assertEqual(vision.sibling(_model("Qwen4-35B-A3B-Uncensored-IQ4.gguf"), [other]), self.MM)
        self.assertIsNone(vision.sibling(_model("gemma-4b.gguf"), [other]))
        self.assertIsNone(vision.sibling(_model("Qwen4-35B-A3Bx.gguf"), [other]))

    def check(self, files, task="", model=None):
        model = model or _model("Text-Q4.gguf")
        with mock.patch.object(llama, "scan_models", return_value=[model]), \
                mock.patch.object(download, "hf_files", return_value=files), \
                mock.patch.object(download, "hf_task", return_value=task):
            return vision.check(model["id"])["state"]

    def test_states(self):
        self.assertEqual(self.check([], "text-generation"), "none")
        self.assertEqual(self.check([], "image-text-to-text"), "maybe")
        self.assertEqual(self.check([], ""), "unknown")
        self.assertEqual(self.check([{"file": "mmproj-f16.gguf", "size": 5, "mmproj": True}]), "download")
        self.assertEqual(self.check([], model=_model("a.gguf", "mm")), "present")
        self.assertEqual(self.check([], model=_model("a.gguf", repo=".")), "unknown")

    def test_related_model_means_download_not_link(self):
        base = _model(self.BASE, self.MM, repo="wer/basis")
        mine = _model("Qwen4-35B-A3B-Uncensored-IQ4.gguf", repo="wer/anders")
        files = {"wer/basis": [{"file": "mmproj-Qwen4-35B-A3B-f16.gguf", "size": 5, "mmproj": True}]}
        with mock.patch.object(llama, "scan_models", return_value=[base, mine]), \
                mock.patch.object(download, "hf_files", side_effect=lambda r: files.get(r, [])):
            got = vision.check(mine["id"])
        self.assertEqual((got["state"], got["repo"]), ("download", "wer/basis"))

    def test_offline_claims_nothing(self):
        model = _model("Text-Q4.gguf")
        with mock.patch.object(llama, "scan_models", return_value=[model]), \
                mock.patch.object(download, "hf_files", side_effect=OSError("offline")):
            self.assertEqual(vision.check(model["id"])["state"], "unknown")


if __name__ == "__main__":
    unittest.main()
