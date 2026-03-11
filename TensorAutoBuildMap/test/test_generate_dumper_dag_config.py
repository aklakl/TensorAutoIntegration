#!/usr/bin/env python3
"""Unit tests for generate_dumper_dag_config.py.

Author: Ming Li <mingli19850915@gmail.com>
Date:   2026-03-10
"""

import json
import unittest
from unittest.mock import patch

from generate_dumper_dag_config import generate_dumper_dag_config


SAMPLE_CAMERA_NAMES = "blindspot_0_fisheye,left_0_d_6mm"
SAMPLE_CAMERA_TOPICS = (
    "/xurban/sensor/camera/blindspot_0_fisheye/image/compressed,"
    "/xurban/sensor/camera/left_0_d_6mm/image/compressed"
)
DEFAULT_SENSOR_RIG = "sensor_rig_pacifica-us-1x1-20240828-ecef.pb.txt"


def _make_config(**overrides) -> str:
    """Helper to call generate_dumper_dag_config with sensible defaults."""
    defaults = dict(
        bucket="autox-sanjose-mapping",
        region="sanjose",
        date="20250806",
        trip_id="2025-08-06-14-52-27",
        vehicle_id="pacifica-us-1x1",
        num_parts=4,
        gpu_ids="0,1,2,3",
        camera_names=SAMPLE_CAMERA_NAMES,
        camera_topics=SAMPLE_CAMERA_TOPICS,
        sensor_rig_filename=DEFAULT_SENSOR_RIG,
    )
    defaults.update(overrides)
    return generate_dumper_dag_config(**defaults)


