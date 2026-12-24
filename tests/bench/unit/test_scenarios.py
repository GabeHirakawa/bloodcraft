"""The scenarios stay inside the land that is saved for them."""

import unittest

from tests.bench.lands import EDGE, TILE
from tests.bench.scenarios import SCENARIOS, VIEW
from tests.bench.servers import SERVERS


class ScenarioTests(unittest.TestCase):
    def test_players_never_see_the_edge_of_saved_land(self) -> None:
        for name, scenario in SCENARIOS.items():
            if scenario.land:
                with self.subTest(name):
                    # Players start up to ten blocks from the spawn point.
                    self.assertLess(scenario.roam + 10 + 16 * (VIEW + 2), EDGE)

    def test_vanilla_accepts_the_parts_that_land_is_made_in(self) -> None:
        self.assertLessEqual((TILE // 16 + 1) ** 2, 256)
        self.assertLessEqual(TILE * TILE, 32768)

    def test_steps_only_add_players_and_every_server_exists(self) -> None:
        for scenario in SCENARIOS.values():
            self.assertEqual(sorted(set(scenario.players)), list(scenario.players))
            self.assertLessEqual(set(scenario.servers), set(SERVERS))


if __name__ == "__main__":
    unittest.main()
