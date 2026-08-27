import os
import unittest


class TestHarness(unittest.TestCase):
    """O arnes tem de valer para arquivo de teste novo sem ele lembrar de
    setar QT_QPA_PLATFORM por conta propria."""

    def test_qt_runs_offscreen(self):
        self.assertEqual(os.environ.get("QT_QPA_PLATFORM"), "offscreen")


if __name__ == "__main__":
    unittest.main()