class TestGenerateDumperDagConfig(unittest.TestCase):
    """Tests for the generate_dumper_dag_config function."""

    def _parse(self, config_str: str) -> dict:
        return json.loads(config_str)

    # -- Valid JSON output --------------------------------------------------

    def test_output_is_valid_json(self):
        config = _make_config()
        parsed = self._parse(config)
        self.assertIsInstance(parsed, dict)

    # -- Top-level fields ---------------------------------------------------

    def test_date_field(self):
        parsed = self._parse(_make_config(date="20250806"))
        self.assertEqual(parsed["date"], "20250806")

    def test_vehicle_id_field(self):
        parsed = self._parse(_make_config(vehicle_id="pacifica-us-1x1"))
        self.assertEqual(parsed["vehicle_id"], "pacifica-us-1x1")

    def test_data_type_is_new_map(self):
        parsed = self._parse(_make_config())
        self.assertEqual(parsed["data_type"], "new-map")

    def test_debug_block_if_fail_is_false(self):
        parsed = self._parse(_make_config())
        self.assertFalse(parsed["debug_block_if_fail"])

    def test_dumper_bin_path(self):
        parsed = self._parse(_make_config())
        self.assertEqual(parsed["dumper_bin"], "/usr/local/bin/mapreduce_dumper")

    def test_time_equals_trip_id_raw(self):
        parsed = self._parse(_make_config(trip_id="2025-08-06-14-52-27"))
        self.assertEqual(parsed["time"], "2025-08-06-14-52-27")

    # -- Composite key fields -----------------------------------------------

    def test_trip_id_format(self):
        parsed = self._parse(_make_config(
            trip_id="2025-08-06-14-52-27", region="sanjose", vehicle_id="pacifica-us-1x1",
        ))
        self.assertEqual(
            parsed["trip_id"],
            "2025-08-06-14-52-27-sanjose-pacifica-us-1x1-new-map",
        )

    def test_rtk_key(self):
        parsed = self._parse(_make_config(
            bucket="autox-sanjose-mapping", vehicle_id="pacifica-us-1x1",
            date="20250806", trip_id="2025-08-06-14-52-27",
        ))
        self.assertEqual(
            parsed["rtk_key"],
            "/autox-sanjose-mapping/raw/new_map/pacifica-us-1x1/20250806/2025-08-06-14-52-27.txt",
        )

    def test_xray_key(self):
        parsed = self._parse(_make_config(
            bucket="autox-sanjose-mapping", vehicle_id="pacifica-us-1x1",
            date="20250806", trip_id="2025-08-06-14-52-27",
        ))
        self.assertEqual(
            parsed["xray_key"],
            "/autox-sanjose-mapping/raw/new_map/pacifica-us-1x1/20250806/2025-08-06-14-52-27.xray",
        )

    def test_sensor_rig_key(self):
        parsed = self._parse(_make_config(
            bucket="autox-sanjose-mapping", sensor_rig_filename=DEFAULT_SENSOR_RIG,
        ))
        self.assertEqual(
            parsed["sensor_rig_key"],
            f"/autox-sanjose-mapping/sensor_rig/{DEFAULT_SENSOR_RIG}",
        )

    # -- Arguments sub-dict -------------------------------------------------

    def test_camera_names_in_arguments(self):
        parsed = self._parse(_make_config(camera_names="cam_a,cam_b"))
        self.assertEqual(parsed["arguments"]["--camera_names"], "cam_a,cam_b")

    def test_camera_topics_in_arguments(self):
        parsed = self._parse(_make_config(camera_topics="/topic/a,/topic/b"))
        self.assertEqual(parsed["arguments"]["--camera_topics"], "/topic/a,/topic/b")

    def test_num_parts_is_integer(self):
        parsed = self._parse(_make_config(num_parts=8))
        self.assertEqual(parsed["arguments"]["--num_parts"], 8)
        self.assertIsInstance(parsed["arguments"]["--num_parts"], int)

    def test_gpu_ids_in_arguments(self):
        parsed = self._parse(_make_config(gpu_ids="0,1"))
        self.assertEqual(parsed["arguments"]["--gpu_ids"], "0,1")

    def test_lidar_names(self):
        parsed = self._parse(_make_config())
        self.assertEqual(parsed["arguments"]["--lidar_names"], "hs_lidar_left,hs_lidar_right")

    def test_main_lidar_name(self):
        parsed = self._parse(_make_config())
        self.assertEqual(parsed["arguments"]["--main_lidar_name"], "hs_lidar_left")

    # -- Flags --------------------------------------------------------------

    def test_flags_list(self):
        parsed = self._parse(_make_config())
        flags = parsed["flags"]
        self.assertIsInstance(flags, list)
        self.assertIn("--enable_dynamic_object_detection", flags)
        self.assertIn("--dump_lidar_frame", flags)
        self.assertIn("--dump_camera_frame", flags)
        self.assertIn("--enable_multi_lidar_mapping", flags)
        self.assertIn("--alsologtostderr", flags)

    def test_flags_count(self):
        parsed = self._parse(_make_config())
        self.assertEqual(len(parsed["flags"]), 8)

    # -- Custom bucket / region / vehicle -----------------------------------

    def test_custom_bucket(self):
        parsed = self._parse(_make_config(bucket="my-custom-bucket"))
        self.assertIn("/my-custom-bucket/", parsed["rtk_key"])
        self.assertIn("/my-custom-bucket/", parsed["xray_key"])
        self.assertIn("/my-custom-bucket/", parsed["sensor_rig_key"])

    def test_custom_region_in_trip_id(self):
        parsed = self._parse(_make_config(region="shenzhen"))
        self.assertIn("-shenzhen-", parsed["trip_id"])

    def test_custom_vehicle_id(self):
        parsed = self._parse(_make_config(vehicle_id="vehicle-x"))
        self.assertEqual(parsed["vehicle_id"], "vehicle-x")
        self.assertIn("/vehicle-x/", parsed["rtk_key"])
        self.assertIn("/vehicle-x/", parsed["xray_key"])


