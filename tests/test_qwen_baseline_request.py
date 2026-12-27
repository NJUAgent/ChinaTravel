import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError


def load_generate():
    directory = Path(__file__).resolve().parents[1] / "benchmarks/qwen3-8b-nesy-plan"
    spec = importlib.util.spec_from_file_location("qwen_baseline_generate", directory / "generate.py")
    module = importlib.util.module_from_spec(spec)
    with patch.object(sys, "path", sys.path.copy()):
        sys.path.insert(0, str(directory))
        spec.loader.exec_module(module)
    return module


def completion(text):
    return io.StringIO(json.dumps({"usage": {"completion_tokens": 1}, "choices": [{"text": text}]}))


class QwenBaselineRequestTest(unittest.TestCase):
    def test_prompt_budget_and_client_json_repair(self):
        module = load_generate()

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

    def model(self, module, outcomes):
        tokenizer = Mock(return_value={"input_ids": [0] * 10})
        tokenizer.apply_chat_template.return_value = "prompt"
        model = module.QwenBaseline(tokenizer, "http://localhost:8000")
        model.opener = Mock()
        model.opener.open.side_effect = outcomes
        return model

    def test_transient_failures_are_retried_with_the_same_request(self):
        module = load_generate()
        failures = {
            "timeout": lambda: TimeoutError(),
            "connection": lambda: URLError("refused"),
            "429": lambda: HTTPError("url", 429, "busy", {"Retry-After": "40"}, None),
            "503": lambda: HTTPError("url", 503, "down", {}, None),
            "truncated body": lambda: io.StringIO("{"),
            "no choices": lambda: io.StringIO('{"usage": {"completion_tokens": 1}, "choices": []}'),
            "no usage": lambda: io.StringIO('{"choices": [{"text": "x"}]}'),
        }
        for name, failure in failures.items():
            with self.subTest(name), patch.object(module.time, "sleep") as sleep:
                model = self.model(module, [failure(), failure(), completion('{"answer": 1}')])
                self.assertEqual(json.loads(model([], one_line=False, json_mode=True)), {"answer": 1})
                self.assertEqual(model.output_token_count, 1)
                requests = [call.args[0] for call in model.opener.open.call_args_list]
                self.assertEqual(len(requests), 3)
                self.assertEqual(len({request.data for request in requests}), 1)
                if name == "429":
                    self.assertEqual(sleep.call_args_list[0].args, (40,))

        with self.subTest("exhausted"), patch.object(module.time, "sleep"):
            model = self.model(module, [io.StringIO("{") for _ in range(4)])
            with self.assertRaises(module.ModelServerError):
                model([], one_line=False, json_mode=True)
            self.assertEqual(model.opener.open.call_count, 4)

    def test_permanent_errors_and_model_outcomes_are_not_retried(self):
        module = load_generate()
        with patch.object(module.time, "sleep") as sleep:
            model = self.model(module, [HTTPError("url", 401, "denied", {}, None)])
            with self.assertRaises(module.ModelServerError):
                model([], one_line=False, json_mode=True)
            for text in ('{"target_city": "巴塞罗那"}', "not json"):
                with self.subTest(text):
                    model = self.model(module, [completion(text)])
                    model([], one_line=False, json_mode=True)
                    self.assertEqual(model.opener.open.call_count, 1)
            sleep.assert_not_called()

    def test_failed_attempts_do_not_use_search_time(self):
        module = load_generate()
        clock = SimpleNamespace(now=100.0)

        def advance(seconds):
            clock.now += seconds

        def fail(*args, **kwargs):
            advance(300)
            raise TimeoutError

        def succeed(*args, **kwargs):
            advance(10)
            return completion("ok")

        model = self.model(module, None)
        model.opener.open.side_effect = lambda *args, **kwargs: next(steps)(*args, **kwargs)
        steps = iter((fail, succeed))
        model.agent = SimpleNamespace(time_before_search=100.0, llm_inference_time_count=0.0)
        with patch.object(module, "time", Mock(time=lambda: clock.now, sleep=advance)):
            before = clock.now
            model([], one_line=False, json_mode=False)
            model.agent.llm_inference_time_count += clock.now - before
        self.assertAlmostEqual(model.agent.llm_inference_time_count, 10)
        self.assertAlmostEqual(clock.now - model.agent.time_before_search, 10)
