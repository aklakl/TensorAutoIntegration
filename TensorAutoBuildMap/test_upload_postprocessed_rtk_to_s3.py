#!/usr/bin/env python3
"""Unit tests for upload_postprocessed_rtk_to_s3.py.

All AWS CLI calls are mocked so tests run without network access or credentials.

Author: Ming Li <mingli19850915@gmail.com>
Date:   2026-03-10
"""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, call, patch

from upload_postprocessed_rtk_to_s3 import (
    build_s3_dir,
    list_txt_and_xray_files,
    list_xray_files,
    parse_date_from_filename,
    process_uploads,
    upload_file,
    verify_s3_file,
    verify_uploads,
)


class TestParseDateFromFilename(unittest.TestCase):
    """Tests for date extraction from filenames."""

    def test_valid_date_prefix(self):
        self.assertEqual(parse_date_from_filename("20260302XXX-YYY-ZZZ.txt"), "20260302")

    def test_valid_date_only(self):
        self.assertEqual(parse_date_from_filename("20250806.txt"), "20250806")

    def test_valid_date_with_dashes(self):
        self.assertEqual(parse_date_from_filename("20260115-some-data.txt"), "20260115")

    def test_invalid_no_date(self):
        with self.assertRaises(ValueError):
            parse_date_from_filename("exported_rtk.txt")

    def test_invalid_short_digits(self):
        with self.assertRaises(ValueError):
            parse_date_from_filename("202603.txt")

    def test_invalid_date_value(self):
        with self.assertRaises(ValueError):
            parse_date_from_filename("20261332-data.txt")

    def test_invalid_month_13(self):
        with self.assertRaises(ValueError):
            parse_date_from_filename("20261300-data.txt")


class TestBuildS3Dir(unittest.TestCase):
    """Tests for S3 directory path construction."""

    def test_default_path(self):
        result = build_s3_dir("autox-sanjose-mapping", "pacifica-us-1x1", "20250806")
        self.assertEqual(
            result,
            "s3://autox-sanjose-mapping/raw/new_map/pacifica-us-1x1/20250806/",
        )

    def test_custom_bucket_and_vehicle(self):
        result = build_s3_dir("my-bucket", "vehicle-2", "20260101")
        self.assertEqual(result, "s3://my-bucket/raw/new_map/vehicle-2/20260101/")


class TestListXrayFiles(unittest.TestCase):
    """Tests for listing xray files from S3 (mocked)."""

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_returns_xray_files(self, mock_cmd):
        mock_cmd.return_value = MagicMock(
            returncode=0,
            stdout=(
                "2025-08-06 10:00:00  123456 2025-08-06-14-45-59.xray\n"
                "2025-08-06 10:01:00  789012 2025-08-06-14-52-27.xray\n"
                "2025-08-06 10:02:00    1024 some-other-file.txt\n"
            ),
        )
        result = list_xray_files("s3://bucket/path/")
        self.assertEqual(result, ["2025-08-06-14-45-59.xray", "2025-08-06-14-52-27.xray"])

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_returns_empty_on_error(self, mock_cmd):
        mock_cmd.return_value = MagicMock(
            returncode=1, stderr="AccessDenied"
        )
        result = list_xray_files("s3://bucket/path/")
        self.assertEqual(result, [])

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_returns_empty_when_no_xray(self, mock_cmd):
        mock_cmd.return_value = MagicMock(
            returncode=0,
            stdout="2025-08-06 10:02:00  1024 some-other-file.txt\n",
        )
        result = list_xray_files("s3://bucket/path/")
        self.assertEqual(result, [])


