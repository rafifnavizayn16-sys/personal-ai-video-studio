import unittest

from agent_worker import build_role_worker_prompt, validate_role_result


class RoleWorkerTests(unittest.TestCase):
    def test_prompt_is_explicitly_text_only(self):
        prompt = build_role_worker_prompt(
            "modeler_rigger",
            "Episode 1",
            "Buat spesifikasi model dan rig karakter.",
        )
        self.assertIn("hasil teks/perencanaan saja", prompt)
        self.assertIn("Jangan mengklaim", prompt)
        self.assertIn("Dependensi / pekerjaan manual", prompt)

    def test_unknown_role_is_rejected(self):
        with self.assertRaises(ValueError):
            build_role_worker_prompt("unknown", "Episode", "Task")

    def test_short_result_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_role_result("terlalu pendek")


if __name__ == "__main__":
    unittest.main()
