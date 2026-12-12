"""Run with python3 -m unittest discover -s tests. No Codex login or network."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "codex-bridge"
BRIDGE = runpy.run_path(str(SCRIPT))
FAST = ["--worker", "astra-6.3-fast"]
ASK = ["ask", "--prompt", "identify"]
WORK = ["work", "--prompt", "implement", *FAST, "--fallback-standard"]
RESUME = ["resume", "--thread-id", "thread", "--prompt", "next"]
REVIEW = ["review", "--fail-on-block", *FAST]
ENV = dict(CODEX_BRIDGE_WORKER="astra-6.3-fast", CODEX_BRIDGE_EFFORT="high")


class BridgeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        fake = self.home / "codex"
        shutil.copyfile(ROOT / "tests" / "fake_codex.py", fake)
        fake.chmod(0o755)
        self.log = self.home / "rpc"
        self.env = dict(PATH=str(self.home) + os.pathsep + os.environ["PATH"], HOME=str(self.home),
                        LOG=str(self.log), CODEX_HOME=str(self.home / "codex-home"))
        subprocess.run(["git", "init", "-q"], cwd=self.home, env=self.env, check=True)

    def invoke(self, *args, code=0, **variables):
        self.log.write_text("")
        proc = subprocess.run([str(SCRIPT), *args], env={**self.env, **variables}, cwd=self.home,
                              timeout=10, text=True, capture_output=True)
        self.assertEqual(proc.returncode, code, proc.stderr + proc.stdout)
        self.calls = [json.loads(line) for line in self.log.read_text().splitlines()]
        self.assertNotIn("PRIVATE", proc.stdout + proc.stderr)
        if "=== CODEX_BRIDGE_META ===" in proc.stdout:
            return json.loads(proc.stdout.split("=== CODEX_BRIDGE_META ===")[1].split("=== CODEX_BRIDGE_OUTPUT ===")[0])
        if proc.stdout:
            return json.loads(proc.stdout)

    def calls_to(self, method):
        return [params for name, params, _ in self.calls if name == method]

    def test_presets(self):
        for ver in ("6.2", "6.3"):
            for name, tier in (("fast", "fast"), ("standard", "default")):
                for key in (f"astra-{ver}-{name}", f"{ver} Astra {name}", f"GPT-{ver} Astra {name}"):
                    self.assertEqual(BRIDGE["resolve_worker"](key)[1:], (f"gpt-{ver}-astra", tier))
        for key, tier in (("astra", "fast"), ("astra-fast", "fast"), ("astra-standard", "default")):
            self.assertEqual(BRIDGE["resolve_worker"](key)[1:], ("gpt-6.3-astra", tier))
        for key, tier in (("sol", "default"), ("sol-standard", "default"), ("sol-fast", "fast"),
                          ("6.2 Sol UltraFast", "ultrafast")):
            self.assertEqual(BRIDGE["resolve_worker"](key)[1:], ("gpt-6.2-sol", tier))
        self.assertEqual(BRIDGE["resolve_worker"]("new-model:custom")[1:], ("new-model", "custom"))

    def test_defaults_and_precedence(self):
        meta = self.invoke(*ASK, "--strict-model")
        self.assertEqual(meta["requested"], dict(model="gpt-6.3-astra", service_tier="default", effort="xhigh"))
        self.assertEqual(meta["actual_model"], "unknown")
        self.assertFalse(meta["rerouted"])
        self.assertEqual(self.calls_to("turn/start")[0]["sandboxPolicy"]["type"], "readOnly")
        by_env = self.invoke(*ASK, **ENV)
        self.assertEqual((by_env["effective_service_tier"], by_env["effective_effort"]), ("priority", "high"))
        pinned = self.invoke(*ASK, "--worker", "6.2 Astra Fast", "--effort", "xhigh", **ENV)
        self.assertEqual(pinned["configured_model"], "gpt-6.2-astra")
        self.assertEqual(pinned["requested_effort"], "xhigh")

    def test_resume_ignores_defaults(self):
        meta = self.invoke(*RESUME, "--offline", "--sandbox", "read-only", "--approval-policy", "never",
                           **dict(ENV, CODEX_BRIDGE_EFFORT="xhigh"))
        self.assertEqual(meta["configured_model"], "gpt-6.2-astra")
        self.assertEqual(meta["effective_effort"], "high")
        self.assertEqual(meta["requested_model"], None)
        turn = self.calls_to("turn/start")[0]
        self.assertFalse({"model", "effort", "serviceTier"} & turn.keys())
        self.assertFalse(turn["sandboxPolicy"]["networkAccess"])
        self.assertEqual(self.calls[0][2], {})

    def test_explicit_resume_switch(self):
        meta = self.invoke(*RESUME, *FAST, "--strict-model")
        turn = self.calls_to("turn/start")[0]
        self.assertEqual((turn["model"], turn["effort"]), ("gpt-6.3-astra", "high"))
        self.assertEqual(meta["actual_model"], "unknown")
        self.assertEqual(meta["effective_service_tier"], "unknown")
        self.assertFalse(meta["model_mismatch"])

    def test_review_and_scope(self):
        sha = "12345678" * 5
        meta = self.invoke(*REVIEW, "--commit", sha)
        self.assertEqual(self.calls[0][2]["review_model"], "gpt-6.3-astra")
        start = self.calls_to("thread/start")[0]
        self.assertEqual((start["sandbox"], start["approvalPolicy"]), ("read-only", "never"))
        self.assertEqual(self.calls_to("review/start")[0]["target"], {"type": "commit", "sha": sha})
        self.assertEqual(meta["review_verdict"], "PASS")
        self.assertFalse(meta["rerouted"])

    def test_verdict(self):
        for answer, verdict in (
            ("[P2] defect. The patch is incorrect.", "BLOCK"), ("Looks good. I would not merge this patch.", "BLOCK"),
            ("Verdict: PASS\n[P1] crash", "BLOCK"), ("Verdict: PASS\n不建议合并", "BLOCK"),
            ("[P2] possible bug", "UNKNOWN"), ("[P3] nit\nVerdict: PASS", "PASS"),
            ("No issues found", "PASS"), ("LGTM\nUnable to review", "UNKNOWN"), ("", "ERROR"),
            ("The patch is correct.", "PASS"), ("No issues found, but I cannot check the diff.", "UNKNOWN"),
            ("Verdict: UNKNOWN\nNo issues found", "UNKNOWN"), ("Not LGTM", "UNKNOWN"),
            ("PASS\nI cannot recommend merging.", "BLOCK"),
        ):
            with self.subTest(answer=answer):
                self.assertEqual(BRIDGE["detect_review_verdict"](answer), verdict)
        self.assertEqual(BRIDGE["detect_review_verdict"]("No issues found", True), "UNKNOWN")

    def test_review_exit_codes(self):
        for answer, verdict, code in [("[P2] concern", "UNKNOWN", 2), ("Would not merge", "BLOCK", 2),
                                       ("Reviewer failed to output a response.", "ERROR", 1)]:
            self.assertEqual(self.invoke(*REVIEW, REVIEW=answer, code=code)["review_verdict"], verdict)

    def test_reroute_event_and_strict_mode(self):
        meta = self.invoke(*ASK, REDIRECT="other")
        self.assertEqual(meta["actual_model"], "other")
        self.assertTrue(meta["model_mismatch"])
        self.assertEqual(len(meta["reroutes"]), 1)
        dest = self.home / "result.txt"
        dest.write_text("previous")
        meta = self.invoke(*REVIEW, "--strict-model", "--out", str(dest), REDIRECT="other", code=1)
        self.assertEqual(meta["review_verdict"], "ERROR")
        self.assertEqual(dest.read_text(), "previous")
        self.assertEqual(len(self.calls_to("review/start")), 1)
        self.assertTrue(self.invoke(*RESUME, "--strict-model", REDIRECT="other", code=1)["model_mismatch"])

    def test_turn_evidence(self):
        meta = self.invoke(*RESUME, *FAST, "--strict-model", ACTUAL="gpt-6.3-astra")
        self.assertEqual(meta["actual_model"], "gpt-6.3-astra")
        self.assertEqual(meta["effective_service_tier"], "priority")
        self.invoke(*WORK, "--strict-model", ACTUAL="other", code=1)
        self.assertEqual(len(self.calls_to("turn/start")), 1)

    def test_strict_prevents_misconfigured_work(self):
        meta = self.invoke(*WORK, "--strict-model", CONFIG="other", code=1)
        self.assertTrue(meta["model_mismatch"])
        self.assertEqual(self.calls_to("turn/start"), [])

    def test_opt_in_fallback_before_turn_only(self):
        for args, method in [(WORK, "turn/start"), ([*REVIEW, "--fallback-standard"], "review/start")]:
            meta = self.invoke(*args, ERROR_AT="thread/start")
            self.assertEqual([p["serviceTier"] for p in self.calls_to("thread/start")], ["fast", "default"])
            self.assertEqual((meta["requested_service_tier"], meta["effective_service_tier"]), ("fast", "default"))
            self.assertEqual(meta["fallback_reason"], "fast_tier_rejected")
            self.assertEqual(self.calls[-1][2]["service_tier"], "default")
            self.assertEqual(len(self.calls_to(method)), 1)
            if method == "turn/start":
                turn = self.calls_to(method)[0]
                self.assertEqual(turn["serviceTier"], "default")
                self.assertEqual(turn["sandboxPolicy"]["type"], "workspaceWrite")
                self.assertEqual(turn["approvalsReviewer"], "auto_review")

    def test_never_retry_ambiguous_or_started_work(self):
        for args, method, reason in [
            ([*ASK, *FAST], "thread/start", "Fast tier is unavailable"),
            (WORK, "thread/start", "Fast tier is unavailable due to quota"),
            (WORK, "thread/start", "Model unavailable"), (WORK, "turn/start", "Fast tier is unavailable"),
            ([*REVIEW, "--fallback-standard"], "review/start", "Fast tier is unavailable"),
        ]:
            self.invoke(*args, code=1, ERROR_AT=method, MESSAGE=reason)
            self.assertEqual(len(self.calls_to("thread/start")), 1)
            self.assertEqual(len(self.calls_to(method)), 1)
        self.assertEqual(self.invoke(*WORK, FAILED="yes", code=1)["status"], "failed")
        self.assertEqual(len(self.calls_to("turn/start")), 1)

    def test_doctor_catalog_and_privacy(self):
        report = self.invoke("doctor", *FAST)
        self.assertEqual(report["plan"], "pro")
        self.assertTrue(report["service_tier_listed"])
        self.assertTrue(report["effort_listed"])
        self.assertEqual(self.calls_to("account/read"), [{"refreshToken": False}])
        self.assertEqual(len(self.calls_to("model/list")), 2)
        self.assertFalse(any(name.endswith("/start") for name, _, _ in self.calls))
        self.assertIsNone(self.invoke("doctor", *FAST, NO_TIERS="yes")["service_tier_listed"])
        self.assertFalse(self.invoke("doctor", VERSION="0.172.0-alpha.2", code=1)["ok"])
        self.assertFalse(self.invoke("doctor", VERSION="0.177.1-alpha.1", code=1)["ok"])
        self.assertFalse(self.invoke("doctor", "--effort", "ultra", code=1)["effort_listed"])
        self.assertFalse(self.invoke("doctor", "--worker", "sol", code=1)["model_listed"])

    def test_timeout_never_replays_work(self):
        self.invoke(*WORK, "--rpc-timeout", "1", code=1, TIMEOUT_AT="thread/start")
        self.assertEqual(len(self.calls_to("thread/start")), 1)
        self.assertFalse(self.calls_to("turn/start"))

    def test_rejection_requires_specific_tier_error(self):
        for message, expected in [
            ("unsupported service_tier: 'fast'", True), ("serviceTier 'priority' is not supported", True),
            ("Fast mode is temporarily unavailable", False), ("Unsupported speed: fastest", False),
            ("Fast tier unavailable due to usage limit", False), ("Account suspended", False),
        ]:
            error = BRIDGE["RpcError"]("thread/start", {"message": message})
            self.assertEqual(BRIDGE["fast_rejected"](error), expected, message)

    def test_catalog_pagination_and_errors(self):
        self.assertEqual(self.invoke("models")["models"][0]["service_tiers"], ["fast"])
        self.assertFalse(self.invoke("models", LOOP="yes", code=1)["ok"])
        self.assertFalse(self.invoke("models", ERROR_AT="model/list", MESSAGE="PRIVATE", code=1)["ok"])

    def test_usage(self):
        windows = self.invoke("usage")["windows"]
        self.assertEqual([w["remaining_percent"] for w in windows], [30, 100, 0])
        self.assertEqual(windows[0]["resets_at"], "1970-01-01T01:00:00+00:00")
        self.assertEqual(len(self.invoke("usage", LEGACY="yes")["windows"]), 2)
        self.assertFalse(self.invoke("usage", ERROR_AT="account/rateLimits/read", MESSAGE="PRIVATE", code=1)["ok"])

    def test_install_and_update(self):
        for name, flags in [("swarm-gpt-bridge", []), ("copy-test", ["--copy"]), ("link-test", [])]:
            dest = self.home / "skills" / name
            for _ in range(2):
                subprocess.run([str(ROOT / "install.sh"), "--target", str(dest.parent), "--name", name, *flags],
                               env=self.env, capture_output=True, check=True)
            self.assertIn("name: " + name, (dest / "SKILL.md").read_text())
            version = subprocess.check_output([str(dest / "scripts" / "codex-bridge"), "--version"], env=self.env)
            self.assertIn(b"0.5.0", version)
            self.assertEqual(dest.is_symlink(), name == "swarm-gpt-bridge")
            self.assertEqual((dest / "scripts").is_symlink(), name == "link-test")


if __name__ == "__main__":
    unittest.main()
