import unittest

from fan_control import effective_rpm_range, percent_to_rpm


class FanPercentMappingTests(unittest.TestCase):
    def test_zero_means_firmware_auto(self):
        self.assertEqual(percent_to_rpm(0, 1500, 5000), 0)

    def test_endpoints_map_to_supported_range(self):
        self.assertEqual(percent_to_rpm(1, 1500, 5000), 1500)
        self.assertEqual(percent_to_rpm(100, 1500, 5000), 5000)

    def test_values_are_quantized_to_100_rpm(self):
        for percent in range(1, 101):
            rpm = percent_to_rpm(percent, 1500, 5000)
            self.assertGreaterEqual(rpm, 1500)
            self.assertLessEqual(rpm, 5000)
            self.assertEqual(rpm % 100, 0)

    def test_firmware_limits_are_aligned_inward(self):
        self.assertEqual(effective_rpm_range(1537, 5039), (1600, 5000))

    def test_invalid_range_is_rejected(self):
        with self.assertRaises(ValueError):
            percent_to_rpm(50, 0, 5000)
        with self.assertRaises(ValueError):
            percent_to_rpm(50, 4000, 3000)


if __name__ == "__main__":
    unittest.main()
