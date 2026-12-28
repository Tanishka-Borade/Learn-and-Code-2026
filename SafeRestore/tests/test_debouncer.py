import unittest

from saferestore.debouncer import Debouncer

QUIET_PERIOD_SECONDS = 2.0


class FakeClock:
    def __init__(self) -> None:
        self.current = 0.0

    def monotonic(self) -> float:
        return self.current


class DebouncerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.debouncer = Debouncer(QUIET_PERIOD_SECONDS, self.clock)

    def test_file_is_not_ready_before_quiet_period(self) -> None:
        self.debouncer.note_change("notes.txt")
        self.clock.current = 1.0

        self.assertEqual([], self.debouncer.ready_paths())
        self.assertEqual(["notes.txt"], self.debouncer.pending_paths())

    def test_file_is_ready_after_quiet_period(self) -> None:
        self.debouncer.note_change("notes.txt")
        self.clock.current = 2.0

        self.assertEqual(["notes.txt"], self.debouncer.ready_paths())

    def test_later_change_restarts_quiet_period(self) -> None:
        self.debouncer.note_change("notes.txt")
        self.clock.current = 1.5
        self.debouncer.note_change("notes.txt")
        self.clock.current = 3.0

        self.assertEqual([], self.debouncer.ready_paths())


if __name__ == "__main__":
    unittest.main()
