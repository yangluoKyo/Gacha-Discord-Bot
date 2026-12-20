"""TASK-0302 AC1–AC2. Exercise the formal binary, including failed I/O."""

import json
import os
import subprocess
import unittest
from pathlib import Path

from engine_case import BUILD, ENGINE, PLAYERS, SUFFIX, EngineCase, request


class ProtocolTest(EngineCase):
    def test_complete_input(self):
        for raw in (b"", b" ", b"[{}]", b"null", b"{", b"{}\n{}", b"{}\0{}",
                    b'{"action":"\xff"}', b"{}" + b" " * 9000 + b"{}"):
            with self.subTest(raw=raw[:16]):
                self.response(raw, None, "INVALID_JSON", paths={})
        multiline = b" " * 9000 + b'{\n"protocol_version": 1,\n"action":"draw"\n}\n'
        self.response(multiline, "draw", "INVALID_USER_ID", paths={})

    def test_first_error_before_paths(self):
        for payload, action, code in (
            ({"action": "bogus"}, None, "INVALID_ARGUMENT"),
            (request(None, protocol_version=2, user_id=False), None, "UNSUPPORTED_PROTOCOL_VERSION"),
            ({"protocol_version": 1}, None, "INVALID_ACTION"),
            (request(5), None, "INVALID_ACTION"),
            (request("bogus", user_id=False), None, "INVALID_ACTION"),
            (request("draw", user_id=123, extra=True), "draw", "INVALID_USER_ID"),
            (request("inventory", user_id="", page=0), "inventory", "INVALID_USER_ID"),
            (request("inventory", page_size=100), "inventory", "INVALID_ARGUMENT"),
            (request("profile", seed=1), "profile", "INVALID_ARGUMENT"),
            (request("draw", now="yesterday"), "draw", "INVALID_ARGUMENT"),
            (request("migrate", user_id="1"), "migrate", "INVALID_ARGUMENT"),
            (request("migrate", schema_version=3), "migrate", "INVALID_ARGUMENT"),
            (request("health", user_id=None), "health", "INVALID_ARGUMENT"),
        ):
            with self.subTest(payload=payload):
                result = self.response(payload, action, code, paths={})
                self.assertNotIn("checks", result)
                self.response(dict(reversed(payload.items())), action, code, paths={})

    def test_version_echo(self):
        for action in (*PLAYERS, "health", "migrate"):
            with self.subTest(action=action):
                self.response({"action": action}, action, "INVALID_ARGUMENT")
                self.response(request(action, protocol_version=True), action, "INVALID_ARGUMENT")
                self.response(request(action, protocol_version=2, user_id=False),
                              action, "UNSUPPORTED_PROTOCOL_VERSION")

    def test_ac2_error_priority_across_actions(self):
        for action in (*PLAYERS, "health", "migrate"):
            # Remove one failure at a time. No valid runtime paths are available.
            invalid = request(action, user_id=False, extra=True)
            if action == "inventory":
                invalid["page"] = 0
            cases = [
                ({**invalid, "protocol_version": 2}, action, "UNSUPPORTED_PROTOCOL_VERSION"),
                (invalid, action, "INVALID_USER_ID" if action in PLAYERS else "INVALID_ARGUMENT"),
                (request(action, extra=True), action, "INVALID_ARGUMENT"),
            ]
            if action == "inventory":
                cases.append((request(action, page=0, extra=True), action, "INVALID_ARGUMENT"))
            for payload, echo, code in cases:
                with self.subTest(payload=payload):
                    for body in (payload, dict(reversed(payload.items()))):
                        result = self.response(body, echo, code, paths={})
                        self.assertNotIn("checks", result)
                        self.assertNotIn("schema_version", result)

    def test_diagnostics_do_not_echo_untrusted_fields(self):
        process = self.invoke(request("untrusted-marker"))
        self.assertEqual(process.returncode, 0)
        self.assertNotIn(b"untrusted-marker", process.stdout + process.stderr)
        self.assertIsNone(json.loads(process.stdout)["action"])

    def test_recoverable_exception(self):
        # An absent test clock makes the injected draw clock throw inside dispatch.
        process = self.invoke(request("draw"), executable=BUILD / ("draw_test_engine" + SUFFIX))
        result = self.check_response(process, "draw", "INTERNAL_ERROR")
        self.assertTrue(process.stderr)
        self.assertNotIn(process.stderr.strip(), process.stdout)
        self.assertNotIn(str(self.root), result["message"])

    @unittest.skipUnless(os.name == "posix", "requires a write-only stdin descriptor")
    def test_input_failure(self):
        with (self.root / "write-only").open("wb") as stream:
            process = subprocess.run(
                [ENGINE], cwd=self.root, env=self.paths, stdin=stream,
                capture_output=True, timeout=15, check=False,
            )
        self.assertNotEqual(process.returncode, 0)
        self.assertFalse(process.stdout)
        self.assertTrue(process.stderr)

    @unittest.skipUnless(Path("/dev/full").exists(), "requires /dev/full")
    def test_output_failure(self):
        with open("/dev/full", "wb") as full:
            process = self.invoke(b"{}", stdout=full)
        self.assertNotEqual(process.returncode, 0)
        self.assertTrue(process.stderr)
