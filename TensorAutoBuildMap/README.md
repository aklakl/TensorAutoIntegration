# TensorAutoBuildMap

> **Author:** Ming Li \<mingli19850915@gmail.com\>
> **Date:** 2026-03-10

Automation tools for the Tensor US map building pipeline. https://wiki.tensor.clu/doc/how-to-build-map-in-us-inODr14bjs

## Tools

| Script | Description |
|--------|-------------|
| `upload_postprocessed_rtk_to_s3.py` | Upload postprocessed RTK data to AWS S3, auto-matching all xray files for the same collection date |
| `generate_dumper_dag_config.py` | Generate dumper DAG config JSON for a given xray file |
| `trigger_dumper.py` | Orchestration script: upload RTK to S3, generate DAG config, and optionally trigger the Airflow DAG |

## Documentation

### upload_postprocessed_rtk_to_s3
- [Technical Document (English)](docs/UPLOAD_POSTPROCESSED_RTK_TO_S3_DOC_EN.md)
- [技术文档（中文）](docs/UPLOAD_POSTPROCESSED_RTK_TO_S3_DOC_CN.md)

### trigger_dumper
- [Technical Document (English)](docs/TRIGGER_DUMPER_DOC_EN.md)
- [技术文档（中文）](docs/TRIGGER_DUMPER_DOC_CN.md)

## Quick Start

Upload RTK and print dumper DAG config:

```bash
python3 trigger_dumper.py --rtk_txt /path/to/20250806-exported-rtk.txt
```

Upload RTK and auto-trigger the Airflow DAG:

```bash
python3 trigger_dumper.py --rtk_txt /path/to/20250806-exported-rtk.txt --trigger
```

See the technical documents above for full usage details, architecture diagrams, and parameter references.

## Tests

```bash
python3 -m unittest discover -s test -t . -v
```

## Temp for Ming

```bash
python3 upload_postprocessed_rtk_to_s3.py --rtk_txt /home/mingli/game_engine_map/20260303/20260303_PAC1-Northside-North-Whisman.txt   



python3 upload_postprocessed_rtk_to_s3.py --rtk_txt /home/mingli/game_engine_map/20260304/20260304-pac19-Rex-Manor.txt  --vehicle_id pacifica-us-19x1 --dry_run




```