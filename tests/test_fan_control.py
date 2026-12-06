import unittest

from fan_control import (
    DYTC_CMD_RESET,
    DYTC_FUNCTION_STD,
    DYTC_MODE_BALANCED,
    DYTC_MODE_PERFORMANCE,
    DYTC_MODE_QUIET,
    DYTC_SET_MMC_PERFORMANCE,
    DYTC_SET_MMC_QUIET,
    LenovoDytc,
)


class DytcStatusDecodeTests(unittest.TestCase):
    def test_users_quiet_status(self):
        # Observed on the ThinkBook 20VF: MMC function, Quiet mode.
        self.assertEqual(LenovoDytc._decode(0x08003B01), (11, 3))

    def test_users_performance_status(self):
        # Observed after the verified DYTC SET on the ThinkBook 20VF.
        self.assertEqual(LenovoDytc._decode(0x08002B01), (11, 2))

    def test_profile_constants_match_upstream_command_layout(self):
        self.assertEqual(DYTC_MODE_QUIET, 3)
        self.assertEqual(DYTC_MODE_PERFORMANCE, 2)
        self.assertEqual(DYTC_SET_MMC_QUIET, 0x0013B001)
        self.assertEqual(DYTC_SET_MMC_PERFORMANCE, 0x0012B001)

    def test_users_balanced_status_after_reset(self):
        # Observed after DYTC RESET on the ThinkBook 20VF.
        self.assertEqual(LenovoDytc._decode(0x0001F001), (DYTC_FUNCTION_STD, DYTC_MODE_BALANCED))

    def test_balanced_reset_constant(self):
        self.assertEqual(DYTC_CMD_RESET, 0x1FF)
        self.assertEqual(DYTC_FUNCTION_STD, 0)
        self.assertEqual(DYTC_MODE_BALANCED, 15)


if __name__ == "__main__":
    unittest.main()