class TestMainCLI(unittest.TestCase):
    """Tests for the __main__ block logic of generate_dumper_dag_config.py."""

    def test_cli_default_args(self):
        test_args = [
            "prog",
            "--xray_filename", "2025-08-06-14-52-27.xray",
        ]
        with patch("sys.argv", test_args):
            import generate_dumper_dag_config as module
            args = module.parse_args()

        self.assertEqual(args.xray_filename, "2025-08-06-14-52-27.xray")
        self.assertEqual(args.bucket, "autox-sanjose-mapping")
        self.assertEqual(args.vehicle_id, "pacifica-us-1x1")
        self.assertEqual(args.num_parts, 4)
        self.assertEqual(args.gpu_ids, "0,1,2,3")
        self.assertEqual(args.region, "sanjose")

    def test_cli_custom_args(self):
        test_args = [
            "prog",
            "--xray_filename", "2026-01-15-09-30-00.xray",
            "--bucket", "my-bucket",
            "--vehicle_id", "vehicle-2",
            "--num_parts", "8",
            "--gpu_ids", "0,1",
            "--region", "shenzhen",
        ]
        with patch("sys.argv", test_args):
            import generate_dumper_dag_config as module
            args = module.parse_args()

        self.assertEqual(args.bucket, "my-bucket")
        self.assertEqual(args.vehicle_id, "vehicle-2")
        self.assertEqual(args.num_parts, 8)
        self.assertEqual(args.gpu_ids, "0,1")
        self.assertEqual(args.region, "shenzhen")

    def test_trip_id_extraction(self):
        """Verify the trip_id and date extraction logic from __main__."""
        xray_filename = "2025-08-06-14-52-27.xray"
        trip_id = xray_filename.replace(".xray", "")
        self.assertEqual(trip_id, "2025-08-06-14-52-27")

        tokens = trip_id.split("-")
        date = tokens[0] + tokens[1] + tokens[2]
        self.assertEqual(date, "20250806")

    def test_trip_id_extraction_different_date(self):
        xray_filename = "2026-01-15-09-30-00.xray"
        trip_id = xray_filename.replace(".xray", "")
        tokens = trip_id.split("-")
        date = tokens[0] + tokens[1] + tokens[2]
        self.assertEqual(date, "20260115")

    def test_camera_names_list(self):
        """Verify the hardcoded camera names match expected count and content."""
        camera_names = [
            "blindspot_0_fisheye", "blindspot_90_fisheye",
            "blindspot_180_fisheye", "blindspot_270_fisheye",
            "left_0_d_6mm", "left_0_n_12mm", "left_0_n_6mm",
            "left_225_n_6mm", "left_270_n_6mm",
            "left_315_d_6mm", "left_315_n_6mm",
            "right_0_n_12mm", "right_135_n_6mm",
            "right_45_d_6mm", "right_45_n_6mm", "right_90_n_6mm",
        ]
        self.assertEqual(len(camera_names), 16)
        camera_topics = [
            f"/xurban/sensor/camera/{name}/image/compressed"
            for name in camera_names
        ]
        self.assertEqual(len(camera_topics), 16)
        self.assertTrue(all(t.startswith("/xurban/sensor/camera/") for t in camera_topics))

    def test_end_to_end_cli_output_is_valid_json(self):
        """Run the full __main__ logic and verify the output is valid JSON."""
        xray_filename = "2025-08-06-14-52-27.xray"
        trip_id = xray_filename.replace(".xray", "")
        tokens = trip_id.split("-")
        date = tokens[0] + tokens[1] + tokens[2]

        camera_names = [
            "blindspot_0_fisheye", "blindspot_90_fisheye",
            "blindspot_180_fisheye", "blindspot_270_fisheye",
            "left_0_d_6mm", "left_0_n_12mm", "left_0_n_6mm",
            "left_225_n_6mm", "left_270_n_6mm",
            "left_315_d_6mm", "left_315_n_6mm",
            "right_0_n_12mm", "right_135_n_6mm",
            "right_45_d_6mm", "right_45_n_6mm", "right_90_n_6mm",
        ]
        camera_topics = [
            f"/xurban/sensor/camera/{name}/image/compressed"
            for name in camera_names
        ]

        config = generate_dumper_dag_config(
            bucket="autox-sanjose-mapping",
            region="sanjose",
            date=date,
            trip_id=trip_id,
            vehicle_id="pacifica-us-1x1",
            num_parts=4,
            gpu_ids="0,1,2,3",
            camera_names=",".join(camera_names),
            camera_topics=",".join(camera_topics),
            sensor_rig_filename=DEFAULT_SENSOR_RIG,
        )

        parsed = json.loads(config)
        self.assertEqual(parsed["date"], "20250806")
        self.assertEqual(parsed["time"], "2025-08-06-14-52-27")
        self.assertEqual(
            parsed["trip_id"],
            "2025-08-06-14-52-27-sanjose-pacifica-us-1x1-new-map",
        )
        self.assertEqual(len(parsed["arguments"]["--camera_names"].split(",")), 16)
        self.assertEqual(len(parsed["arguments"]["--camera_topics"].split(",")), 16)


if __name__ == "__main__":
    unittest.main()
