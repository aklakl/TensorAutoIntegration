# Upload Postprocessed RTK Data to S3

> **Author:** Ming Li \<mingli19850915@gmail.com\>
> **Date:** 2026-03-10

Automated tool for uploading postprocessed RTK position data to AWS S3, matching it against all xray files collected on the same date.

## Architecture

```mermaid
flowchart TD
    subgraph input [Input]
        RTK["Postprocessed RTK .txt file\n(filename starts with YYYYMMDD)"]
        Params["Optional: vehicle_id, date, bucket"]
    end

    subgraph step1 [Step 1 – Validate & Parse]
        Validate["Check file exists"]
        ParseDate["Extract date from\nfilename first 8 digits"]
    end

    subgraph step2 [Step 2 – Discover Xray Files]
        S3List["aws s3 ls\ns3://bucket/raw/new_map/vehicle_id/date/"]
        Filter["Filter .xray files"]
    end

    subgraph step3 [Step 3 – Upload]
        Loop["For each .xray file"]
        Copy["Copy .txt to temp dir\nrename to match xray"]
        Upload["aws s3 cp → S3"]
    end

    subgraph step4 [Step 4 – Verify]
        Verify["aws s3 ls each uploaded .txt"]
    end

    subgraph step5 [Step 5 – Display Listing]
        Listing["aws s3 ls … | grep .txt/.xray\nVisual confirmation"]
    end

    subgraph step6 [Step 6 – Summary]
        Report["Print summary report"]
    end

    RTK --> Validate
    Params --> Validate
    Validate --> ParseDate
    ParseDate --> S3List
    S3List --> Filter
    Filter --> Loop
    Loop --> Copy
    Copy --> Upload
    Upload --> Loop
    Upload --> Verify
    Verify --> Listing
    Listing --> Report
```

## S3 Directory Structure

```
s3://autox-sanjose-mapping/
  raw/
    new_map/
      {vehicle_id}/
        {date}/
          2025-08-06-14-45-59.xray    ← collected data (auto-uploaded)
          2025-08-06-14-45-59.txt     ← postprocessed RTK (this tool uploads)
          2025-08-06-14-52-27.xray
          2025-08-06-14-52-27.txt
```

## Prerequisites

1. **AWS CLI** installed and configured:

   ```bash
   sudo apt install awscli
   aws configure
   ```

2. **S3 bucket access** for `s3://autox-sanjose-mapping`. Request permission from IT if you don't have it.

3. **Python 3.9+** (uses `str.removesuffix`).

## Usage

```bash
python3 upload_postprocessed_rtk_to_s3.py --rtk_txt <path_to_txt> [options]
```

### Parameters

| Parameter      | Required | Default                  | Description                                                                 |
|----------------|----------|--------------------------|-----------------------------------------------------------------------------|
| `--rtk_txt`    | Yes      | —                        | Path to the local postprocessed RTK `.txt` file (filename starts with YYYYMMDD) |
| `--vehicle_id` | No       | `pacifica-us-1x1`       | Mapping vehicle identifier                                                  |
| `--date`       | No       | parsed from filename     | Override collection date (YYYYMMDD)                                         |
| `--bucket`     | No       | `autox-sanjose-mapping`  | AWS S3 bucket name                                                          |
| `--dry_run`    | No       | `false`                  | Preview actions without uploading                                           |

## Examples

### Minimal usage (date auto-parsed from filename)

```bash
python3 upload_postprocessed_rtk_to_s3.py \
  --rtk_txt /path/to/20260302XXX-XXXXXX-XXX.txt
```

### With explicit vehicle and date override

```bash
python3 upload_postprocessed_rtk_to_s3.py \
  --rtk_txt /path/to/exported_rtk.txt \
  --vehicle_id pacifica-us-1x1 \
  --date 20260302
```

### Dry run (preview only)

```bash
python3 upload_postprocessed_rtk_to_s3.py \
  --rtk_txt /path/to/20260302XXX-XXXXXX-XXX.txt \
  --dry_run
```

## How It Works

### Step 1 – Validate local file & parse date

- Confirms the `--rtk_txt` file exists on disk.
- Extracts the first 8 characters of the filename as the collection date (regex `^\d{8}`).
- Validates the date with `datetime.strptime(date_str, '%Y%m%d')`.
- If `--date` is provided, it takes precedence over the parsed value.

### Step 2 – List xray files on S3

- Runs `aws s3 ls s3://{bucket}/raw/new_map/{vehicle_id}/{date}/`.
- Filters results to only `.xray` files.
- Exits with an error if no xray files are found.

### Step 3 – Copy, rename, and upload

- For each xray file (e.g., `2025-08-06-14-45-59.xray`):
  1. Copies the original `.txt` to a temporary directory, renaming it to `2025-08-06-14-45-59.txt`.
  2. Uploads the renamed file to the same S3 directory via `aws s3 cp`.
- The original file is never modified. All copies live in a `tempfile.TemporaryDirectory` that is automatically cleaned up.

### Step 4 – Verify uploads

- For each uploaded `.txt`, runs `aws s3 ls` to confirm it exists on S3.
- Marks each file as verified or missing.

### Step 5 – Display S3 listing

- Lists all `.txt` and `.xray` files in the S3 date directory for visual confirmation.
- Equivalent to: `aws s3 ls s3://{bucket}/raw/new_map/{vehicle_id}/{date}/ | grep -E '\.(txt|xray)$'`
- Displays each matching file with its S3 metadata (date, size, name) and total count.
- Skipped in `--dry_run` mode.

### Step 6 – Summary

- Prints a summary:
  - Total xray files found
  - Upload successes / failures
  - Verification passes / misses
- Exits with code 1 if any upload failed or verification is missing.

## Error Handling

| Scenario                              | Behavior                                              |
|---------------------------------------|-------------------------------------------------------|
| Local `.txt` file not found           | Prints error, exits with code 1                       |
| Filename does not start with YYYYMMDD | Prints error, exits with code 1 (use `--date` to override) |
| No xray files found on S3            | Prints error, exits with code 1                       |
| `aws s3 cp` upload fails             | Records failure, continues with next xray, exits 1 at end |
| Verification detects missing file    | Reports in summary, exits with code 1                 |
| `--dry_run` mode                     | All actions are previewed, nothing is uploaded         |
