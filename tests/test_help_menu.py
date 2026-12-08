"""Help menu consolidation tests."""
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE / "bot-utility"), str(BASE)]

import help_ui


class HelpMenuMergeTests(unittest.TestCase):
    def test_notebook_and_schedule_share_one_entry(self):
        index = help_ui.command_index()
        self.assertIn("备忘录、待办与定时提醒", index)
        self.assertNotIn("定时提醒：.schedule help", index)
        self.assertIn(".notebook help", index)

    def test_tg_exclusion_only_hides_identity_entry(self):
        self.assertIn("身份与设置", help_ui.command_index())
        tg = help_ui.command_index(exclude=("my",))
        self.assertNotIn("身份与设置", tg)
        self.assertIn("9. 聊天与记忆", tg)
        self.assertNotIn("10. 聊天与记忆", tg)
        self.assertEqual(help_ui.service("9", exclude=("my",)).key, "chat")
        self.assertNotIn("身份与设置", help_ui.command_help("my", exclude=("my",)))
        self.assertNotIn("身份与设置", help_ui.command_help(exclude=("my",)))

    def test_notebook_help_contains_both_sections(self):
        text = help_ui.command_help("notebook")
        self.assertIn("笔记本用法", text)
        self.assertIn("定时提醒用法", text)


if __name__ == "__main__":
    unittest.main()
