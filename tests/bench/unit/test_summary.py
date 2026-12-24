"""The table that people read while a benchmark runs."""

import unittest

from tests.bench.summary import table


def run(cores: float, **more: object) -> dict[str, object]:
    step = {"players": 10, "cores": cores, "tick_rate": 20.0, "loaded_s": {"p50": 1.5, "max": 2.0}, "other_cores": 0.25}
    return {"scenario": "crowd", "server": "Paper", "steps": [step], **more}


class SummaryTests(unittest.TestCase):
    def test_rounds_become_their_median(self) -> None:
        text = table({"runs": [run(0.5), run(9.0), run(0.75)]})
        self.assertIn("Paper               10    0.75       20.0", text)
        self.assertNotIn("9.00", text)
        self.assertIn("up to 0.2 cores", text)

    def test_failures_show(self) -> None:
        text = table({"runs": [run(0.5), {"scenario": "herd", "server": "vanilla", "failed": "TimeoutError", "steps": []}]})
        self.assertIn("Failed: herd, vanilla", text)


if __name__ == "__main__":
    unittest.main()
