import json
import unittest

from agent_orchestrator import ROLE_KEYS, build_head_producer_prompt, parse_head_producer_plan


class HeadProducerPlanTests(unittest.TestCase):
    def valid_plan(self):
        return {
            "episode_logline": "Razza belajar memahami makeup.",
            "creative_direction": "Komedi ringan dan edukatif.",
            "tasks": {key: f"Instruksi untuk {key}" for key in ROLE_KEYS},
            "owner_questions": [],
            "blocked_capabilities": ["Render 3D belum tersambung"],
        }

    def test_prompt_marks_output_as_plan_not_completed_work(self):
        prompt = build_head_producer_prompt("Makeup Story", "Episode 1", "Brief")
        self.assertIn("planning only", prompt)
        self.assertIn("Return ONLY valid JSON", prompt)
        self.assertIn("qc_inspector", prompt)

    def test_valid_plan_is_parsed(self):
        plan = self.valid_plan()
        parsed = parse_head_producer_plan(json.dumps(plan))
        self.assertEqual(parsed["tasks"].keys(), plan["tasks"].keys())

    def test_json_fence_is_supported(self):
        plan = self.valid_plan()
        parsed = parse_head_producer_plan("```json\n" + json.dumps(plan) + "\n```")
        self.assertEqual(parsed["episode_logline"], plan["episode_logline"])

    def test_missing_division_is_rejected(self):
        plan = self.valid_plan()
        del plan["tasks"]["video_editor"]
        with self.assertRaises(ValueError):
            parse_head_producer_plan(json.dumps(plan))

    def test_non_json_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_head_producer_plan("rencana episode bagus")


if __name__ == "__main__":
    unittest.main()
