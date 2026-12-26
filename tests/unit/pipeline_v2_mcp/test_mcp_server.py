import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from pipeline_v2_mcp import server, tools


EXPECTED_TOOLS = {
    "preflight",
    "run_batch",
    "run_loop",
    "knowledge_audit",
    "code_map_validate",
    "change_impact",
    "knowledge_export",
    "query_ledger",
}


def _fresh_state():
    return {"initialized": False}


class HandshakeTest(unittest.TestCase):
    def test_initialize_echoes_supported_protocol_version(self):
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
        }
        response = server.handle_message(message, _fresh_state())
        result = response["result"]
        self.assertEqual(result["protocolVersion"], "2025-06-18")
        self.assertIn("tools", result["capabilities"])
        self.assertEqual(result["serverInfo"]["name"], "veripipe-pipeline-v2")

    def test_initialize_falls_back_for_unknown_version(self):
        message = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "1999-01-01"},
        }
        response = server.handle_message(message, _fresh_state())
        self.assertEqual(response["result"]["protocolVersion"], server.DEFAULT_PROTOCOL_VERSION)

    def test_initialized_notification_has_no_response(self):
        state = _fresh_state()
        response = server.handle_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}, state
        )
        self.assertIsNone(response)
        self.assertTrue(state["initialized"])

    def test_invalid_jsonrpc_envelope_is_rejected(self):
        response = server.handle_message({"method": "tools/list"}, _fresh_state())
        self.assertEqual(response["error"]["code"], server.INVALID_REQUEST)

    def test_unknown_method_returns_method_not_found(self):
        response = server.handle_message(
            {"jsonrpc": "2.0", "id": 9, "method": "resources/list"}, _fresh_state()
        )
        self.assertEqual(response["error"]["code"], server.METHOD_NOT_FOUND)


class ToolsListTest(unittest.TestCase):
    def test_external_schema_requires_offline_inputs(self):
        schema = next(t["inputSchema"] for t in tools.list_tools() if t["name"] == "run_batch")
        self.assertIn("external", schema["properties"]["executor"]["enum"])
        self.assertEqual(schema["if"]["properties"]["executor"]["const"], "external")
        self.assertEqual(set(schema["then"]["required"]), {"dry_run", "adapter", "semantic_map", "report"})
        self.assertIs(schema["then"]["properties"]["dry_run"]["const"], True)

    def test_tools_list_exposes_all_tools_with_schemas(self):
        response = server.handle_message(
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, _fresh_state()
        )
        listed = response["result"]["tools"]
        self.assertEqual({tool["name"] for tool in listed}, EXPECTED_TOOLS)
        for tool in listed:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertNotIn("handler", tool)


