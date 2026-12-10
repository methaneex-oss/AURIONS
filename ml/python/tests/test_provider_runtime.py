import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurions_ml.provider_runtime import ProviderConfigurationError, chat, load_config, main, provider_error_code
from aurions_ml.model_performance import ModelPerformanceStore


class FakeResponse:
    def __init__(self, body):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return None

    def read(self, limit):
        return self.body[:limit]


class ProviderRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "provider.json"
        self.path.write_text(json.dumps({
            "base_url": "https://api.example.test/v1",
            "model": "test-model",
            "api_key_env": "AURIONS_TEST_PROVIDER_KEY",
            "timeout_seconds": 12,
            "max_tokens": 64,
        }), encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()
        os.environ.pop("AURIONS_TEST_PROVIDER_KEY", None)

    def test_request_configuration_auth_and_response(self):
        config = load_config(self.path)
        os.environ["AURIONS_TEST_PROVIDER_KEY"] = "not-for-logs"
        captured = {}

        def opener(request, timeout):
            captured.update(
                url=request.full_url,
                headers=request.headers,
                payload=json.loads(request.data),
                timeout=timeout,
            )
            return FakeResponse(json.dumps({
                "choices": [{"message": {"content": "ok"}}]
            }).encode())

        self.assertEqual(chat(config, "hello", opener=opener), "ok")
        self.assertEqual(captured["url"], "https://api.example.test/v1/chat/completions")
        self.assertEqual(captured["payload"]["model"], "test-model")
        self.assertEqual(captured["payload"]["messages"], [{"role": "user", "content": "hello"}])
        self.assertEqual(captured["payload"]["max_tokens"], 64)
        self.assertEqual(captured["timeout"], 12)
        self.assertEqual(captured["headers"]["Authorization"], "Bearer not-for-logs")

    def test_loopback_http_allowed_without_credentials(self):
        self.path.write_text(json.dumps({
            "base_url": "http://127.0.0.1:11434/v1", "model": "local"
        }), encoding="utf-8")
        config = load_config(self.path)
        response = FakeResponse(json.dumps({
            "choices": [{"message": {"content": "local answer"}}]
        }).encode())
        self.assertEqual(
            chat(config, "hi", opener=lambda request, timeout: response),
            "local answer",
        )

    def test_remote_http_and_host_suffix_rejected(self):
        for url in ("http://provider.example/v1", "http://localhost.evil.test/v1"):
            self.path.write_text(json.dumps({"base_url": url, "model": "x"}))
            with self.assertRaises(ProviderConfigurationError):
                load_config(self.path)

    def test_explicit_route_restrictions(self):
        self.path.write_text(json.dumps({
            "base_url": "https://api.example.test/v1", "model": "remote"
        }), encoding="utf-8")
        with self.assertRaisesRegex(ProviderConfigurationError, "loopback"):
            load_config(self.path, route="local")
        self.path.write_text(json.dumps({
            "base_url": "http://127.0.0.1:11434/v1", "model": "local"
        }), encoding="utf-8")
        with self.assertRaisesRegex(ProviderConfigurationError, "HTTPS"):
            load_config(self.path, route="cloud")
        self.assertEqual(load_config(self.path, route="local")["model"], "local")

    def test_missing_credential_rejected_without_request(self):
        config = load_config(self.path)
        os.environ.pop("AURIONS_TEST_PROVIDER_KEY", None)
        with self.assertRaisesRegex(ProviderConfigurationError, "unset"):
            chat(config, "hi", opener=lambda *args, **kwargs: self.fail("must not send"))

    def test_config_bounds_and_type_validation(self):
        invalid_configs = [
            {"base_url": "https://example.test", "model": "m", "max_tokens": True},
            {"base_url": "https://example.test", "model": "m", "timeout_seconds": 0},
            {"base_url": "https://example.test", "model": "m", "timeout_seconds": 20, "total_timeout_seconds": 19},
            {"base_url": "https://example.test", "model": "m", "api_key_env": "BAD-NAME"},
            {"base_url": "https://user:pass@example.test", "model": "m"},
            {"base_url": "https://example.test/v1?token=x", "model": "m"},
            {"base_url": "https://example.test", "model": "m", "extra": "ignored"},
            {"base_url": "https://example.test", "model": "x" * 1025},
        ]
        for config in invalid_configs:
            self.path.write_text(json.dumps(config), encoding="utf-8")
            with self.subTest(config=config), self.assertRaises(ProviderConfigurationError):
                load_config(self.path)

    def test_malformed_provider_response_and_redacted_http_error(self):
        config = load_config(self.path)
        with patch.dict(os.environ, {"AURIONS_TEST_PROVIDER_KEY": "secret"}):
            with self.assertRaisesRegex(RuntimeError, "format"):
                chat(config, "hi", opener=lambda request, timeout: FakeResponse(b"not-json"))

            def error_opener(request, timeout):
                raise __import__("urllib.error").error.HTTPError(
                    request.full_url, 401, "bad", None, None
                )

            with self.assertRaisesRegex(RuntimeError, "HTTP 401") as caught:
                chat(config, "hi", opener=error_opener)
            self.assertNotIn("secret", str(caught.exception))

    def test_empty_oversized_prompt_and_response_rejected(self):
        config = load_config(self.path)
        config["api_key_env"] = ""
        with self.assertRaises(ValueError):
            chat(config, "  ", opener=lambda *args, **kwargs: self.fail())
        with self.assertRaises(ValueError):
            chat(config, "x" * 65537, opener=lambda *args, **kwargs: self.fail())
        with self.assertRaisesRegex(RuntimeError, "1 MiB"):
            chat(config, "ok", opener=lambda request, timeout: FakeResponse(b"x" * 1048577))

    def test_redirect_is_rejected_before_credentials_can_be_forwarded(self):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        class RedirectHandler(BaseHTTPRequestHandler):
            def do_POST(self):
                self.server.received.append((self.path, self.headers.get("Authorization")))
                self.send_response(307)
                self.send_header("Location", self.server.redirect_target)
                self.end_headers()

            def log_message(self, format, *args):
                return

        server = HTTPServer(("127.0.0.1", 0), RedirectHandler)
        server.received = []
        server.redirect_target = f"http://127.0.0.1:{server.server_port}/credential-capture"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            config = {
                "base_url": f"http://127.0.0.1:{server.server_port}/v1",
                "model": "local-test",
                "api_key_env": "AURIONS_TEST_PROVIDER_KEY",
                "timeout_seconds": 5,
                "max_tokens": 32,
            }
            with patch.dict(os.environ, {"AURIONS_TEST_PROVIDER_KEY": "redirect-secret"}):
                with self.assertRaisesRegex(RuntimeError, "HTTP 307"):
                    chat(config, "test prompt")
            self.assertEqual(len(server.received), 1)
            self.assertEqual(server.received[0][0], "/v1/chat/completions")
            self.assertEqual(server.received[0][1], "Bearer redirect-secret")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_cli_reads_prompt_from_stdin_without_argument_exposure(self):
        with patch("sys.argv", ["aurions-provider", "--config", str(self.path), "--route", "cloud", "--stdin"]), \
             patch("sys.stdin") as stdin, patch("aurions_ml.provider_runtime.chat", return_value="response") as mocked_chat, \
             patch("sys.stdout") as stdout:
            stdin.isatty.return_value = False
            stdin.read.return_value = "private prompt from pipe"
            self.assertEqual(main(), 0)
            mocked_chat.assert_called_once()
            self.assertEqual(mocked_chat.call_args.args[1], "private prompt from pipe")
            stdout.write.assert_called()

    def test_cli_reports_configured_model_identity_only_when_requested(self):
        with patch("sys.argv", [
            "aurions-provider", "--config", str(self.path), "--route", "cloud",
            "--report-model", "--stdin",
        ]), patch("sys.stdin") as stdin, \
             patch("aurions_ml.provider_runtime.chat", return_value="model response"), \
             patch("sys.stdout") as stdout:
            stdin.isatty.return_value = False
            stdin.read.return_value = "safe test prompt"
            self.assertEqual(main(), 0)
            rendered = "".join(
                call.args[0] for call in stdout.write.call_args_list if call.args
            )
            self.assertEqual(
                rendered,
                "AURIONS_PROVIDER_CONFIGURED_MODEL_HEX:746573742d6d6f64656c\n"
                "AURIONS_PROVIDER_PROMPT_SHA256:" + hashlib.sha256(b"safe test prompt").hexdigest() + "\n"
                "model response\n",
            )

    def test_cli_rejects_oversized_stdin_before_network(self):
        with patch("sys.argv", ["aurions-provider", "--config", str(self.path), "--route", "cloud", "--stdin"]), \
             patch("sys.stdin") as stdin, patch("aurions_ml.provider_runtime.chat") as mocked_chat, \
             patch("sys.stderr"):
            stdin.isatty.return_value = False
            stdin.read.return_value = "x" * 65537
            self.assertEqual(main(), 1)
            mocked_chat.assert_not_called()

    def test_transient_http_retries_honor_retry_after_and_limit(self):
        config = load_config(self.path)
        config["api_key_env"] = ""
        config["max_retries"] = 2
        config["retry_backoff_seconds"] = 0.25
        attempts = []
        sleeps = []

        def opener(request, timeout):
            attempts.append(request.full_url)
            if len(attempts) < 3:
                error = __import__("urllib.error").error.HTTPError(
                    request.full_url, 429, "busy", {"Retry-After": "1.5"}, None
                )
                raise error
            return FakeResponse(json.dumps({
                "choices": [{"message": {"content": "recovered"}}]
            }).encode())

        self.assertEqual(
            chat(config, "hello", opener=opener, sleep=sleeps.append),
            "recovered",
        )
        self.assertEqual(len(attempts), 3)
        self.assertEqual(sleeps, [1.5, 1.5])

    def test_non_transient_http_error_is_not_retried(self):
        config = load_config(self.path)
        config["api_key_env"] = ""
        config["max_retries"] = 3
        attempts = []

        def opener(request, timeout):
            attempts.append(1)
            raise __import__("urllib.error").error.HTTPError(
                request.full_url, 401, "bad", None, None
            )

        with self.assertRaisesRegex(RuntimeError, "HTTP 401"):
            chat(config, "hello", opener=opener, sleep=lambda _: self.fail())
        self.assertEqual(attempts, [1])

    def test_retry_configuration_bounds(self):
        for key, value in (("max_retries", -1), ("max_retries", 4), ("retry_backoff_seconds", -0.1), ("retry_backoff_seconds", 10.1)):
            self.path.write_text(json.dumps({
                "base_url": "https://example.test", "model": "m", key: value
            }), encoding="utf-8")
            with self.subTest(key=key, value=value), self.assertRaises(ProviderConfigurationError):
                load_config(self.path)

    def test_provider_error_codes_are_stable_and_non_secret(self):
        cases = [
            (ProviderConfigurationError("credential environment variable is unset: SECRET"), "credential"),
            (ProviderConfigurationError("cloud route requires HTTPS"), "route"),
            (RuntimeError("provider inference exceeded total timeout"), "timeout"),
            (RuntimeError("provider returned HTTP 401"), "authentication"),
            (RuntimeError("provider request failed: URLError"), "transport"),
            (RuntimeError("provider response did not match chat-completions format"), "response"),
            (ValueError("prompt exceeds 65536 UTF-8 bytes"), "input"),
        ]
        for error, expected in cases:
            with self.subTest(error=str(error)):
                self.assertEqual(provider_error_code(error), expected)

    def test_cli_check_validates_without_network_and_redacts_credentials(self):
        with patch("sys.argv", ["aurions-provider", "--config", str(self.path), "--route", "cloud", "--check"]), \
             patch.dict(os.environ, {"AURIONS_TEST_PROVIDER_KEY": "secret-value"}), \
             patch("aurions_ml.provider_runtime.chat") as mocked_chat, \
             patch("sys.stdout") as stdout:
            self.assertEqual(main(), 0)
            mocked_chat.assert_not_called()
            rendered = "".join(call.args[0] for call in stdout.write.call_args_list if call.args)
            self.assertIn('"status": "ready"', rendered)
            self.assertIn('"credential_configured": true', rendered)
            self.assertNotIn("secret-value", rendered)


    def test_total_timeout_caps_attempts_and_backoff(self):
        config = load_config(self.path)
        config["api_key_env"] = ""
        config["timeout_seconds"] = 10
        config["total_timeout_seconds"] = 10
        config["max_retries"] = 3
        config["retry_backoff_seconds"] = 8
        clock = [0.0]
        sleeps = []
        attempts = []

        def fake_monotonic():
            return clock[0]

        def fake_sleep(seconds):
            sleeps.append(seconds)
            clock[0] += seconds

        def opener(request, timeout):
            attempts.append(timeout)
            clock[0] += 1
            raise __import__("urllib.error").error.URLError("temporary")

        with patch("aurions_ml.provider_runtime.time.monotonic", side_effect=fake_monotonic), \
             self.assertRaisesRegex(RuntimeError, "total timeout"):
            chat(config, "hello", opener=opener, sleep=fake_sleep)
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0], 10)
        self.assertEqual(attempts[1], 1)
        self.assertEqual(sleeps, [8])

    def test_total_timeout_is_reported_in_check_output(self):
        with patch("sys.argv", ["aurions-provider", "--config", str(self.path), "--route", "cloud", "--check"]), \
             patch.dict(os.environ, {"AURIONS_TEST_PROVIDER_KEY": "secret-value"}), \
             patch("sys.stdout") as stdout:
            self.assertEqual(main(), 0)
            rendered = "".join(call.args[0] for call in stdout.write.call_args_list if call.args)
            self.assertIn('"total_timeout_seconds": 180', rendered)

    def test_cli_check_reports_missing_credential_without_network(self):
        with patch("sys.argv", ["aurions-provider", "--config", str(self.path), "--route", "cloud", "--check"]), \
             patch("aurions_ml.provider_runtime.chat") as mocked_chat, \
             patch("sys.stderr") as stderr:
            os.environ.pop("AURIONS_TEST_PROVIDER_KEY", None)
            self.assertEqual(main(), 1)
            mocked_chat.assert_not_called()
            rendered = "".join(call.args[0] for call in stderr.write.call_args_list if call.args)
            self.assertIn("credential environment variable is unset", rendered)


    def test_live_provider_call_uses_persisted_task_scoped_model_choice(self):
        self.path.write_text(json.dumps({
            "base_url": "https://api.example.test/v1",
            "model": "model-a",
            "api_key_env": "",
            "model_selection": {
                "task_domain": "code_generation",
                "database_path": "model-performance.sqlite3",
                "candidates": ["model-a", "model-b"],
            },
        }), encoding="utf-8")
        config = load_config(self.path, route="cloud")
        store = ModelPerformanceStore(config["model_selection"]["database_path"])
        store.record_outcome(
            evaluation_ref="a-failure", task_domain="code_generation",
            model_ref="model-a", success=False, source_ref="task:a",
        )
        for index in range(4):
            store.record_outcome(
                evaluation_ref=f"b-success-{index}", task_domain="code_generation",
                model_ref="model-b", success=True, source_ref=f"task:b:{index}",
            )
        captured = {}

        def opener(request, timeout):
            captured.update(payload=json.loads(request.data), url=request.full_url)
            return FakeResponse(json.dumps({
                "choices": [{"message": {"content": "selected model response"}}]
            }).encode())

        self.assertEqual(chat(config, "implement a parser", opener=opener), "selected model response")
        self.assertEqual(captured["payload"]["model"], "model-b")
        self.assertEqual(config["model"], "model-b")
        self.assertEqual(config["model_selection_trace"]["task_domain"], "code_generation")
        self.assertEqual(config["model_selection_trace"]["trials"], 4)

    def test_provider_selection_does_not_transfer_evidence_between_domains(self):
        self.path.write_text(json.dumps({
            "base_url": "https://api.example.test/v1",
            "model": "model-a",
            "api_key_env": "",
            "model_selection": {
                "task_domain": "code_generation",
                "database_path": "model-performance.sqlite3",
                "candidates": ["model-a", "model-b"],
            },
        }), encoding="utf-8")
        config = load_config(self.path, route="cloud")
        store = ModelPerformanceStore(config["model_selection"]["database_path"])
        for index in range(6):
            store.record_outcome(
                evaluation_ref=f"summary-b-{index}", task_domain="summarization",
                model_ref="model-b", success=True, source_ref=f"summary:{index}",
            )
        captured = {}

        def opener(request, timeout):
            captured["model"] = json.loads(request.data)["model"]
            return FakeResponse(json.dumps({
                "choices": [{"message": {"content": "domain-isolated response"}}]
            }).encode())

        self.assertEqual(chat(config, "write a parser", opener=opener), "domain-isolated response")
        # With no code-generation evidence, deterministic tie-breaking selects model-a.
        # The six summarization successes for model-b must not leak into this decision.
        self.assertEqual(captured["model"], "model-a")
        self.assertEqual(config["model_selection_trace"]["trials"], 0)

    def test_model_selection_config_rejects_ambiguous_or_unsafe_candidates(self):
        base = {
            "base_url": "https://api.example.test/v1",
            "model": "model-a",
            "model_selection": {
                "task_domain": "code_generation",
                "database_path": "model-performance.sqlite3",
                "candidates": ["model-a", "model-a"],
            },
        }
        self.path.write_text(json.dumps(base), encoding="utf-8")
        with self.assertRaisesRegex(ProviderConfigurationError, "unique"):
            load_config(self.path, route="cloud")
        base["model_selection"]["candidates"] = ["model-a", " model-a "]
        self.path.write_text(json.dumps(base), encoding="utf-8")
        with self.assertRaisesRegex(ProviderConfigurationError, "unique"):
            load_config(self.path, route="cloud")
        base["model_selection"]["candidates"] = ["model-b", "model-c"]
        self.path.write_text(json.dumps(base), encoding="utf-8")
        with self.assertRaisesRegex(ProviderConfigurationError, "include the default"):
            load_config(self.path, route="cloud")
        base["model_selection"]["candidates"] = ["model-a", "model-b"]
        base["model_selection"]["database_path"] = ":memory:"
        self.path.write_text(json.dumps(base), encoding="utf-8")
        with self.assertRaisesRegex(ProviderConfigurationError, "persistent"):
            load_config(self.path, route="cloud")


if __name__ == "__main__":
    unittest.main()
