# TensorAutoBuildMap

> **Author:** Ming Li \<mingli19850915@gmail.com\>
> **Date:** 2026-03-10

Automation tools for the Tensor US map building pipeline. https://wiki.tensor.clu/doc/how-to-build-map-in-us-inODr14bjs

## Tools

| Script | Description |
|--------|-------------|
| `upload_postprocessed_rtk_to_s3.py` | Upload postprocessed RTK data to AWS S3, auto-matching all xray files for the same collection date |

## Documentation

- [Technical Document (English)](docs/TECHNICAL_DOC_EN.md)
- [技术文档（中文）](docs/TECHNICAL_DOC_CN.md)

## Quick Start

```bash
python3 upload_postprocessed_rtk_to_s3.py --rtk_txt /path/to/20260302XXX-XXXXXX-XXX.txt
```

See the technical documents above for full usage details, architecture diagrams, and parameter references.

## Tests

```bash
python3 -m unittest test_upload_postprocessed_rtk_to_s3 -v
```

## Temp for Ming

```bash
python3 upload_postprocessed_rtk_to_s3.py --rtk_txt /path/to/20260302XXX-XXXXXX-XXX.txt


```