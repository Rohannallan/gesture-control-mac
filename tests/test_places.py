"""Closest hospitals and pharmacies are ranked from a known position."""

import unittest

from gesture_control.places import (
    format_places, haversine_m, location_pin, map_links, nearest_hospital, rank_places,
)


class Ranking(unittest.TestCase):
    def test_closer_place_is_listed_first_with_directions_from_that_position(self):
        origin = (28.60, 77.20)
        elements = [
            {"lat": 28.70, "lon": 77.20, "tags": {"amenity": "hospital", "name": "Far Hospital"}},
            {"lat": 28.61, "lon": 77.20, "tags": {"amenity": "hospital", "name": "Near Hospital",
                                                  "phone": "+91 11 0000 0000"}},
            {"center": {"lat": 28.605, "lon": 77.20}, "tags": {"shop": "chemist", "name": "Corner Chemist"}},
            {"lat": 28.60, "lon": 77.21, "tags": {"amenity": "clinic", "name": "Not a hospital"}},
        ]
        ranked = rank_places(*origin, elements)
        hospitals = [place["name"] for place in ranked if place["kind"] == "hospital"]
        self.assertEqual(hospitals, ["Near Hospital"])
        self.assertNotIn("Far Hospital", [place["name"] for place in ranked])
        self.assertEqual([place["name"] for place in ranked if place["kind"] == "pharmacy"], ["Corner Chemist"])
        self.assertLess(haversine_m(*origin, 28.61, 77.20), haversine_m(*origin, 28.70, 77.20))
        text = format_places(*origin, ranked)
        self.assertIn("Near Hospital", text)
        self.assertNotIn("Far Hospital", text)
        self.assertIn("origin=28.60000,77.20000", text)
        self.assertNotIn("near+me", text)
        self.assertNotIn("Not a hospital", text)
        hospital = nearest_hospital(ranked)
        self.assertEqual(hospital["name"], "Near Hospital")
        self.assertEqual(hospital["phone"], "+91 11 0000 0000")
        unnamed_first = [
            {"kind": "hospital", "name": "Hospital", "phone": "", "meters": 100},
            {"kind": "hospital", "name": "Surekha Hospital", "phone": "040 1;040 2", "meters": 200},
        ]
        chosen = nearest_hospital(unnamed_first)
        self.assertEqual(chosen["name"], "Surekha Hospital")
        self.assertEqual(chosen["phone"], "040 1")
        self.assertIn("q=28.60000,77.20000", location_pin(*origin))

    def test_a_failed_name_list_still_has_maps_centered_on_his_position(self):
        text = map_links(17.55687, 78.46651)
        self.assertIn("hospital/@17.55687,78.46651,15z", text)
        self.assertIn("pharmacy/@17.55687,78.46651,15z", text)
        self.assertNotIn("near+me", text)


if __name__ == "__main__":
    unittest.main()