class TestListTxtAndXrayFiles(unittest.TestCase):
    """Tests for listing .txt and .xray files from S3 (mocked)."""

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_returns_txt_and_xray_only(self, mock_cmd):
        mock_cmd.return_value = MagicMock(
            returncode=0,
            stdout=(
                "2025-08-06 10:00:00  123456 2025-08-06-14-45-59.xray\n"
                "2025-08-06 10:01:00    2048 2025-08-06-14-45-59.txt\n"
                "2025-08-06 10:02:00  789012 2025-08-06-14-52-27.xray\n"
                "2025-08-06 10:03:00    4096 some-log-file.log\n"
                "2025-08-06 10:04:00    1024 2025-08-06-14-52-27.txt\n"
            ),
        )
        result = list_txt_and_xray_files("s3://bucket/path/")
        self.assertEqual(len(result), 4)
        self.assertTrue(all(
            e.endswith(".xray") or e.endswith(".txt") for e in result
        ))

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_returns_empty_on_error(self, mock_cmd):
        mock_cmd.return_value = MagicMock(
            returncode=1, stderr="AccessDenied"
        )
        result = list_txt_and_xray_files("s3://bucket/path/")
        self.assertEqual(result, [])

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_returns_empty_when_no_match(self, mock_cmd):
        mock_cmd.return_value = MagicMock(
            returncode=0,
            stdout="2025-08-06 10:00:00  1024 some-log-file.log\n",
        )
        result = list_txt_and_xray_files("s3://bucket/path/")
        self.assertEqual(result, [])

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_excludes_non_matching_extensions(self, mock_cmd):
        mock_cmd.return_value = MagicMock(
            returncode=0,
            stdout=(
                "2025-08-06 10:00:00  100 file.xray\n"
                "2025-08-06 10:01:00  200 file.txt\n"
                "2025-08-06 10:02:00  300 file.csv\n"
                "2025-08-06 10:03:00  400 file.json\n"
            ),
        )
        result = list_txt_and_xray_files("s3://bucket/path/")
        self.assertEqual(len(result), 2)


class TestUploadFile(unittest.TestCase):
    """Tests for single file upload (mocked)."""

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_upload_success(self, mock_cmd):
        mock_cmd.return_value = MagicMock(returncode=0)
        self.assertTrue(upload_file("/tmp/file.txt", "s3://bucket/file.txt"))

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_upload_failure(self, mock_cmd):
        mock_cmd.return_value = MagicMock(returncode=1, stderr="upload error")
        self.assertFalse(upload_file("/tmp/file.txt", "s3://bucket/file.txt"))


class TestVerifyS3File(unittest.TestCase):
    """Tests for S3 file existence verification (mocked)."""

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_file_exists(self, mock_cmd):
        mock_cmd.return_value = MagicMock(
            returncode=0, stdout="2025-08-06 10:00:00  123456 file.txt"
        )
        self.assertTrue(verify_s3_file("s3://bucket/file.txt"))

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_file_missing(self, mock_cmd):
        mock_cmd.return_value = MagicMock(returncode=1, stdout="")
        self.assertFalse(verify_s3_file("s3://bucket/file.txt"))

    @patch("upload_postprocessed_rtk_to_s3.run_cmd")
    def test_empty_response(self, mock_cmd):
        mock_cmd.return_value = MagicMock(returncode=0, stdout="")
        self.assertFalse(verify_s3_file("s3://bucket/file.txt"))


class TestProcessUploads(unittest.TestCase):
    """Tests for the batch upload workflow (mocked)."""

    @patch("upload_postprocessed_rtk_to_s3.upload_file")
    def test_all_uploads_succeed(self, mock_upload):
        mock_upload.return_value = True

        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"RTK data content")
            tmp_path = Path(f.name)

        try:
            xrays = ["trip-a.xray", "trip-b.xray"]
            s3_dir = "s3://bucket/raw/new_map/vehicle/20250806/"
            succeeded, failed = process_uploads(tmp_path, xrays, s3_dir, dry_run=False)
            self.assertEqual(len(succeeded), 2)
            self.assertEqual(len(failed), 0)
            self.assertEqual(mock_upload.call_count, 2)
        finally:
            tmp_path.unlink(missing_ok=True)

    @patch("upload_postprocessed_rtk_to_s3.upload_file")
    def test_partial_failure(self, mock_upload):
        mock_upload.side_effect = [True, False, True]

        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"RTK data content")
            tmp_path = Path(f.name)

        try:
            xrays = ["a.xray", "b.xray", "c.xray"]
            s3_dir = "s3://bucket/path/"
            succeeded, failed = process_uploads(tmp_path, xrays, s3_dir, dry_run=False)
            self.assertEqual(succeeded, ["a.xray", "c.xray"])
            self.assertEqual(failed, ["b.xray"])
        finally:
            tmp_path.unlink(missing_ok=True)

    def test_dry_run_skips_upload(self):
        with tempfile.NamedTemporaryFile(suffix=".txt", delete=False) as f:
            f.write(b"RTK data content")
            tmp_path = Path(f.name)

        try:
            xrays = ["trip-a.xray", "trip-b.xray"]
            s3_dir = "s3://bucket/path/"
            succeeded, failed = process_uploads(tmp_path, xrays, s3_dir, dry_run=True)
            self.assertEqual(len(succeeded), 2)
            self.assertEqual(len(failed), 0)
        finally:
            tmp_path.unlink(missing_ok=True)


