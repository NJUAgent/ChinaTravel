import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch


class QwenBaselineRequestTest(unittest.TestCase):
    def test_prompt_budget_and_client_json_repair(self):
        directory = Path(__file__).resolve().parents[1] / "benchmarks/qwen3-8b-nesy-plan"
        spec = importlib.util.spec_from_file_location("qwen_baseline_generate", directory / "generate.py")
        module = importlib.util.module_from_spec(spec)
        with patch.object(sys, "path", sys.path.copy()):
            sys.path.insert(0, str(directory))
            spec.loader.exec_module(module)

        for length, budget in ((4096, 4096), (4097, 4095), (8191, 1), (8192, None)):
            with self.subTest(prompt_tokens=length):
                tokenizer = Mock(return_value={"input_ids": [0] * length})
                tokenizer.apply_chat_template.return_value = "prompt"
                model = module.QwenBaseline(tokenizer, "http://localhost:8000")
                model.opener = Mock()
                model.opener.open.return_value = io.StringIO(json.dumps({
                    "usage": {"completion_tokens": 1},
                    "choices": [{"text": '<think>\nreasoning</think>\n\n{"answer": 1}'}],
                }))
                response = model([], one_line=False, json_mode=True)
                self.assertEqual(model.input_token_maxx, length)
                self.assertTrue(tokenizer.apply_chat_template.call_args.kwargs["enable_thinking"])
                if budget is None:
                    model.opener.open.assert_not_called()
                    self.assertIn("8192", response)
                else:
                    request = model.opener.open.call_args.args[0]
                    payload = json.loads(request.data)
                    self.assertTrue(request.full_url.endswith("/v1/completions"))
                    self.assertEqual(payload["max_tokens"], budget)
                    self.assertNotIn("response_format", payload)
                    self.assertEqual(json.loads(response), {"answer": 1})
