#!/usr/bin/env python3
"""
Upload postprocessed RTK data to AWS S3, automatically matching all xray files
for the same collection date.

Given a local postprocessed RTK .txt file whose filename starts with an 8-digit
date (YYYYMMDD), this script:
  1. Parses the date from the filename (or uses a manual override).
  2. Lists all .xray files on S3 for that date and vehicle.
  3. For each xray file, creates a renamed copy of the txt and uploads it.
  4. Verifies every upload.
  5. Lists all .txt and .xray files on S3 for visual confirmation.
  6. Prints a summary report.

Author: Ming Li <mingli19850915@gmail.com>
Date:   2026-03-10
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path


# ---------------------------------------------------------------------------
# Terminal colors
# ---------------------------------------------------------------------------

class _Color:
    YELLOW = "\033[33m"
    BOLD_YELLOW = "\033[1;33m"
    RESET = "\033[0m"

def warn(text: str) -> str:
    """Wrap text in bold-yellow ANSI escape codes (warning color)."""
    return f"{_Color.BOLD_YELLOW}{text}{_Color.RESET}"


# ---------------------------------------------------------------------------
# AWS CLI helpers
# ---------------------------------------------------------------------------

def run_cmd(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
    """Execute a shell command, printing it for visibility."""
    print(f"  >> {' '.join(cmd)}")
    return subprocess.run(cmd, check=check, capture_output=True, text=True)


def list_xray_files(s3_dir: str) -> list[str]:
    """Return a list of .xray filenames found directly under *s3_dir*."""
    result = run_cmd(["aws", "s3", "ls", s3_dir], check=False)
    if result.returncode != 0:
        print(f"  [ERROR] Failed to list {s3_dir}: {result.stderr.strip()}")
        return []
    return [
        line.split()[-1]
        for line in result.stdout.strip().splitlines()
        if line.strip().endswith(".xray")
    ]


def upload_file(local_path: str, s3_dest: str) -> bool:
    """Upload a single local file to an S3 destination."""
    result = run_cmd(["aws", "s3", "cp", local_path, s3_dest], check=False)
    if result.returncode != 0:
        print(f"  [FAIL] {result.stderr.strip()}")
        return False
    return True


def verify_s3_file(s3_path: str) -> bool:
    """Check whether a file exists on S3 by running 'aws s3 ls'."""
    result = run_cmd(["aws", "s3", "ls", s3_path], check=False)
    if result.returncode != 0 or not result.stdout.strip():
        return False
    return True


def list_txt_and_xray_files(s3_dir: str) -> list[str]:
    """List all .txt and .xray files in an S3 directory for visual confirmation."""
    result = run_cmd(["aws", "s3", "ls", s3_dir], check=False)
    if result.returncode != 0:
        print(f"  [ERROR] Failed to list {s3_dir}: {result.stderr.strip()}")
        return []
    return [
        line.rstrip()
        for line in result.stdout.strip().splitlines()
        if line.strip().endswith(".txt") or line.strip().endswith(".xray")
    ]


# ---------------------------------------------------------------------------
# Date parsing
# ---------------------------------------------------------------------------

def parse_date_from_filename(filename: str) -> str:
    """Extract the leading 8-digit date string from a filename.

    Raises ValueError if the filename does not start with a valid YYYYMMDD date.
    """
    match = re.match(r"^(\d{8})", filename)
    if not match:
        raise ValueError(
            f"Filename '{filename}' does not start with an 8-digit date (YYYYMMDD)."
        )
    date_str = match.group(1)
    try:
        datetime.strptime(date_str, "%Y%m%d")
    except ValueError:
        raise ValueError(
            f"'{date_str}' extracted from filename is not a valid date."
        )
    return date_str


# ---------------------------------------------------------------------------
# Core workflow
# ---------------------------------------------------------------------------

def build_s3_dir(bucket: str, vehicle_id: str, date: str) -> str:
    """Construct the S3 directory path for a given vehicle and date."""
    return f"s3://{bucket}/raw/new_map/{vehicle_id}/{date}/"


def process_uploads(
    local_txt: Path,
    xray_files: list[str],
    s3_dir: str,
    dry_run: bool,
) -> tuple[list[str], list[str]]:
    """Copy, rename, and upload the txt for every xray file.

    Returns (succeeded, failed) lists of xray filenames.
    """
    succeeded: list[str] = []
    failed: list[str] = []

    with tempfile.TemporaryDirectory(prefix="rtk_upload_") as tmpdir:
        for xray_name in xray_files:
            txt_name = xray_name.removesuffix(".xray") + ".txt"
            tmp_txt = Path(tmpdir) / txt_name
            s3_dest = f"{s3_dir}{txt_name}"

            print(f"\n  --- {xray_name} ---")
            print(f"  Copy   : {local_txt.name} -> {txt_name}")
            print(f"  Upload : {s3_dest}")

            if dry_run:
                print(warn("  (dry run – skipped)"))
                succeeded.append(xray_name)
                continue

            shutil.copy2(local_txt, tmp_txt)

            if upload_file(str(tmp_txt), s3_dest):
                succeeded.append(xray_name)
            else:
                failed.append(xray_name)

    return succeeded, failed


def verify_uploads(
    succeeded: list[str],
    s3_dir: str,
    dry_run: bool,
) -> tuple[list[str], list[str]]:
    """Verify that each successfully uploaded txt actually exists on S3.

    Returns (verified, missing) lists of xray filenames.
    """
    if dry_run:
        return succeeded[:], []

    verified: list[str] = []
    missing: list[str] = []

    for xray_name in succeeded:
        txt_name = xray_name.removesuffix(".xray") + ".txt"
        s3_path = f"{s3_dir}{txt_name}"

        if verify_s3_file(s3_path):
            print(f"  [OK]   {txt_name}")
            verified.append(xray_name)
        else:
            print(f"  [MISS] {txt_name}")
            missing.append(xray_name)

    return verified, missing


def print_summary(
    total: int,
    succeeded: list[str],
    failed: list[str],
    verified: list[str],
    missing: list[str],
    dry_run: bool,
) -> None:
    """Print a human-readable summary of the upload results."""
    print("\n" + "=" * 60)
    if dry_run:
        print(warn("SUMMARY  [DRY RUN — no actual changes were made]"))
    else:
        print("SUMMARY")
    print("=" * 60)
    print(f"  Total xray files found  : {total}")
    print(f"  Upload succeeded        : {len(succeeded)}")
    print(f"  Upload failed           : {len(failed)}")
    if not dry_run:
        print(f"  Verification passed     : {len(verified)}")
        print(f"  Verification missing    : {len(missing)}")

    if failed:
        print("\n  Failed uploads:")
        for name in failed:
            print(f"    - {name}")
    if missing:
        print("\n  Missing after upload:")
        for name in missing:
            print(f"    - {name}")

    if dry_run:
        print(warn("\n  *** DRY RUN: No files were uploaded, verified, or modified. ***"))
    print("=" * 60)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Upload postprocessed RTK .txt to S3, automatically matching "
            "all .xray files for the same collection date."
        ),
    )
    parser.add_argument(
        "--rtk_txt",
        required=True,
        help=(
            "Local path to the postprocessed RTK .txt file. "
            "The filename must start with an 8-digit date (YYYYMMDD)."
        ),
    )
    parser.add_argument(
        "--vehicle_id",
        default="pacifica-us-1x1",
        help="Vehicle ID (default: pacifica-us-1x1)",
    )
    parser.add_argument(
        "--date",
        default=None,
        help=(
            "Override collection date (YYYYMMDD). "
            "If omitted, the date is parsed from the txt filename."
        ),
    )
    parser.add_argument(
        "--bucket",
        default="autox-sanjose-mapping",
        help="S3 bucket name (default: autox-sanjose-mapping)",
    )
    parser.add_argument(
        "--dry_run",
        action="store_true",
        help="Preview actions without uploading anything",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.dry_run:
        print(warn("\n" + "*" * 60))
        print(warn("  DRY RUN MODE — no files will be uploaded or modified"))
        print(warn("*" * 60))

    # -- Step 1: Validate local file and resolve date ----------------------
    print("\n=== Step 1: Validate local file & parse date ===")

    local_txt = Path(args.rtk_txt)
    if not local_txt.is_file():
        print(f"  [ERROR] File not found: {local_txt}")
        sys.exit(1)
    print(f"  File OK: {local_txt}")

    if args.date:
        date_str = args.date
        print(f"  Date (manual override): {date_str}")
    else:
        try:
            date_str = parse_date_from_filename(local_txt.name)
        except ValueError as exc:
            print(f"  [ERROR] {exc}")
            sys.exit(1)
        print(f"  Date (from filename)  : {date_str}")

    # -- Step 2: List xray files on S3 for that date -----------------------
    print("\n=== Step 2: List xray files on S3 ===")

    s3_dir = build_s3_dir(args.bucket, args.vehicle_id, date_str)
    print(f"  S3 directory: {s3_dir}")

    xray_files = list_xray_files(s3_dir)
    if not xray_files:
        print("  [ERROR] No .xray files found. Nothing to upload.")
        sys.exit(1)

    print(f"  Found {len(xray_files)} xray file(s):")
    for xf in xray_files:
        print(f"    - {xf}")

    # -- Step 3: Copy, rename, and upload ----------------------------------
    print("\n=== Step 3: Upload postprocessed RTK for each xray ===")

    succeeded, failed = process_uploads(local_txt, xray_files, s3_dir, args.dry_run)

    # -- Step 4: Verify uploads --------------------------------------------
    print("\n=== Step 4: Verify uploads on S3 ===")

    verified, missing = verify_uploads(succeeded, s3_dir, args.dry_run)

    # -- Step 5: Display all .txt and .xray files on S3 --------------------
    print("\n=== Step 5: S3 listing — .txt & .xray files ===")
    print(f"  aws s3 ls {s3_dir} | grep -E '\\.(txt|xray)$'")

    if args.dry_run:
        print(warn("  (dry run – skipped)"))
    else:
        listing = list_txt_and_xray_files(s3_dir)
        if listing:
            for entry in listing:
                print(f"  {entry}")
            print(f"\n  Total: {len(listing)} file(s)")
        else:
            print("  (no .txt or .xray files found)")

    # -- Step 6: Summary ---------------------------------------------------
    print_summary(
        total=len(xray_files),
        succeeded=succeeded,
        failed=failed,
        verified=verified,
        missing=missing,
        dry_run=args.dry_run,
    )

    if failed or missing:
        sys.exit(1)


if __name__ == "__main__":
    main()
