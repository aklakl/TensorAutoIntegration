# 上传后处理 RTK 数据到 S3

> **作者：** Ming Li \<mingli19850915@gmail.com\>
> **日期：** 2026-03-10

自动化工具，用于将后处理的 RTK 位姿数据上传至 AWS S3，并自动匹配同一采集日期下的所有 xray 文件。

## 架构图

```mermaid
flowchart TD
    subgraph input [输入]
        RTK["后处理 RTK .txt 文件\n（文件名以 YYYYMMDD 开头）"]
        Params["可选参数: vehicle_id, date, bucket"]
    end

    subgraph step1 [步骤 1 – 校验与解析]
        Validate["检查文件是否存在"]
        ParseDate["从文件名前 8 位\n提取日期"]
    end

    subgraph step2 [步骤 2 – 发现 Xray 文件]
        S3List["aws s3 ls\ns3://bucket/raw/new_map/vehicle_id/date/"]
        Filter["过滤 .xray 文件"]
    end

    subgraph step3 [步骤 3 – 上传]
        Loop["遍历每个 .xray 文件"]
        Copy["复制 .txt 到临时目录\n重命名为 xray 同名"]
        Upload["aws s3 cp → S3"]
    end

    subgraph step4 [步骤 4 – 验证]
        Verify["aws s3 ls 检查每个已上传的 .txt"]
    end

    subgraph step5 [步骤 5 – 显示列表]
        Listing["aws s3 ls … | grep .txt/.xray\n可视化确认"]
    end

    subgraph step6 [步骤 6 – 汇总]
        Report["输出汇总报告"]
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

## S3 目录结构

```
s3://autox-sanjose-mapping/
  raw/
    new_map/
      {vehicle_id}/
        {date}/
          2025-08-06-14-45-59.xray    ← 采集数据（自动上传）
          2025-08-06-14-45-59.txt     ← 后处理 RTK（本工具上传）
          2025-08-06-14-52-27.xray
          2025-08-06-14-52-27.txt
```

## 前置条件

1. **AWS CLI** 已安装并配置：

   ```bash
   sudo apt install awscli
   aws configure
   ```

2. **S3 存储桶访问权限**：需要 `s3://autox-sanjose-mapping` 的读写权限。如无权限，请联系 IT 申请。

3. **Python 3.9+**（使用了 `str.removesuffix`）。

## 使用方法

```bash
python3 upload_postprocessed_rtk_to_s3.py --rtk_txt <txt文件路径> [可选参数]
```

### 参数说明

| 参数           | 是否必填 | 默认值                   | 说明                                                         |
|----------------|----------|--------------------------|--------------------------------------------------------------|
| `--rtk_txt`    | 是       | —                        | 本地后处理 RTK `.txt` 文件路径（文件名需以 YYYYMMDD 开头）  |
| `--vehicle_id` | 否       | `pacifica-us-1x1`       | 建图车辆 ID                                                  |
| `--date`       | 否       | 自动从文件名解析         | 手动覆盖采集日期（YYYYMMDD 格式）                            |
| `--bucket`     | 否       | `autox-sanjose-mapping`  | AWS S3 存储桶名称                                            |
| `--dry_run`    | 否       | `false`                  | 仅预览操作，不实际上传                                       |

## 示例

### 最简用法（日期从文件名自动解析）

```bash
python3 upload_postprocessed_rtk_to_s3.py \
  --rtk_txt /path/to/20260302XXX-XXXXXX-XXX.txt
```

### 指定车辆 ID 和手动覆盖日期

```bash
python3 upload_postprocessed_rtk_to_s3.py \
  --rtk_txt /path/to/exported_rtk.txt \
  --vehicle_id pacifica-us-1x1 \
  --date 20260302
```

### 预览模式（dry run）

```bash
python3 upload_postprocessed_rtk_to_s3.py \
  --rtk_txt /path/to/20260302XXX-XXXXXX-XXX.txt \
  --dry_run
```

## 工作原理

### 步骤 1 – 校验本地文件并解析日期

- 确认 `--rtk_txt` 文件存在。
- 提取文件名的前 8 位作为采集日期（正则 `^\d{8}`）。
- 使用 `datetime.strptime(date_str, '%Y%m%d')` 校验日期合法性。
- 若通过 `--date` 手动指定了日期，则优先使用手动值。

### 步骤 2 – 列出 S3 上的 xray 文件

- 执行 `aws s3 ls s3://{bucket}/raw/new_map/{vehicle_id}/{date}/`。
- 过滤结果，仅保留 `.xray` 文件。
- 若未找到任何 xray 文件，报错退出。

### 步骤 3 – 复制、重命名并上传

- 遍历每个 xray 文件（例如 `2025-08-06-14-45-59.xray`）：
  1. 将原始 `.txt` 文件复制到临时目录，重命名为 `2025-08-06-14-45-59.txt`。
  2. 通过 `aws s3 cp` 上传至 S3 对应目录。
- 原始文件不会被修改。所有副本存放于 `tempfile.TemporaryDirectory`，程序结束后自动清理。

### 步骤 4 – 验证上传

- 对每个已上传的 `.txt`，执行 `aws s3 ls` 确认其在 S3 上存在。
- 标记每个文件为已验证或缺失。

### 步骤 5 – 显示 S3 文件列表

- 列出 S3 日期目录下所有 `.txt` 和 `.xray` 文件，方便用户肉眼确认。
- 等效命令：`aws s3 ls s3://{bucket}/raw/new_map/{vehicle_id}/{date}/ | grep -E '\.(txt|xray)$'`
- 显示每个匹配文件的 S3 元数据（日期、大小、文件名）及文件总数。
- `--dry_run` 模式下跳过此步骤。

### 步骤 6 – 汇总

- 输出汇总信息：
  - 找到的 xray 文件总数
  - 上传成功 / 失败数
  - 验证通过 / 缺失数
- 若有任何上传失败或验证缺失，程序退出码为 1。

## 错误处理

| 场景                                 | 行为                                                   |
|--------------------------------------|--------------------------------------------------------|
| 本地 `.txt` 文件不存在              | 打印错误信息，退出码 1                                |
| 文件名不以 YYYYMMDD 开头            | 打印错误信息，退出码 1（可用 `--date` 手动覆盖）      |
| S3 上未找到 xray 文件               | 打印错误信息，退出码 1                                |
| `aws s3 cp` 上传失败                | 记录失败，继续处理下一个 xray，最终退出码 1           |
| 验证发现文件缺失                     | 汇总报告中标注，退出码 1                              |
| `--dry_run` 模式                    | 仅展示预览，不执行任何上传操作                         |