class ToolCallTest(unittest.TestCase):
    def _call(self, name, arguments):
        response = server.handle_message(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
            _fresh_state(),
        )
        return response["result"]

    def test_unknown_tool_is_error_result(self):
        result = self._call("does-not-exist", {})
        self.assertTrue(result["isError"])
        self.assertIn("unknown tool", result["content"][0]["text"])

    def test_missing_required_argument_is_error_result(self):
        result = self._call("run_loop", {})
        self.assertTrue(result["isError"])
        self.assertIn("adapter", result["content"][0]["text"])

    def test_query_ledger_missing_file_is_error(self):
        result = self._call("query_ledger", {"ledger": "/nonexistent/ledger.sqlite", "op": "all_batches"})
        self.assertTrue(result["isError"])
        self.assertIn("not found", result["content"][0]["text"])

    def test_code_map_validate_missing_file_fails_closed(self):
        result = self._call("code_map_validate", {"code_map": "/nonexistent/code-map.yaml"})
        self.assertTrue(result["isError"])
        self.assertEqual(result["structuredContent"]["module"], "code_map")
        self.assertNotEqual(result["structuredContent"]["returncode"], 0)

    def test_external_rejects_unsafe_inputs_before_launch(self):
        valid = {
            "executor": "external", "dry_run": True, "adapter": "adapter.json",
            "semantic_map": "map.yaml", "report": "states.json",
        }
        with patch.object(tools, "_run_module") as launch:
            for field in ("dry_run", "adapter", "semantic_map", "report"):
                invalid = (False, 1, "true") if field == "dry_run" else ("", "  ", 1)
                for value in (None, *invalid):
                    with self.subTest(field=field, value=value):
                        args = valid.copy()
                        if value is None:
                            del args[field]
                        else:
                            args[field] = value
                        for name in ("run_batch", "run_loop"):
                            result = self._call(name, dict(args, product_cwd="."))
                            self.assertTrue(result["isError"], name)
                            self.assertIn(field, result["content"][0]["text"], name)
            launch.assert_not_called()

    def test_external_dry_run_sampling_contract(self):
        fixtures = Path(__file__).resolve().parents[2] / "fixtures" / "pipeline_v2" / "external"
        semantic_map = yaml.safe_load((fixtures / "semantic-map.yaml").read_text(encoding="utf-8"))
        entry = semantic_map["entries"][0]
        entry["expected_terminal_state"]["observed_when"] = "turn-end-fold"
        for ready, observed_at, counts, reason in (
            (True, "turn-end-fold", (1, 0, 0), None),
            (False, "turn-end-fold", (0, 1, 0), None),
            (True, None, (0, 0, 1), "observed_when.undeclared"),
            (False, "live-projection", (0, 0, 1), "observed_when.mismatch"),
        ):
            with self.subTest(ready=ready, observed_at=observed_at), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp)
                mapping = base / "semantic-map.yaml"
                mapping.write_text(yaml.safe_dump(semantic_map), encoding="utf-8")
                state = {"observed_state": {"ready": ready}}
                if observed_at is not None:
                    state["observed_at"] = observed_at
                report = base / "states.json"
                report.write_text(json.dumps({"observed_states": {entry["id"]: state}}), encoding="utf-8")
                batch = self._call("run_batch", {
                    "executor": "external", "dry_run": True,
                    "adapter": str(fixtures / "adapter.external.json"),
                    "semantic_map": str(mapping), "report": str(report),
                    "ledger": str(base / "ledger.sqlite"),
                    "queue": str(base / "queue.jsonl"), "brief": str(base / "brief.md"),
                })
                self.assertFalse(batch["isError"], batch["content"][0]["text"])
                result = batch["structuredContent"]["result"]
                self.assertEqual(result["executed_count"], 1)
                self.assertEqual(
                    (result["pass_count"], result["reported_count"], result["inconclusive_count"]),
                    counts,
                )
                if reason:
                    self.assertIn("observation: " + reason, result["frustration_reasons"]["sample-external-contract"])
                else:
                    self.assertEqual(result["frustration_reasons"], {})

    def test_run_batch_mock_dry_run_then_query_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ledger = base / "ledger.sqlite"
            batch = self._call(
                "run_batch",
                {
                    "executor": "mock",
                    "dry_run": True,
                    "ledger": str(ledger),
                    "queue": str(base / "queue.jsonl"),
                    "brief": str(base / "brief.md"),
                    "batch_id": "unit-batch-001",
                },
            )
            self.assertFalse(batch["isError"], batch["content"][0]["text"])
            self.assertEqual(batch["structuredContent"]["returncode"], 0)
            self.assertTrue(ledger.is_file())

            query = self._call(
                "query_ledger",
                {"ledger": str(ledger), "op": "recent_batches", "limit": 5},
            )
            self.assertFalse(query["isError"], query["content"][0]["text"])
            batch_ids = [row["batch_id"] for row in query["structuredContent"]["result"]]
            self.assertIn("unit-batch-001", batch_ids)


class TransportTest(unittest.TestCase):
    def test_serve_reports_parse_error_and_continues(self):
        stdin = io.StringIO(
            "not-json\n"
            + json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"})
            + "\n"
        )
        stdout = io.StringIO()
        server.serve(stdin, stdout)
        responses = [json.loads(line) for line in stdout.getvalue().splitlines()]
        self.assertEqual(responses[0]["error"]["code"], server.PARSE_ERROR)
        self.assertEqual(responses[1]["result"], {})

    def test_call_tool_rejects_non_object_arguments(self):
        with self.assertRaises(tools.ToolError):
            tools.call_tool("preflight", ["not", "an", "object"])


if __name__ == "__main__":
    unittest.main()
