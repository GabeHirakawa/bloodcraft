"""Which processors a benchmark takes on somebody's machine."""

import unittest

from tests.bench.cores import choose, container_in

EIGHT_CORES = [(n, n + 8) for n in range(8)]


class CoresTests(unittest.TestCase):
    def test_server_and_bots_never_share_a_core(self) -> None:
        server, load = choose(EIGHT_CORES, {})
        self.assertEqual((server, load), ([0, 1, 2, 3], [4, 5]))

    def test_busy_cores_are_left_alone(self) -> None:
        # A game server on core 0, and one on the second thread of core 2.
        server, load = choose(EIGHT_CORES, {0: 0.9, 10: 0.5, 5: 0.01})
        self.assertEqual((server, load), ([1, 3, 4, 5], [6, 7]))

    def test_small_machines_get_one_core_for_the_bots(self) -> None:
        self.assertEqual(choose([(0,), (1,), (2,), (3,)], {}), ([0, 1, 2], [3]))
        with self.assertRaises(SystemExit):
            choose([(0, 1), (2, 3)], {})

    def test_containers_are_known_by_their_control_group(self) -> None:
        name = "ab" * 32
        self.assertEqual(container_in(f"0::/system.slice/docker-{name}.scope\n"), name)
        self.assertEqual(container_in(f"0::/docker/{name}\n"), name)
        self.assertIsNone(container_in("0::/user.slice/user-1000.slice/session-3.scope\n"))


if __name__ == "__main__":
    unittest.main()
