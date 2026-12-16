"""Offline protocol and runner checks. No API access or physical runs."""
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import sessions as s
from session_benches import HemTransfer, Oscillation, Waist

SECRET = "offline-only-test-token"


class Fixture:
    name = "fixture"
    description = "synthetic"
    axes = {"index": (1, 2)}
    bytes_per_run = 100
    inputs = staticmethod(lambda: {})

    @staticmethod
    def launch(directory, params, env, log):
        code = "import os;print(os.getenv('OPENROUTER_API_KEY', 'absent'));"
        return subprocess.Popen([sys.executable, "-c", code], stdout=log, env=env, start_new_session=True)

    @staticmethod
    def collect(directory, params):
        if params["index"] == 2:
            raise ValueError("bad measurement")
        return {"value": 0.125}


def reply(ids, cost=0.01):
    return {"model": "offline", "usage": {"cost": cost, "total_tokens": 100},
            "choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"ids": ids, "note": "test"})}}]}


class Checks(unittest.TestCase):
    def test_controlled_pull(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            params = dict(shirt="teagan32", k=100, mu100=5, support=2)
            (folder/"run.log").write_text("TRP_HEM_COMPLETE teagan32 100 5 2\nLogExit: Exiting.")
            csv = folder/"hem.csv"
            with csv.open("w") as f:
                print("pull,frame,input_mm,rear_mm,mid_mm,front_mm,p95_pct,max_pct,depth_mm", file=f)
                for arm in (0, 1):
                    for t in range(420):
                        x = arm * [0, 50, 100, 200, 300][(t+30)//90]
                        print(arm, t, x, x-10, x, 0, 6, 23, 4, sep=",", file=f)
            result = HemTransfer.collect(folder, params)
            self.assertEqual((result["drift"], result["r300"], result["p50"]), (-10, 300, 6))
            csv.write_text(csv.read_text().replace("1,419,300", "1,419,200"))
            with self.assertRaisesRegex(ValueError, "wrong_lift"):
                HemTransfer.collect(folder, params)

    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        stack.enter_context(patch.object(s, "BASE", tmp))
        stack.enter_context(patch.dict(s.BENCHES, fixture=Fixture))
        stack.enter_context(patch.dict(os.environ, OPENROUTER_API_KEY=SECRET))
        self.client = s.ask
        self.ask = stack.enter_context(patch.object(s, "ask", side_effect=AssertionError("unexpected API call")))
        stack.enter_context(patch.object(s.signal, "signal"))
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.spec = dict(label="Offline", bench="fixture", grid={"index": [1, 2]}, prompt="Offline",
                         max_calls=2, max_runs=2, batch=1, repeats=1, max_tokens=500, wall_seconds=30,
                         run_seconds=5, stop_after_usd=0.1)
        self.folder, self.plan = s.prepare(self.spec)
        self.id = s.fingerprint(self.plan)

    def start(self, *responses):
        self.ask.side_effect = responses
        s.start(self.folder, self.plan, self.id, False)
        return json.loads((self.folder / "results.json").read_text())

    def test_budget_and_observations(self):
        results = self.start(reply([1]), reply([2]))
        self.assertEqual([r["status"] for r in results["runs"]], ["measured", "error"])
        self.assertEqual(results["status"]["cost_usd"], 0.02)
        self.assertEqual(results["status"]["tokens"], 200)
        request = self.ask.call_args.args[0]
        self.assertEqual(request["model"], "@preset/deepseek")
        context = json.loads(request["messages"][1]["content"])
        self.assertEqual(context["observations"][0]["metrics"]["value"], 0.125)
        self.assertEqual([c["id"] for c in context["available"]], [2])
        self.assertNotIn(str(s.ROOT), s.encode(request))
        self.assertEqual((self.folder / "case_0001/run.log").read_text().strip(), "absent")
        for p in self.folder.rglob("*"):
            if p.is_file():
                self.assertNotIn(SECRET.encode(), p.read_bytes())
        with self.assertRaises(ValueError):
            s.start(self.folder, self.plan, self.id, False)
        subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=self.folder, check=True)
        (self.folder / "results.csv").write_text("tampered")
        changed = subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=self.folder, capture_output=True)
        self.assertNotEqual(changed.returncode, 0)

    def test_approval_and_stop(self):
        with self.assertRaises(ValueError):
            s.start(self.folder, self.plan, "wrong", False)
        changed = json.loads(s.encode(self.plan))
        changed["spec"]["prompt"] = "new"
        with self.assertRaises(ValueError):
            s.start(self.folder, changed, self.id, False)
        with patch.object(Fixture, "inputs", return_value={"new": Path(__file__)}):
            with self.assertRaises(ValueError):
                s.start(self.folder, self.plan, self.id, False)
        (self.folder / "STOP").touch()
        with self.assertRaises(ValueError):
            s.start(self.folder, self.plan, self.id, False)
        self.ask.assert_not_called()

    def test_reject_grid(self):
        for grid in ({"index": [True]}, {"index": ["1"]}, {"command": ["exit"]}, {"index": [1, 1]}):
            with self.assertRaises(ValueError):
                s.build_plan(dict(self.spec, grid=grid))

    def test_invalid_ids_and_injection(self):
        for ids in ([0], [True], [1, 1], ["1"], [1, 2], [";touch bad"]):
            with self.assertRaises(ValueError):
                s.selection(json.dumps({"ids": ids, "note": ""}), {1, 2}, 1)
        results = self.start(reply([1]), reply([1]))
        self.assertEqual(results["status"]["state"], "error")
        self.assertEqual(len(results["runs"]), 1)

    def test_call_stop(self):
        results = self.start(reply([1], 0.1))
        self.assertEqual(results["status"]["reason"], "stop_after_usd")
        self.assertEqual(results["untried"], [2])
        self.assertEqual(self.ask.call_count, 1)

    def test_network_failure(self):
        results = self.start(TimeoutError())
        self.assertTrue(results["status"]["unpriced"])
        self.assertEqual(self.ask.call_count, 1)
        self.assertEqual(results["runs"], [])

    def test_missing_cost(self):
        results = self.start(reply([1], None))
        self.assertTrue(results["status"]["unpriced"])
        self.assertEqual(results["runs"], [])

    def test_agent_stop(self):
        results = self.start(reply([]))
        self.assertEqual(results["status"]["reason"], "agent_done")
        self.assertEqual(results["runs"], [])

    def test_timeout(self):
        def slow(directory, params, env, log):
            return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(15)"], start_new_session=True)
        with patch.object(Fixture, "launch", slow):
            with self.assertRaises(TimeoutError):
                s.trial(Fixture, self.plan["cases"][0], self.folder, s.time.monotonic() + 5, 0.1)

    def test_independent_sessions_and_integrity(self):
        first = self.folder
        self.start(reply([1]), reply([]))
        self.folder, self.plan = s.prepare(self.spec)
        self.id = s.fingerprint(self.plan)
        self.start(reply([2]), reply([]))
        self.assertEqual(json.loads(self.ask.call_args_list[2].args[0]["messages"][1]["content"])["observations"], [])
        groups = s.collect([first, self.folder])
        self.assertEqual([g["status"]["measured"] for g in groups], [1, 0])
        with self.assertRaises(ValueError):
            s.collect([first, first])
        (first / "results.json").write_text("{}")
        with self.assertRaises(subprocess.CalledProcessError):
            s.collect([first, self.folder])

    def analysis_plan(self):
        self.spec = dict(mode="analysis", label="Offline_analysis", prompt="Проверь гипотезу",
                         max_tokens=512, wall_seconds=20)
        self.folder, self.plan = s.prepare(self.spec)
        self.id = s.fingerprint(self.plan)

    def test_analysis(self):
        self.analysis_plan()
        with self.assertRaises(ValueError):
            s.build_plan(dict(self.spec, bench="fixture"))
        response = reply([])
        response["choices"][0]["message"]["content"] = "Вывод по измерениям"
        results = self.start(response)
        self.assertEqual(results["status"]["reason"], "analysis_received")
        self.assertEqual(results["runs"], [])
        self.assertEqual(self.ask.call_count, 1)
        self.assertEqual(self.ask.call_args.args[0]["messages"][1]["content"], self.spec["prompt"])
        self.assertEqual(s.collect([self.folder])[0]["analysis"], "Вывод по измерениям")
        self.assertIn(results["analysis"], (self.folder / "HANDOFF.md").read_text())
        (self.folder / "answer.txt").write_text("edited")
        with self.assertRaises(subprocess.CalledProcessError):
            s.verify(self.folder)

    def test_partial_analysis(self):
        for finish, cost, text in [("length", 0.01, "Начало"), ("stop", None, "Ответ"), ("stop", 0.01, "")]:
            self.analysis_plan()
            response = reply([], cost)
            response["choices"][0] = {"finish_reason": finish, "message": {"content": text}}
            results = self.start(response)
            self.assertEqual(results["status"]["state"], "error")
            self.assertEqual(s.collect([self.folder])[0]["analysis"], text or None)
            self.assertEqual(results["status"]["calls"], 1)

    def test_detached_analysis(self):
        self.analysis_plan()
        code = """
import json, sys, time
from pathlib import Path
from test_sessions import reply
import sessions as s
directory = Path(sys.argv[1])
s.BASE = directory.parent
def delayed(*args):
    for _ in range(100):
        if (directory / 'parent_exited').exists():
            response = reply([])
            response['choices'][0]['message']['content'] = 'Получено после выхода'
            return response
        time.sleep(0.05)
    raise TimeoutError()
s.ask = delayed
plan = json.loads((directory / 'plan.json').read_text())
sys.exit(s.start(directory, plan, s.fingerprint(plan), True))
"""
        subprocess.run([sys.executable, "-c", code, str(self.folder)], check=True,
                       cwd=Path(__file__).parent, capture_output=True, timeout=10)
        (self.folder / "parent_exited").touch()
        for _ in range(100):
            if not s.progress(self.folder).get("worker_active"):
                break
            time.sleep(0.05)
        self.assertEqual(s.collect([self.folder])[0]["analysis"], "Получено после выхода")

    def test_background_stop(self):
        # Separate interpreter to exercise the Linux CLI worker and its file lock.
        code = """
import json, sys, time
from pathlib import Path
from test_sessions import Fixture, reply
import sessions as s
directory = Path(sys.argv[1])
s.BASE = directory.parent
s.BENCHES[Fixture.name] = Fixture
s.ask = lambda *args: reply([1])
plan = json.loads((directory / 'plan.json').read_text())
sys.exit(s.start(directory, plan, s.fingerprint(plan), True))
"""
        with s.slot(self.folder, time.monotonic() + 5):
            subprocess.run([sys.executable, "-c", code, str(self.folder)], check=True,
                           cwd=Path(__file__).parent, capture_output=True, timeout=10)
            for _ in range(100):
                if s.progress(self.folder).get("calls") == 1:
                    break
                time.sleep(0.05)
            self.assertTrue(s.progress(self.folder)["worker_active"])
            (self.folder / "STOP").touch()
        for _ in range(100):
            if not s.progress(self.folder).get("worker_active"):
                break
            time.sleep(0.05)
        self.assertEqual(s.progress(self.folder)["state"], "stopped")
        self.assertEqual(s.collect([self.folder])[0]["runs"], [])

    def test_http_contract(self):
        with patch("sessions.http.client.HTTPSConnection") as conn:
            result = conn.return_value.getresponse.return_value
            result.status = 200
            result.read.return_value = b'{"choices":[]}'
            request = {"model": s.PRESET, "messages": []}
            self.assertEqual(self.client(request, SECRET, 1), {"choices": []})
            args = conn.return_value.request.call_args
            self.assertEqual(args.args, ("POST", "/api/v1/chat/completions"))
            self.assertEqual(json.loads(args.kwargs["body"]), request)
            self.assertEqual(args.kwargs["headers"]["Authorization"], "Bearer " + SECRET)
            result.status = 302
            with self.assertRaises(ValueError):
                self.client(request, SECRET, 1)
            self.assertEqual(conn.return_value.request.call_count, 2)

    def test_private_key_file(self):
        home = self.folder
        path = home / "Documents/openrouterapikey"
        path.parent.mkdir()
        path.write_text(SECRET + "\n")
        with patch.object(Path, "home", return_value=home), patch.dict(os.environ, OPENROUTER_API_KEY=""):
            path.chmod(0o664)
            with self.assertRaises(ValueError):
                s.key()
            path.chmod(0o600)
            self.assertEqual(s.key(), SECRET)
            path.write_text(SECRET + "\nsecond line")
            with self.assertRaises(ValueError):
                s.key()

    def review_plan(self, calls=3, batch=1):
        self.spec.update(review="Сравни результаты", max_calls=calls, batch=batch)
        self.folder, self.plan = s.prepare(self.spec)
        self.id = s.fingerprint(self.plan)

    def test_final_review(self):
        self.review_plan()
        answer = reply([])
        answer["choices"][0]["message"]["content"] = "Один расчёт и одна ошибка"
        self.start(reply([1]), reply([2]), answer)
        results = s.collect([self.folder])[0]
        self.assertEqual(results["analysis"], "Один расчёт и одна ошибка")
        self.assertEqual(results["status"]["calls"], 3)
        self.assertIn(results["analysis"], (self.folder / "HANDOFF.md").read_text())
        prompt = self.ask.call_args.args[0]["messages"]
        self.assertEqual(prompt[0]["content"], s.ANALYST)
        data = json.loads(prompt[1]["content"])
        self.assertEqual(data["untried"], [])
        self.assertEqual([r["status"] for r in data["observations"]], ["measured", "error"])
        self.assertNotIn(str(self.folder), str(data))

    def test_review_limits(self):
        with self.assertRaises(ValueError):
            s.build_plan(dict(self.spec, review="review"))
        self.review_plan(2, 2)
        results = self.start(reply([1], 0.1))
        self.assertEqual(results["status"]["reason"], "stop_after_usd")
        self.assertIsNone(results["analysis"])
        self.assertEqual(self.ask.call_count, 1)

    def test_review_reservation(self):
        self.review_plan(2, 2)
        results = self.start(reply([1]), TimeoutError())
        self.assertEqual(results["status"]["state"], "error")
        self.assertEqual(results["untried"], [2])
        self.assertEqual(s.collect([self.folder])[0]["runs"][0]["metrics"], {"value": 0.125})
        self.assertEqual(self.ask.call_args.args[0]["messages"][0]["content"], s.ANALYST)

    def test_oscillation_reader(self):
        (self.folder / "run.log").write_text(
            "TRP_OSCILLATION_TRIAL figure=A profile=base\nTRP_OSCILLATION_COMPLETE\nLogExit: Exiting.")
        path = self.folder / "motion.csv"
        params = dict(figure="A", profile="base")
        rows = ["figure,garment,case,level,frame,chest_z_mm,min_area,min_contact_area,depth_mm"]
        for item in ("bare", "teagan32", "teagan34"):
            for name, count in (("up", 120), ("walk", 240)):
                rows.extend(f"A,{item},{name},2,{i},{(-1)**i},0.5,0.1,2" for i in range(1, count+1))
        path.write_text("\n".join(rows))
        metrics = Oscillation.collect(self.folder, params)
        self.assertEqual(len(metrics), 27)
        self.assertEqual(metrics["bare_span"], 2)
        self.assertEqual(metrics["t34_tail"], 1)
        for bad in (rows[:-1], [*rows[:-1], rows[-2]], [*rows[:-1], rows[-1].replace("0.5", "nan")]):
            path.write_text("\n".join(bad))
            with self.assertRaises(ValueError):
                Oscillation.collect(self.folder, params)

    def test_waist_reader(self):
        path = self.folder / "waist_645_0_1_1"
        with path.with_suffix(".raw").open("wb") as f:
            f.truncate(30412800)
        (self.folder / "run.log").write_text("TRP_WHOLE_COMPLETE\nLogExit: Exiting.")
        params = dict(size_mm=645, mode=0, gravity=True)
        output = path.with_suffix(".csv")
        rows = ["step,rest_mm,active,mean_strain"] + [f"{i},645,2,0.1" for i in range(1, 1201)]
        output.write_text("\n".join(rows))
        self.assertEqual(Waist.collect(self.folder, params)["active_mean"], 2)
        rows[5] = "5,645,2,nan"
        output.write_text("\n".join(rows))
        with self.assertRaises(ValueError):
            Waist.collect(self.folder, params)


if __name__ == "__main__":
    unittest.main()
