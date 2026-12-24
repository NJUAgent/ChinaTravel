import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import pandas as pd

from agent_env.tools import TOOL_SPECS
from chinatravel.environment.tools.accommodations.apis import Accommodations
from chinatravel.environment.tools.transportation.apis import (
    Transportation,
    build_graph,
    find_shortest_path,
    get_lines_and_stations,
)
from chinatravel.environment.world_env import WorldEnv


class HotelRetrievalTests(unittest.TestCase):
    def test_selection_preserves_matching_ids_and_room_options(self):
        hotels = Accommodations.__new__(Accommodations)
        listing = dict(name="A", lat=1, lon=2, price=200, numbed=1)
        rows = pd.DataFrame([
            dict(listing, id=8),
            dict(listing, id=2),
            dict(listing, id=3, numbed=2),
            dict(listing, id=4, price=300),
            dict(listing, id=5, lon=3),
            dict(listing, id=6, name="B"),
        ])
        hotels.data = {"city": rows.copy()}
        selected = hotels.select("city", "name", lambda name: name == "A")
        self.assertEqual(selected.id.tolist(), [8, 3, 4, 5])
        self.assertEqual(hotels.select("city", "id", lambda key: key == 2).id.tolist(), [2])
        self.assertTrue(hotels.select("city", "id", lambda key: key == 0).empty)
        with self.assertRaises(KeyError):
            hotels.select("city", "price", lambda price: int(price > 200))
        pd.testing.assert_frame_equal(hotels.data["city"], rows)
        hotels.data["ids"] = rows[["id"]]
        self.assertEqual(hotels.select("ids", "id", lambda key: True).id.tolist(), rows.id.tolist())
        hotels.data["empty"] = rows.iloc[:0]
        empty = hotels.select("empty", "name", lambda name: True)
        pd.testing.assert_frame_equal(empty, rows.iloc[:0])

    def test_bilingual_search_and_pagination(self):
        for lang, city in (("zh", "深圳"), ("en", "Shenzhen")):
            with self.subTest(lang=lang):
                env = WorldEnv(lang=lang)
                hotels = env.accommodations
                raw = hotels.data[city].copy()
                fields = raw.columns.drop("id")
                expected = raw.drop_duplicates(subset=fields)
                self.assertEqual((len(raw), len(expected)), (498, 402))
                query = f"accommodations_select('{city}', 'name', lambda x: True)"
                output = env(query)
                pd.testing.assert_frame_equal(output["whole_data"], expected)
                pages = []
                while not output["data"].empty:
                    pages.append(output["data"])
                    output = env("next_page()")
                self.assertEqual(len(pages), 41)
                self.assertEqual(len(pages[-1]), 2)
                pd.testing.assert_frame_equal(pd.concat(pages), expected)

                select = TOOL_SPECS["accommodations_select"].executor
                for key in raw.loc[raw.duplicated(subset=fields), "id"]:
                    result = select(env, dict(city=city, key="id", op="eq", value=key))
                    self.assertEqual(result.id.tolist(), [key])

                point = raw.iloc[0]["name"]
                nearby = TOOL_SPECS["accommodations_nearby"].executor
                results = nearby(env, dict(city=city, point=point, topk=5, dist=5))
                self.assertEqual(len(results), 5)
                self.assertTrue(results.name.is_unique)
                self.assertEqual(results.iloc[0]["id"], 0)
                self.assertTrue(results.distance.is_monotonic_increasing)
                full = hotels.nearby(city, point, dist=None)
                self.assertEqual(len(full), len(expected))
                pd.testing.assert_frame_equal(results, full.head(5))
                self.assertTrue(hotels.nearby(city, point, dist=0).empty)
                self.assertTrue(hotels.nearby(city, point, topk=0).empty)
                pd.testing.assert_frame_equal(hotels.data[city], raw)


class MetroRetrievalTests(unittest.TestCase):
    def test_branch_edges_and_station_coordinates(self):
        def line(name, stations):
            return {"name": name, "stations": [
                {"name": station, "position": position} for station, position in stations
            ]}

        a = ("A", "100,30")
        b = ("B", "101,30")
        c = ("C", "102,30")
        d = ("D", "103,30")
        lines = [
            line("Line", [a, b, c]),
            line("Line", [a, b, b, d]),
            line("Line [2]", [("D", "103,31")]),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "subways.json"
            path.write_text(json.dumps({"city": lines}), encoding="utf-8")
            stations, branches, labels = get_lines_and_stations("city", path)

        self.assertEqual(len(stations), 5)
        self.assertEqual(stations[0], {"name": "A", "position": (30, 100)})
        self.assertEqual([s["position"] for s in stations if s["name"] == "D"],
                         [(30, 103), (31, 103)])
        self.assertEqual(len(branches), 3)
        self.assertEqual(labels["C"], "Line")
        self.assertEqual(labels["D"], "Line [2]")
        graph = build_graph(branches)
        self.assertEqual(graph["B"], ["A", "C", "D"])
        self.assertEqual(find_shortest_path(graph, "C", "D"), ["C", "B", "D"])

    def test_missing_station(self):
        tool = Transportation.__new__(Transportation)
        tool.poi_search = Mock()
        tool.poi_search.search.return_value = (30, 100)
        tool.city_list_chinese = ["city"]
        tool.city_list = ["city"]
        tool.graphs = {"city": {}}
        tool._find_nearest_station = Mock(side_effect=[
            (None, float("inf")), ({"name": "B", "position": (30, 101)}, 0)
        ])
        self.assertEqual(tool.goto("city", "A", "B", "09:00", "metro"), "No solution")

    def test_all_sandbox_branches(self):
        root = Path(__file__).resolve().parents[1] / "chinatravel/environment"
        for folder in ("database", "database_en"):
            path = root / folder / "transportation/subways.json"
            for city, lines in json.loads(path.read_text(encoding="utf-8")).items():
                with self.subTest(folder=folder, city=city):
                    _, branches, station_to_line = get_lines_and_stations(city, path)
                    for station, branch in station_to_line.items():
                        self.assertIn(station, branches[branch])
                    graph = build_graph(branches)
                    expected = set()
                    for line in lines:
                        stops = [s["name"] for s in line["stations"]]
                        expected.update(stops)
                        for start, end in zip(stops, stops[1:]):
                            if start != end:
                                self.assertIn(end, graph[start])
                                self.assertIn(start, graph[end])
                    self.assertEqual(set(graph), expected)
                    for station, neighbors in graph.items():
                        self.assertNotIn(station, neighbors)
                        self.assertEqual(len(neighbors), len(set(neighbors)))
