import json
import unittest
from pathlib import Path

from jsonschema import Draft7Validator


class ClockSchemaTests(unittest.TestCase):
    def test_activity_and_transport_clocks(self):
        root = Path(__file__).resolve().parents[1] / "chinatravel"
        for path in (
            root / "evaluation/output_schema.json",
            root / "agent/pure_neuro_agent/prompts/output_schema.json",
        ):
            schema = json.loads(path.read_text(encoding="utf-8"))
            Draft7Validator.check_schema(schema)
            day = schema["properties"]["itinerary"]["items"]
            activity = day["properties"]["activities"]["items"]
            transport = activity["properties"]["transports"]["items"]
            for item in (activity, transport):
                for field in ("start_time", "end_time"):
                    validator = Draft7Validator(item["properties"][field])
                    for clock in ("00:00", "08:59", "23:59", "24:00"):
                        self.assertTrue(validator.is_valid(clock), (path, field, clock))
                    for clock in ("08:60", "08:75", "24:01", "25:00", "9:30"):
                        self.assertFalse(validator.is_valid(clock), (path, field, clock))