class TestVerifyUploads(unittest.TestCase):
    """Tests for the post-upload verification step (mocked)."""

    @patch("upload_postprocessed_rtk_to_s3.verify_s3_file")
    def test_all_verified(self, mock_verify):
        mock_verify.return_value = True
        verified, missing = verify_uploads(
            ["a.xray", "b.xray"], "s3://bucket/path/", dry_run=False
        )
        self.assertEqual(verified, ["a.xray", "b.xray"])
        self.assertEqual(missing, [])

    @patch("upload_postprocessed_rtk_to_s3.verify_s3_file")
    def test_some_missing(self, mock_verify):
        mock_verify.side_effect = [True, False]
        verified, missing = verify_uploads(
            ["a.xray", "b.xray"], "s3://bucket/path/", dry_run=False
        )
        self.assertEqual(verified, ["a.xray"])
        self.assertEqual(missing, ["b.xray"])

    def test_dry_run_skips_verification(self):
        verified, missing = verify_uploads(
            ["a.xray", "b.xray"], "s3://bucket/path/", dry_run=True
        )
        self.assertEqual(verified, ["a.xray", "b.xray"])
        self.assertEqual(missing, [])


class TestMainCLI(unittest.TestCase):
    """Integration-level tests for the CLI entry point (mocked AWS calls)."""

    @patch("upload_postprocessed_rtk_to_s3.list_txt_and_xray_files", return_value=[])
    @patch("upload_postprocessed_rtk_to_s3.verify_s3_file", return_value=True)
    @patch("upload_postprocessed_rtk_to_s3.upload_file", return_value=True)
    @patch("upload_postprocessed_rtk_to_s3.list_xray_files")
    def test_end_to_end_dry_run(self, mock_list, mock_upload, mock_verify, mock_listing):
        mock_list.return_value = ["2025-08-06-14-45-59.xray"]

        with tempfile.NamedTemporaryFile(
            prefix="20250806", suffix=".txt", delete=False
        ) as f:
            f.write(b"test data")
            tmp_path = f.name

        try:
            import upload_postprocessed_rtk_to_s3 as module

            with patch(
                "sys.argv",
                ["prog", "--rtk_txt", tmp_path, "--dry_run"],
            ):
                module.main()

            mock_upload.assert_not_called()
            mock_verify.assert_not_called()
            mock_listing.assert_not_called()
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    @patch("upload_postprocessed_rtk_to_s3.list_txt_and_xray_files")
    @patch("upload_postprocessed_rtk_to_s3.verify_s3_file", return_value=True)
    @patch("upload_postprocessed_rtk_to_s3.upload_file", return_value=True)
    @patch("upload_postprocessed_rtk_to_s3.list_xray_files")
    def test_end_to_end_real_upload(self, mock_list, mock_upload, mock_verify, mock_listing):
        mock_list.return_value = [
            "2025-08-06-14-45-59.xray",
            "2025-08-06-14-52-27.xray",
        ]
        mock_listing.return_value = [
            "2025-08-06 10:00:00  123456 2025-08-06-14-45-59.xray",
            "2025-08-06 10:01:00    2048 2025-08-06-14-45-59.txt",
            "2025-08-06 10:02:00  789012 2025-08-06-14-52-27.xray",
            "2025-08-06 10:03:00    1024 2025-08-06-14-52-27.txt",
        ]

        with tempfile.NamedTemporaryFile(
            prefix="20250806", suffix=".txt", delete=False
        ) as f:
            f.write(b"test data")
            tmp_path = f.name

        try:
            import upload_postprocessed_rtk_to_s3 as module

            with patch("sys.argv", ["prog", "--rtk_txt", tmp_path]):
                module.main()

            self.assertEqual(mock_upload.call_count, 2)
            self.assertEqual(mock_verify.call_count, 2)
            mock_listing.assert_called_once()
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    @patch("upload_postprocessed_rtk_to_s3.list_xray_files", return_value=[])
    def test_exits_when_no_xray_found(self, mock_list):
        with tempfile.NamedTemporaryFile(
            prefix="20250806", suffix=".txt", delete=False
        ) as f:
            f.write(b"test data")
            tmp_path = f.name

        try:
            import upload_postprocessed_rtk_to_s3 as module

            with patch("sys.argv", ["prog", "--rtk_txt", tmp_path]):
                with self.assertRaises(SystemExit) as ctx:
                    module.main()
                self.assertEqual(ctx.exception.code, 1)
        finally:
            Path(tmp_path).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
