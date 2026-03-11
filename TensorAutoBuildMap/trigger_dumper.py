#!/usr/bin/env python3
"""
Trigger Dumper orchestration script.

Connects the RTK upload and DAG config generation into a single workflow:
  1. Upload postprocessed RTK data to S3 (via upload_postprocessed_rtk_to_s3).
  2. Generate dumper DAG config for each xray file (via generate_dumper_dag_config).
  3. Optionally trigger the Airflow DAG via REST API.

Author: Ming Li <mingli19850915@gmail.com>
Date:   2026-03-10
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

from upload_postprocessed_rtk_to_s3 import (
    build_s3_dir,
    list_txt_and_xray_files,
    list_xray_files,
    parse_date_from_filename,
    print_summary,
    process_uploads,
    verify_uploads,
    warn,
)
from generate_dumper_dag_config import generate_dumper_dag_config

AIRFLOW_BASE_URL = "http://10.212.1.6:32666"
AIRFLOW_DAG_ID = "mapping__map_dumping"
AIRFLOW_TRIGGER_URL = (
    f"{AIRFLOW_BASE_URL}/api/v1/dags/{AIRFLOW_DAG_ID}/dagRuns"
)

CAMERA_NAMES = [
    "blindspot_0_fisheye",
    "blindspot_90_fisheye",
    "blindspot_180_fisheye",
    "blindspot_270_fisheye",
    "left_0_d_6mm",
    "left_0_n_12mm",
    "left_0_n_6mm",
    "left_225_n_6mm",
    "left_270_n_6mm",
    "left_315_d_6mm",
    "left_315_n_6mm",
    "right_0_n_12mm",
    "right_135_n_6mm",
    "right_45_d_6mm",
    "right_45_n_6mm",
    "right_90_n_6mm",
]

CAMERA_TOPICS = [
    f"/xurban/sensor/camera/{name}/image/compressed" for name in CAMERA_NAMES
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def xray_to_trip_id(xray_filename: str) -> str:
    """Extract trip_id from an xray filename, e.g. '2025-08-06-14-52-27.xray' -> '2025-08-06-14-52-27'."""
    return xray_filename.removesuffix(".xray")


def trip_id_to_date(trip_id: str) -> str:
    """Extract the 8-digit date from a trip_id, e.g. '2025-08-06-14-52-27' -> '20250806'."""
    tokens = trip_id.split("-")
    return tokens[0] + tokens[1] + tokens[2]


def trigger_airflow_dag(dag_config_json: str, dry_run: bool) -> bool:
    """POST the DAG config to Airflow REST API to trigger a DAG run.

    Returns True on success, False on failure.
    """
    if dry_run:
        print(warn("  (dry run - Airflow trigger skipped)"))
        return True

    payload = json.dumps({"conf": json.loads(dag_config_json)}).encode()
    req = urllib.request.Request(
        AIRFLOW_TRIGGER_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode()
            print(f"  [OK] Airflow response ({resp.status}): {body[:200]}")
            return True
    except urllib.error.HTTPError as exc:
        body = exc.read().decode() if exc.fp else ""
        print(f"  [FAIL] HTTP {exc.code}: {body[:200]}")
        return False
    except urllib.error.URLError as exc:
        print(f"  [FAIL] Connection error: {exc.reason}")
        return False


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Trigger Dumper: upload postprocessed RTK to S3, generate "
            "dumper DAG config, and optionally trigger the Airflow DAG."
        ),
    )

    parser.add_argument(
        "--rtk_txt", required=True,
        help="Local path to the postprocessed RTK .txt file (filename starts with YYYYMMDD).",
    )
    parser.add_argument(
        "--vehicle_id", default="pacifica-us-1x1",
        help="Vehicle ID (default: pacifica-us-1x1).",
    )
    parser.add_argument(
        "--bucket", default="autox-sanjose-mapping",
        help="S3 bucket name (default: autox-sanjose-mapping).",
    )
    parser.add_argument(
        "--date", default=None,
        help="Override collection date (YYYYMMDD). Auto-parsed from filename if omitted.",
    )
    parser.add_argument(
        "--region", default="sanjose",
        help="Region name (default: sanjose).",
    )
    parser.add_argument(
        "--num_parts", type=int, default=4,
        help="Number of parallel dump parts (default: 4).",
    )
    parser.add_argument(
        "--gpu_ids", default="0,1,2,3",
        help="Comma-separated GPU IDs (default: 0,1,2,3).",
    )
    parser.add_argument(
        "--sensor_rig_filename",
        default="sensor_rig_pacifica-us-1x1-20240828-ecef.pb.txt",
        help="Sensor rig filename on S3 (under s3://<bucket>/sensor_rig/).",
    )
    parser.add_argument(
        "--dry_run", action="store_true",
        help="Preview all actions without uploading or triggering.",
    )
    parser.add_argument(
        "--trigger", action="store_true",
        help="Automatically trigger the Airflow DAG after generating the config.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    args = parse_args()

    if args.dry_run:
        print(warn("\n" + "*" * 60))
        print(warn("  DRY RUN MODE - no uploads or triggers will happen"))
        print(warn("*" * 60))

    # ── Phase 1: Upload RTK to S3 ─────────────────────────────────────────

    print("\n" + "=" * 60)
    print("  PHASE 1: Upload postprocessed RTK to S3")
    print("=" * 60)

    # Step 1: Validate local file and resolve date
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

    # Step 2: List xray files on S3
    print("\n=== Step 2: List xray files on S3 ===")

    s3_dir = build_s3_dir(args.bucket, args.vehicle_id, date_str)
    print(f"  S3 directory: {s3_dir}")

    xray_files = list_xray_files(s3_dir)
    if not xray_files:
        print("  [ERROR] No .xray files found. Nothing to do.")
        sys.exit(1)

    print(f"  Found {len(xray_files)} xray file(s):")
    for xf in xray_files:
        print(f"    - {xf}")

    # Step 3: Upload
    print("\n=== Step 3: Upload postprocessed RTK for each xray ===")
    succeeded, failed = process_uploads(local_txt, xray_files, s3_dir, args.dry_run)

    # Step 4: Verify
    print("\n=== Step 4: Verify uploads on S3 ===")
    verified, missing = verify_uploads(succeeded, s3_dir, args.dry_run)

    # Step 5: S3 listing
    print("\n=== Step 5: S3 listing - .txt & .xray files ===")
    if args.dry_run:
        print(warn("  (dry run - skipped)"))
    else:
        listing = list_txt_and_xray_files(s3_dir)
        if listing:
            for entry in listing:
                print(f"  {entry}")
            print(f"\n  Total: {len(listing)} file(s)")
        else:
            print("  (no .txt or .xray files found)")

    # Upload summary
    print_summary(
        total=len(xray_files),
        succeeded=succeeded,
        failed=failed,
        verified=verified,
        missing=missing,
        dry_run=args.dry_run,
    )

    if failed or missing:
        print("\n  [ABORT] Upload had failures. Fix issues before generating DAG config.")
        sys.exit(1)

    # ── Phase 2: Generate DAG configs ─────────────────────────────────────

    print("\n" + "=" * 60)
    print("  PHASE 2: Generate dumper DAG config")
    print("=" * 60)

    camera_names_str = ",".join(CAMERA_NAMES)
    camera_topics_str = ",".join(CAMERA_TOPICS)

    dag_configs: list[tuple[str, str]] = []  # (xray_filename, config_json)

    for xray_name in xray_files:
        trip_id = xray_to_trip_id(xray_name)
        xray_date = trip_id_to_date(trip_id)

        print(f"\n  --- {xray_name} ---")
        print(f"  trip_id : {trip_id}")
        print(f"  date    : {xray_date}")

        config = generate_dumper_dag_config(
            bucket=args.bucket,
            region=args.region,
            date=xray_date,
            trip_id=trip_id,
            vehicle_id=args.vehicle_id,
            num_parts=args.num_parts,
            gpu_ids=args.gpu_ids,
            camera_names=camera_names_str,
            camera_topics=camera_topics_str,
            sensor_rig_filename=args.sensor_rig_filename,
        )
        dag_configs.append((xray_name, config))

    # Print all generated configs
    for xray_name, config in dag_configs:
        print(f"\n{'─' * 60}")
        print(f"  DAG config for {xray_name}:")
        print(f"{'─' * 60}")
        print(config)

    # ── Phase 3 (optional): Trigger Airflow DAG ───────────────────────────

    if args.trigger:
        print("\n" + "=" * 60)
        print("  PHASE 3: Trigger Airflow DAG")
        print("=" * 60)
        print(f"  Airflow URL: {AIRFLOW_TRIGGER_URL}")

        trigger_ok = 0
        trigger_fail = 0

        for xray_name, config in dag_configs:
            print(f"\n  --- Triggering for {xray_name} ---")
            if trigger_airflow_dag(config, args.dry_run):
                trigger_ok += 1
            else:
                trigger_fail += 1

        print(f"\n  Trigger results: {trigger_ok} succeeded, {trigger_fail} failed")
        if trigger_fail:
            sys.exit(1)
    else:
        print("\n" + "-" * 60)
        print("  Tip: copy the DAG config above and paste it into xflow at:")
        print(f"  {AIRFLOW_BASE_URL}/dags/{AIRFLOW_DAG_ID}/grid")
        print("  Or re-run with --trigger to auto-trigger via Airflow REST API.")
        print("-" * 60)

    print("\nDone.")


if __name__ == "__main__":
    main()
