# Trigger Dumper Orchestration Script

> **Author:** Ming Li \<mingli19850915@gmail.com\>
> **Date:** 2026-03-10

One-click orchestration script that chains postprocessed RTK data upload with Dumper DAG triggering. Integrates `upload_postprocessed_rtk_to_s3.py` and `generate_dumper_dag_config.py` into a single workflow.

## Architecture

```mermaid
flowchart TD
    subgraph input [Input]
        RTK["Postprocessed RTK .txt file\n(filename starts with YYYYMMDD)"]
        Params["Optional: vehicle_id, date,\nbucket, region, num_parts, etc."]
    end

    subgraph phase1 [Phase 1 – Upload RTK to S3]
        Validate["Check file exists"]
        ParseDate["Extract date from filename"]
        S3List["List .xray files on S3\nfor that date"]
        Upload["Copy .txt, rename, upload to S3"]
        Verify["Verify uploads"]
    end

    subgraph phase2 [Phase 2 – Generate DAG Config]
        GenConfig["Generate dumper DAG config\nJSON for each xray file"]
        PrintConfig["Print DAG config to stdout"]
    end

    subgraph phase3 [Phase 3 – Trigger DAG（optional）]
        TriggerDecision{"--trigger flag set?"}
        AirflowAPI["Call Airflow REST API\nto trigger mapping__map_dumping DAG"]
        ManualTip["Print instructions for manual\ntrigger via xflow page"]
    end

    RTK --> Validate
    Params --> Validate
    Validate --> ParseDate
    ParseDate --> S3List
    S3List --> Upload
    Upload --> Verify
    Verify --> GenConfig
    GenConfig --> PrintConfig
    PrintConfig --> TriggerDecision
    TriggerDecision -->|Yes| AirflowAPI
    TriggerDecision -->|No| ManualTip
```

## S3 Directory Structure

```
s3://autox-sanjose-mapping/
  raw/
    new_map/
      {vehicle_id}/
        {date}/
          2025-08-06-14-52-27.xray    ← collected data (auto-uploaded)
          2025-08-06-14-52-27.txt     ← postprocessed RTK (Phase 1 uploads)
  sensor_rig/
    sensor_rig_pacifica-us-1x1-20240828-ecef.pb.txt
```

## Prerequisites

1. **AWS CLI** installed and configured:

   ```bash
   sudo apt install awscli
   aws configure
   ```

2. **S3 bucket access** for `s3://autox-sanjose-mapping`. Request permission from IT if needed.

3. **Python 3.9+** (uses `str.removesuffix`).

4. **Network access** (for `--trigger` mode only): must be able to reach Airflow at `http://10.212.1.6:32666`.

## Usage

```bash
python3 trigger_dumper.py --rtk_txt <path_to_txt> [options]
```

### Parameters

| Parameter                | Required | Default                                              | Description                                        |
|--------------------------|----------|------------------------------------------------------|----------------------------------------------------|
| `--rtk_txt`              | Yes      | —                                                    | Local postprocessed RTK `.txt` file (YYYYMMDD prefix) |
| `--vehicle_id`           | No       | `pacifica-us-1x1`                                    | Mapping vehicle identifier                         |
| `--bucket`               | No       | `autox-sanjose-mapping`                              | AWS S3 bucket name                                 |
| `--date`                 | No       | parsed from filename                                 | Override collection date (YYYYMMDD)                |
| `--region`               | No       | `sanjose`                                            | Region name                                        |
| `--num_parts`            | No       | `4`                                                  | Number of parallel dump parts                      |
| `--gpu_ids`              | No       | `0,1,2,3`                                            | Comma-separated GPU IDs                            |
| `--sensor_rig_filename`  | No       | `sensor_rig_pacifica-us-1x1-20240828-ecef.pb.txt`    | Sensor rig filename on S3                          |
| `--dry_run`              | No       | `false`                                              | Preview all actions without uploading or triggering |
| `--trigger`              | No       | `false`                                              | Automatically trigger the Airflow DAG via REST API |

## Examples

### Minimal usage (upload + print config)

```bash
python3 trigger_dumper.py \
  --rtk_txt /path/to/20250806-exported-rtk.txt
```

### Upload and auto-trigger Airflow DAG

```bash
python3 trigger_dumper.py \
  --rtk_txt /path/to/20250806-exported-rtk.txt \
  --trigger
```

### Manual date and vehicle override

```bash
python3 trigger_dumper.py \
  --rtk_txt /path/to/exported_rtk.txt \
  --vehicle_id pacifica-us-1x1 \
  --date 20250806
```

### Dry run (preview only)

```bash
python3 trigger_dumper.py \
  --rtk_txt /path/to/20250806-exported-rtk.txt \
  --trigger \
  --dry_run
```

## How It Works

### Phase 1 – Upload Postprocessed RTK to S3

Reuses functions from `upload_postprocessed_rtk_to_s3.py`:

1. **Validate file** — confirms the `--rtk_txt` file exists on disk.
2. **Parse date** — extracts the 8-digit date from the filename, or uses the `--date` override.
3. **List xray files** — runs `aws s3 ls` to discover `.xray` files on S3 for that date.
4. **Upload** — creates a renamed `.txt` copy for each xray file and uploads it to S3.
5. **Verify** — runs `aws s3 ls` on each uploaded file to confirm existence.

If any upload or verification fails, the script aborts with exit code 1 and does not proceed to Phase 2.

### Phase 2 – Generate Dumper DAG Config

Reuses `generate_dumper_dag_config()` from `generate_dumper_dag_config.py`:

1. Extracts `trip_id` (e.g., `2025-08-06-14-52-27`) and `date` (e.g., `20250806`) from each xray filename.
2. Calls `generate_dumper_dag_config()` to produce the full DAG config JSON.
3. Prints the generated config to stdout.

### Phase 3 – Trigger Airflow DAG (optional)

Only runs when `--trigger` is specified:

- Calls the Airflow REST API: `POST http://10.212.1.6:32666/api/v1/dags/mapping__map_dumping/dagRuns`
- Request body: `{"conf": <dag_config_json>}`
- Prints trigger result (success/failure).

When `--trigger` is not set, the script prints instructions to manually copy the config to the xflow page.

## Error Handling

| Scenario                              | Behavior                                              |
|---------------------------------------|-------------------------------------------------------|
| Local `.txt` file not found           | Prints error, exits with code 1                       |
| Filename does not start with YYYYMMDD | Prints error, exits with code 1 (use `--date` to override) |
| No xray files found on S3            | Prints error, exits with code 1                       |
| Upload or verification failure       | Prints summary, aborts remaining phases, exits code 1 |
| Airflow API call fails               | Prints HTTP error details, exits with code 1          |
| `--dry_run` mode                     | All actions are previewed, nothing is uploaded or triggered |
