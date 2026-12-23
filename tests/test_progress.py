"""Wiederholungs-Hinweis und „Jetzt antworten“."""
import unittest

from lokalagent import agent


class ProgressTest(unittest.TestCase):
    def setUp(self):
        self.run_ = agent.Run("c", False)

    def hints(self):
        return [e for e in self.run_.events if e["type"] == "loop_hint"]

    def see(self, name, args, n=1):
        for _ in range(n):
            agent._count_target(self.run_, name, args)

    def test_hint_once_despite_other_calls_between(self):
        for i in range(12):
            self.see("web_fetch", {"url": "http://a"})
            self.see("web_fetch", {"url": "http://b%d" % i})
        self.assertEqual(len(self.hints()), 1)

    def test_no_hint_below_limit_or_for_other_sections(self):
        self.see("read_file", {"path": "a"}, agent.TARGET_HINT - 1)
        for i in range(20):
            self.see("read_file", {"path": "big", "offset": i * 100 + 1})
        self.assertEqual(self.hints(), [])

    def test_word_order_and_purpose_do_not_matter(self):
        self.see("web_search", {"query": "Kalt Schrank", "purpose": "x"}, 4)
        self.see("web_search", {"query": "schrank kalt", "purpose": "y"}, 4)
        self.assertEqual(len(self.hints()), 1)

    def test_answer_now(self):
        self.assertFalse(agent.answer_now("fehlt"))
        agent.RUNS[self.run_.id] = self.run_
        try:
            self.assertTrue(agent.answer_now(self.run_.id))
            self.assertTrue(self.run_.answer_now)
        finally:
            agent.RUNS.pop(self.run_.id)


if __name__ == "__main__":
    unittest.main()
