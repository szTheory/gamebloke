import unittest

import phase37_compare


class PairIdentityTests(unittest.TestCase):
    def test_pair_rejects_reused_driver_record_identity(self):
        raw = {
            "work": {"frames": 120, "applied_input": [{"operation": 0, "pressed_mask": 0}]},
            "video": {"sha256": "a" * 64},
            "audio": {"applicable": False},
            "callbacks": {"video_frames": 0},
        }
        samples = [
            {"sample_id": "baseline-01", "variant": "baseline", "record_id": "reused-record",
             "launch_start_mono_ns": 10, "completion_mono_ns": 20, "raw_record": raw},
            {"sample_id": "candidate-02", "variant": "candidate", "record_id": "reused-record",
             "launch_start_mono_ns": 21, "completion_mono_ns": 30, "raw_record": raw},
        ]

        with self.assertRaises(phase37_compare.CompareError) as caught:
            phase37_compare.verify_pair(samples)

        self.assertEqual("reused-sample", caught.exception.code)


if __name__ == "__main__":
    unittest.main()
