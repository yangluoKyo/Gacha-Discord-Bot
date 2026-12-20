"""TASK-0402. Query the production engine against a private collection."""

import json
import sqlite3
from contextlib import closing

from engine_case import EngineCase, request


def stamp(day):
    return f"2026-01-{day:02d}T12:00:00Z"


class InventoryTest(EngineCase):
    def setUp(self):
        super().setUp()
        del self.paths["MIGRATION_DIR"]
        self.conn = self.enterContext(closing(sqlite3.connect(self.db, isolation_level=None)))
        self.conn.executemany(
            "INSERT INTO users (user_id, created_at, updated_at) VALUES (?, ?, ?)",
            [(user, stamp(1), stamp(1)) for user in ("123", "0123")],
        )
        self.manifests = {}
        for series in ("live", "retired"):
            directory = self.data / "cards" / series
            directory.mkdir()
            self.manifests[series] = {"series": series, "cards": []}
        self.save_cards()

    def save_cards(self):
        for series, manifest in self.manifests.items():
            path = self.data / "cards" / series / "cards.json"
            path.write_text(json.dumps(manifest))

    def own(self, number, rarity, day, series="live", user="123"):
        card = {"id": str(number), "name": f"card{number}", "rarity": rarity,
                "image_path": f"{number}.png", "weight": 1}
        self.manifests[series]["cards"].append(card)
        self.conn.execute("INSERT INTO inventory VALUES (?, ?, ?)", (user, str(number), stamp(day)))

    def check_page(self, ids, total, **fields):
        payload = request("inventory", **fields)
        result = self.response(payload, "inventory")
        self.assertEqual(result["user_id"], payload["user_id"])
        for key in ("page", "page_size", "total_items", "total_pages"):
            self.assertIs(type(result[key]), int)
        size = fields.get("page_size", 10)
        self.assertEqual(result["page"], fields.get("page", 1) if total else 1)
        self.assertEqual(result["page_size"], size)
        self.assertEqual(result["total_items"], total)
        self.assertEqual(result["total_pages"], (total + size - 1) // size)
        self.assertIsInstance(result["cards"], list)
        self.assertEqual([c["id"] for c in result["cards"]], list(map(str, ids)))
        return result["cards"]

    def test_ac1_defaults_user_and_metadata(self):
        self.own(1, "N", 3)
        self.own(10, "UR", 2, "retired", user="0123")
        self.own(9, "R", 1, user="0123")
        self.manifests["retired"]["cards"][0]["display_name"] = "月"
        self.save_cards()
        cards = self.check_page([10, 9], 2, user_id="0123")
        self.assertEqual(cards, [
            {"id": "10", "name": "card10", "display_name": "月", "series": "retired",
             "rarity": "UR", "image_path": str(self.data / "cards/retired/10.png"),
             "first_obtained_at": stamp(2)},
            {"id": "9", "name": "card9", "series": "live", "rarity": "R",
             "image_path": str(self.data / "cards/live/9.png"), "first_obtained_at": stamp(1)},
        ])

    def test_ac1_validation_before_dependencies(self):
        for fields in ({"series": "Bad"}, {"page_size": 51}, {"order": "down"}, {"page": 0}):
            with self.subTest(fields=fields):
                self.response(request("inventory", **fields), "inventory", "INVALID_ARGUMENT",
                              paths={})

    def test_ac2_empty_results_do_not_write(self):
        self.own(1, "R", 1)
        self.save_cards()
        before = list(self.conn.iterdump())
        for fields in ({"user_id": "999"}, {"user_id": "0123"}, {"series": "unknown"},
                       {"rarity": "UR"}, {"series": "retired", "rarity": "R"}):
            with self.subTest(fields=fields):
                self.check_page([], 0, page=2**64 - 1, page_size=50, **fields)
        self.assertEqual(list(self.conn.iterdump()), before)

    def test_ac3_filter_before_paging(self):
        self.own(1, "N", 5)
        self.own(2, "SR", 4, "retired")
        self.own(3, "SR", 3)
        self.own(4, "SR", 2)
        self.own(5, "SR", 1)
        self.save_cards()
        self.check_page([1, 3, 4, 5], 4, series="live")
        self.check_page([2, 3, 4, 5], 4, rarity="sr")
        filters = dict(series="live", rarity="SR", page_size=2)
        self.check_page([3, 4], 3, **filters)
        self.check_page([5], 3, page=2, **filters)
        for page in (3, 2**64 - 1):
            self.response(request("inventory", page=page, **filters),
                          "inventory", "PAGE_OUT_OF_RANGE")

    def test_ac4_directions_and_numeric_ties(self):
        large = 2**64 + 1
        self.own(large, "R", 1)
        self.own(10, "SR", 2)
        self.own(9, "SR", 2)
        self.own(2, "UR", 3)
        self.save_cards()
        for sort, asc, desc in (
            ("obtained", [large, 9, 10, 2], [2, 9, 10, large]),
            ("rarity", [large, 9, 10, 2], [2, 9, 10, large]),
            ("id", [2, 9, 10, large], [large, 10, 9, 2]),
        ):
            with self.subTest(sort=sort):
                self.check_page(asc, 4, sort=sort, order="asc")
                self.check_page(desc, 4, sort=sort, order="desc")

    def test_ac4_single_card_pages_and_fresh_query(self):
        numbers = range(1, 24)
        ranks = ("N", "R", "SR", "SSR", "UR")
        for n in numbers:
            self.own(n, ranks[n % 5], n)
        self.save_cards()
        for sort, order, expected in (
            ("obtained", "desc", reversed(numbers)),
            ("rarity", "desc", sorted(numbers, key=lambda n: -(n % 5))),
            ("id", "asc", numbers),
        ):
            for page, number in enumerate(expected, 1):
                with self.subTest(sort=sort, page=page):
                    self.check_page([number], 23, page=page, page_size=1, sort=sort, order=order)
        self.check_page([22], 23, page=2, page_size=1)
        self.own(24, "N", 24)
        self.save_cards()
        self.check_page([23], 24, page=2, page_size=1)

    def test_ac5_retired_removed_and_broken_pool_without_images(self):
        self.own(1, "UR", 1)
        self.own(2, "R", 2, "retired")
        self.save_cards()
        pool = self.data / "config/pool.json"
        for content in ('{"series":{"live":{"active":true},"retired":{"active":false}}}',
                        '{"series":{"live":{"active":true}}}', '{"series":{}}',
                        '{"series":{"missing":{"active":true}}}', "{"):
            with self.subTest(pool=content):
                pool.write_text(content)
                self.check_page([2, 1], 2)
        pool.unlink()
        settings = self.data / "config/settings.json"
        settings.write_text("{}")
        self.check_page([2], 1, series="retired")
        settings.unlink()
        self.check_page([2, 1], 2)

    def test_ac5_missing_reference_before_filter_and_page(self):
        self.own(1, "N", 2)
        self.own(2, "SR", 1, "retired")
        self.manifests["retired"]["cards"][0]["id"] = "3"
        self.save_cards()
        for fields in ({"series": "live"}, {"page_size": 1}, {"rarity": "UR", "page": 5}):
            self.response(request("inventory", **fields), "inventory", "CARD_NOT_FOUND")

    def test_ac5_invalid_unrelated_manifest(self):
        self.own(1, "N", 1)
        self.save_cards()
        (self.data / "cards/retired/cards.json").write_text("{")
        for user in ("123", "999"):
            self.response(request("inventory", user_id=user, series="live"),
                          "inventory", "CONFIG_ERROR")

    def test_ac6_database_errors(self):
        self.conn.execute("DROP TABLE inventory")
        self.response(request("inventory"), "inventory", "DB_ERROR")
        self.conn.execute("UPDATE schema_migrations SET version = version + 1")
        self.response(request("inventory"), "inventory", "SCHEMA_TOO_NEW")
