"""TASK-0310. Drive draw through stdin/stdout against a private migrated database."""

import json
import shutil
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from datetime import datetime, timedelta, timezone

from engine_case import BUILD, ENGINE, REPO, SUFFIX, EngineCase, request

CONTROLLED = BUILD / ("draw_test_engine" + SUFFIX)
BEFORE = "2026-08-15T08:59:59Z"
RESET = "2026-08-15T09:00:00Z"
MISS = ((10000, 200), (9800, 0), (1, 0))
HIT = ((10000, 199), (1, 0))
ALREADY = "ALREADY_DREW_TODAY"


class DrawIntegrationTest(EngineCase):
    def setUp(self):
        super().setUp()
        self.conn = self.enterContext(closing(sqlite3.connect(self.db, isolation_level=None)))
        self.settings = self.data / "config/settings.json"
        self.pool = self.data / "config/pool.json"
        self.pool.write_text('{"series":{"live":{"active":true}}}')
        self.live = self.data / "cards/live"
        self.manifest = self.live / "cards.json"

        # Generate the five default rarities in staging with an isolated registry.
        generator = self.root / "build_cards_json.py"
        shutil.copy(REPO / "tools/build_cards_json.py", generator)
        (self.root / "card_ranges.json").write_text(
            '{"live":{"start_id":1,"reserved_count":10}}'
        )
        staged = self.root / "staging/data/cards/live"
        staged.mkdir(parents=True)
        for rarity in ("N", "R", "SR", "SSR", "UR"):
            (staged / f"[{rarity}]{rarity.lower()}.png").write_bytes(b"image")
        subprocess.run([sys.executable, generator, staged], cwd=self.root,
                       check=True, timeout=15)
        shutil.copytree(staged, self.live)

    def snapshot(self):
        return [self.conn.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
                for table in ("users", "inventory", "draw_history")]

    def configure(self, **changes):
        settings = json.loads(self.settings.read_text())
        self.settings.write_text(json.dumps({**settings, **changes}))

    def set_clock(self, stamp):
        seconds = int(datetime.fromisoformat(stamp).timestamp())
        (self.root / "clock").write_text(str(seconds))

    def prepare(self, stamp, rolls):
        self.set_clock(stamp)
        (self.root / "rolls").write_text("".join(f"{n} {k}\n" for n, k in rolls))

    def draw(self, stamp, rolls=(), *, user="123", error=None):
        # An empty sequence fails on any RNG call, including an accidental re-roll.
        self.prepare(stamp, rolls)
        return self.response(request("draw", user_id=user), "draw", error,
                             executable=CONTROLLED)

    def test_ac1_reset_boundaries(self):
        for user, before, reset, tomorrow in (
            ("123", BEFORE, RESET, "2026-08-16T09:00:00Z"),
            ("456", "2026-08-15T22:59:59Z", "2026-08-15T23:00:00Z", "2026-08-16T23:00:00Z"),
        ):
            if user == "456":
                self.configure(daily_reset_utc_hour=23)
            for stamp, day, next_draw in (
                (before, "2026-08-14", reset), (reset, "2026-08-15", tomorrow)
            ):
                with self.subTest(stamp=stamp):
                    result = self.draw(stamp, MISS, user=user)
                    row = self.conn.execute(
                        "SELECT last_draw_day, updated_at, draw_day, drawn_at "
                        "FROM users JOIN draw_history USING (user_id) "
                        "WHERE user_id=? ORDER BY id DESC LIMIT 1", (user,)
                    ).fetchone()
                    self.assertEqual(row, (day, stamp, day, stamp))
                    saved = self.snapshot()
                    replay = self.draw(stamp, user=user, error=ALREADY)
                    self.assertEqual(replay["today_card"], result["card"])
                    self.assertEqual(replay["next_draw_at"], next_draw)
                    self.assertEqual(self.snapshot(), saved)

    def test_ac1_wait_for_write_lock_across_reset(self):
        self.draw(BEFORE, MISS)
        self.prepare(BEFORE, HIT)
        (self.root / "observe-lock").touch()
        with ThreadPoolExecutor(max_workers=1) as worker:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                pending = worker.submit(self.invoke, request("draw"), executable=CONTROLLED)
                deadline = time.monotonic() + 4
                while not (self.root / "waiting").exists():
                    self.assertFalse(pending.done(), "child exited before lock contention")
                    self.assertLess(time.monotonic(), deadline, "no SQLite lock contention")
                    time.sleep(0.005)
                self.set_clock(RESET)
            finally:
                self.conn.rollback()
            result = self.check_response(pending.result(), "draw", None)
        self.assertEqual(result["card"]["rarity"], "UR")
        users, inventory, history = self.snapshot()
        self.assertEqual(users, [("123", 2, 0, "2026-08-15", BEFORE, RESET)])
        self.assertEqual(inventory, [("123", "1", BEFORE), ("123", "5", RESET)])
        self.assertEqual([row[6:8] for row in history],
                         [("2026-08-14", BEFORE), ("2026-08-15", RESET)])

    def test_ac2_ac4_default_pity_and_duplicates(self):
        # Run all 99 days, including the last possible miss and the guaranteed UR.
        rates = [200] * 50 + list(range(400, 10001, 200))
        start = datetime.fromisoformat(RESET)
        for number, rate in enumerate(rates, 1):
            with self.subTest(number=number):
                stamp = (start + timedelta(days=number - 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
                hit = number == 99
                rolls = ((10000, 9999), (1, 0)) if hit else ((10000, rate), (9800, 0), (1, 0))
                result = self.draw(stamp, rolls)
                new = number in (1, 99)
                self.assertEqual(result["card"]["rarity"], "UR" if hit else "N")
                self.assertIs(result["draw"]["is_new"], new)
                self.assertEqual(result["stats"], dict(total_draws=number,
                                                       non_ur_streak=0 if hit else number))
                self.assertEqual(result["draw"]["ur_rate_bp"], rate)
                self.assertEqual(result["draw"]["next_ur_rate_bp"], 200 if hit else rates[number])
                for value in (result["draw"]["ur_rate_bp"], result["draw"]["next_ur_rate_bp"],
                              *result["stats"].values()):
                    self.assertIs(type(value), int)
                row = self.conn.execute(
                    "SELECT ur_rate_bp, typeof(ur_rate_bp), non_ur_streak_before, is_new "
                    "FROM draw_history WHERE drawn_at=?", (stamp,)
                ).fetchone()
                self.assertEqual(row, (rate, "integer", number - 1, int(new)))
        users, inventory, history = self.snapshot()
        self.assertEqual(users, [("123", 99, 0, stamp[:10], RESET, stamp)])
        self.assertEqual(inventory, [("123", "1", RESET), ("123", "5", stamp)])
        self.assertEqual(len(history), 99)

    def test_ac2_custom_cap_and_hit(self):
        self.configure(rarity_rates_bp=dict(N=3950, R=3600, SR=1800, SSR=400, UR=250),
                       ur_pity=dict(start_after_misses=1, increase_per_miss_bp=300,
                                    max_rate_bp=737))
        for day, rate, after in ((15, 250, 550), (16, 550, 737), (17, 737, 737)):
            result = self.draw(f"2026-08-{day}T09:00:00Z", ((10000, rate), (9750, 0), (1, 0)))
            self.assertEqual(result["draw"]["ur_rate_bp"], rate)
            self.assertEqual(result["draw"]["next_ur_rate_bp"], after)
        hit = self.draw("2026-08-18T09:00:00Z", ((10000, 736), (1, 0)))
        self.assertEqual(hit["draw"], dict(is_new=True, ur_rate_bp=737, next_ur_rate_bp=250))
        self.assertEqual(hit["stats"], dict(total_draws=4, non_ur_streak=0))
        self.assertEqual([row[8] for row in self.snapshot()[2]], [250, 550, 737, 737])

    def test_ac2_card_weight_intervals(self):
        manifest = json.loads(self.manifest.read_text())
        for name, weight in (("6", 1), ("7", 3)):
            (self.live / f"{name}.png").write_bytes(b"image")
            manifest["cards"].append(dict(id=name, name=name, rarity="N",
                                          image_path=f"{name}.png", weight=weight))
        self.manifest.write_text(json.dumps(manifest))
        for ticket, card_id in enumerate(("1", "6", "7", "7", "7")):
            result = self.draw(RESET, ((10000, 200), (9800, 3999), (5, ticket)),
                               user=str(100 + ticket))
            self.assertEqual(result["card"]["id"], card_id)
        manifest["cards"][-1]["weight"] = 10000
        self.manifest.write_text(json.dumps(manifest))
        result = self.draw(RESET, ((10000, 200), (9800, 3999), (10002, 10001)))
        self.assertEqual(result["card"]["id"], "7")

    def test_ac3_concurrent_production_processes(self):
        # Stay well clear of a real reset. Neither process can finish reading
        # stdin until both have started with the same request.
        now = datetime.now(timezone.utc)
        reset = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=12)
        self.configure(daily_reset_utc_hour=reset.hour)
        payload = json.dumps(request("draw")).encode()
        with ExitStack() as children:
            processes = [children.enter_context(subprocess.Popen(
                [ENGINE], cwd=self.root, env=self.paths, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )) for _ in range(2)]
            for process in processes:
                children.callback(process.kill)
            answers = []
            with ThreadPoolExecutor(max_workers=2) as workers:
                pending = [workers.submit(p.communicate, payload, timeout=15) for p in processes]
                for process, future in zip(processes, pending):
                    out, err = future.result()
                    answers.append(subprocess.CompletedProcess(
                        process.args, process.returncode, out, err
                    ))
        answers.sort(key=lambda p: json.loads(p.stdout)["ok"], reverse=True)
        success = self.check_response(answers[0], "draw", None)
        replay = self.check_response(answers[1], "draw", ALREADY)
        self.assertEqual(replay["today_card"], success["card"])
        self.assertEqual(replay["next_draw_at"],
                         (reset + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ"))
        users, inventory, history = self.snapshot()
        self.assertEqual(len(history), 1)
        stamp = history[0][7]
        streak = 0 if success["card"]["rarity"] == "UR" else 1
        self.assertEqual(success["stats"], dict(total_draws=1, non_ur_streak=streak))
        self.assertEqual(users, [("123", 1, streak, reset.date().isoformat(), stamp, stamp)])
        self.assertEqual(inventory, [("123", success["card"]["id"], stamp)])
        self.assertEqual(history[0][1:3], ("123", success["card"]["id"]))
        self.assertEqual(history[0][6:], (reset.date().isoformat(), stamp, 200, 0, 1))

    def test_ac3_ac5_lost_response_and_damaged_content(self):
        retired = self.data / "cards/retired"
        retired.mkdir()
        (retired / "cards.json").write_text(json.dumps({
            "series": "retired", "cards": [dict(id="8", name="old", rarity="N",
                                               weight=10000, image_path="missing.png")],
        }))
        healthy = '{"series":{"live":{"active":true},"retired":{"active":false}}}'
        self.pool.write_text(healthy)
        self.prepare(RESET, MISS)
        lost = self.invoke(request("draw"), executable=CONTROLLED, stdout=subprocess.DEVNULL)
        self.assertEqual(lost.returncode, 0, lost.stderr)
        saved = self.snapshot()
        self.assertEqual(saved[2][0][1:], ("123", "1", "n", "live", "N", "2026-08-15",
                                          RESET, 200, 0, 1))
        image = self.live / "[N]n.png"
        for pool, code in (
            (None, "POOL_INVALID"),
            ('{"series":{"unknown":{"active":true}}}', "POOL_INVALID"),
            ('{"series":{}}', "POOL_EMPTY"),
            (healthy, "CONFIG_ERROR"),
        ):
            with self.subTest(pool=pool):
                if pool is None:
                    self.pool.unlink()
                else:
                    self.pool.write_text(pool)
                if pool == healthy:
                    image.unlink()
                replay = self.draw(RESET, error=ALREADY)
                self.assertEqual(replay["today_card"], dict(id="1", name="n", series="live",
                                                            rarity="N", image_path=str(image)))
                self.assertEqual(replay["next_draw_at"], "2026-08-16T09:00:00Z")
                self.assertEqual(self.snapshot(), saved)
                self.draw(RESET, user="456", error=code)
                self.assertEqual(self.snapshot(), saved)

    def test_ac5_invalid_metadata_rolls_back(self):
        manifest = json.loads(self.manifest.read_text())
        first = manifest["cards"][0]
        saved = self.snapshot()
        # A readable target must not make a parent traversal acceptable.
        (self.live.parent / "n.png").write_bytes(b"image")
        for change in (dict(id="2"), dict(weight=0), dict(weight=10001),
                       dict(weight=1.5), dict(image_path="../n.png")):
            with self.subTest(change=change):
                manifest["cards"][0] = {**first, **change}
                self.manifest.write_text(json.dumps(manifest))
                self.draw(RESET, error="CONFIG_ERROR")
                self.assertEqual(self.snapshot(), saved)
