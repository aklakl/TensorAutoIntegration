# Trigger Dumper 编排脚本

> **作者：** Ming Li \<mingli19850915@gmail.com\>
> **日期：** 2026-03-10

一键编排脚本，串联后处理 RTK 数据上传和 Dumper DAG 触发流程。将 `upload_postprocessed_rtk_to_s3.py` 和 `generate_dumper_dag_config.py` 两个独立脚本整合为一个完整的工作流。

## 架构图

```mermaid
flowchart TD
    subgraph input [输入]
        RTK["后处理 RTK .txt 文件\n（文件名以 YYYYMMDD 开头）"]
        Params["可选参数: vehicle_id, date,\nbucket, region, num_parts 等"]
    end

    subgraph phase1 [阶段 1 – 上传 RTK 到 S3]
        Validate["检查文件是否存在"]
        ParseDate["从文件名提取日期"]
        S3List["列出 S3 上该日期的 .xray 文件"]
        Upload["复制 .txt 重命名后上传到 S3"]
        Verify["验证上传成功"]
    end

    subgraph phase2 [阶段 2 – 生成 DAG Config]
        GenConfig["为每个 xray 文件\n生成 dumper DAG config JSON"]
        PrintConfig["打印 DAG config 到终端"]
    end

    subgraph phase3 [阶段 3 – 触发 DAG（可选）]
        TriggerDecision{"指定了 --trigger?"}
        AirflowAPI["调用 Airflow REST API\n触发 mapping__map_dumping DAG"]
        ManualTip["提示用户手动复制 config\n到 xflow 页面触发"]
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
    TriggerDecision -->|是| AirflowAPI
    TriggerDecision -->|否| ManualTip
```

## S3 目录结构

```
s3://autox-sanjose-mapping/
  raw/
    new_map/
      {vehicle_id}/
        {date}/
          2025-08-06-14-52-27.xray    ← 采集数据（自动上传）
          2025-08-06-14-52-27.txt     ← 后处理 RTK（阶段 1 上传）
  sensor_rig/
    sensor_rig_pacifica-us-1x1-20240828-ecef.pb.txt
```

## 前置条件

1. **AWS CLI** 已安装并配置：

   ```bash
   sudo apt install awscli
   aws configure
   ```

2. **S3 存储桶访问权限**：需要 `s3://autox-sanjose-mapping` 的读写权限。如无权限，请联系 IT 申请。

3. **Python 3.9+**（使用了 `str.removesuffix`）。

4. **网络访问**（仅 `--trigger` 模式）：需要能访问 Airflow 服务 `http://10.212.1.6:32666`。

## 使用方法

```bash
python3 trigger_dumper.py --rtk_txt <txt文件路径> [可选参数]
```

### 参数说明

| 参数                     | 是否必填 | 默认值                                              | 说明                                           |
|--------------------------|----------|------------------------------------------------------|------------------------------------------------|
| `--rtk_txt`              | 是       | —                                                    | 本地后处理 RTK `.txt` 文件路径（YYYYMMDD 开头）|
| `--vehicle_id`           | 否       | `pacifica-us-1x1`                                    | 建图车辆 ID                                    |
| `--bucket`               | 否       | `autox-sanjose-mapping`                              | AWS S3 存储桶名称                              |
| `--date`                 | 否       | 自动从文件名解析                                     | 手动覆盖采集日期（YYYYMMDD）                   |
| `--region`               | 否       | `sanjose`                                            | 区域名称                                       |
| `--num_parts`            | 否       | `4`                                                  | 数据分片数（并行 dump）                        |
| `--gpu_ids`              | 否       | `0,1,2,3`                                            | 逗号分隔的 GPU ID                              |
| `--sensor_rig_filename`  | 否       | `sensor_rig_pacifica-us-1x1-20240828-ecef.pb.txt`    | S3 上的 sensor rig 文件名                      |
| `--dry_run`              | 否       | `false`                                              | 仅预览操作，不实际上传或触发                   |
| `--trigger`              | 否       | `false`                                              | 自动通过 Airflow REST API 触发 DAG             |

## 示例

### 最简用法（上传 + 打印 config）

```bash
python3 trigger_dumper.py \
  --rtk_txt /path/to/20250806-exported-rtk.txt
```

### 上传并自动触发 Airflow DAG

```bash
python3 trigger_dumper.py \
  --rtk_txt /path/to/20250806-exported-rtk.txt \
  --trigger
```

### 手动指定日期和车辆 ID

```bash
python3 trigger_dumper.py \
  --rtk_txt /path/to/exported_rtk.txt \
  --vehicle_id pacifica-us-1x1 \
  --date 20250806
```

### 预览模式（dry run）

```bash
python3 trigger_dumper.py \
  --rtk_txt /path/to/20250806-exported-rtk.txt \
  --trigger \
  --dry_run
```

## 工作原理

### 阶段 1 – 上传后处理 RTK 到 S3

复用 `upload_postprocessed_rtk_to_s3.py` 中的函数：

1. **校验文件** — 确认 `--rtk_txt` 文件存在。
2. **解析日期** — 从文件名前 8 位提取采集日期，或使用 `--date` 手动值。
3. **列出 xray 文件** — 执行 `aws s3 ls` 列出 S3 上该日期的 `.xray` 文件。
4. **上传** — 为每个 xray 文件创建同名 `.txt` 副本并上传到 S3。
5. **验证** — 对每个已上传文件执行 `aws s3 ls` 确认存在。

若上传或验证有失败，脚本会中止并报错，不会继续到阶段 2。

### 阶段 2 – 生成 Dumper DAG Config

复用 `generate_dumper_dag_config.py` 中的 `generate_dumper_dag_config()` 函数：

1. 从每个 xray 文件名解析出 `trip_id`（如 `2025-08-06-14-52-27`）和 `date`（如 `20250806`）。
2. 调用 `generate_dumper_dag_config()` 生成完整的 DAG config JSON。
3. 将生成的 config 打印到终端。

### 阶段 3 – 触发 Airflow DAG（可选）

仅在指定 `--trigger` 参数时执行：

- 调用 Airflow REST API: `POST http://10.212.1.6:32666/api/v1/dags/mapping__map_dumping/dagRuns`
- 请求体: `{"conf": <dag_config_json>}`
- 打印触发结果（成功/失败）。

若未指定 `--trigger`，脚本会提示用户手动复制 config 到 xflow 页面触发。

## 错误处理

| 场景                                 | 行为                                                   |
|--------------------------------------|--------------------------------------------------------|
| 本地 `.txt` 文件不存在              | 打印错误信息，退出码 1                                |
| 文件名不以 YYYYMMDD 开头            | 打印错误信息，退出码 1（可用 `--date` 手动覆盖）      |
| S3 上未找到 xray 文件               | 打印错误信息，退出码 1                                |
| 上传或验证失败                       | 打印汇总报告，中止后续阶段，退出码 1                  |
| Airflow API 调用失败                 | 打印 HTTP 错误信息，退出码 1                          |
| `--dry_run` 模式                    | 所有操作仅预览，不执行上传或触发                       |
