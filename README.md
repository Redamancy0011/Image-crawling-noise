# 图片爬虫_噪点生成

用于构建图像识别测试集的轻量脚本项目。项目包含两个主要能力：

- 从 Wikimedia Commons 按关键词下载公开图片，保存到 `input_images/`。
- 基于输入图片生成带噪声、压缩痕迹、色偏、模糊和伪舌象干扰的 hard-negative 样本，保存到 `output_images/`。

该项目适合用于舌象识别、图像分类或目标检测等任务的鲁棒性测试数据准备。

## 项目结构

```text
.
├── download_open_images.py          # 从 Wikimedia Commons 下载公开图片
├── generate_tongue_noise_samples.py # 生成噪声/伪舌象干扰样本
├── input_images/                    # 原始输入图片目录
├── output_images/                   # 生成结果目录
├── requirements.txt                 # Python 依赖
├── README.md
└── README.en.md
```

## 环境要求

- Python 3.9 或更高版本
- `numpy`
- `opencv-python`

安装依赖：

```bash
python3 -m pip install -r requirements.txt
```

## 基本流程

1. 准备输入图片

可以手动把 `.jpg`、`.jpeg`、`.png`、`.bmp`、`.webp`、`.gif` 图片放入 `input_images/`，也可以使用下载脚本从 Wikimedia Commons 获取公开图片。

2. 下载公开图片

Wikimedia 请求需要带联系方式，建议使用邮箱或可访问 URL：

```bash
python3 download_open_images.py --query mouth --limit 100 --contact your-email@example.com
```

也可以传入多个关键词：

```bash
python3 download_open_images.py \
  --query mouth \
  --query tongue \
  --limit 200 \
  --per-page 20 \
  --delay 2 \
  --contact your-email@example.com
```

下载结果会写入 `input_images/`，并在同目录追加 `download_metadata.jsonl`，记录文件来源、原始链接、MIME 类型等元数据。

3. 生成噪声样本

```bash
python3 generate_tongue_noise_samples.py --count 10 --shuffle
```

默认会读取 `input_images/` 中的图片，并为每张输入图生成 10 张样本到 `output_images/`。输出文件名格式为：

```text
<source_stem>_tongue_noise_<sample_index>.jpg
```

## 生成脚本说明

`generate_tongue_noise_samples.py` 会随机组合多种扰动：

- 高斯噪声
- 椒盐噪声
- 紫红色偏
- 高斯模糊
- JPEG 压缩痕迹
- 对比度和饱和度变化
- 半透明伪舌体、舌苔和斑点干扰

常用参数：

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--input-dir` | `input_images` | 输入图片目录 |
| `--output-dir` | `output_images` | 输出图片目录 |
| `--count` | `10` | 每张输入图生成的样本数量 |
| `--seed` | 无 | 设置随机种子，便于复现结果 |
| `--shuffle` | 关闭 | 处理前打乱输入图片顺序 |
| `--max-images` | 无 | 只处理前 N 张输入图片 |
| `--overwrite` | 关闭 | 覆盖已经存在的输出文件 |
| `--workers` | CPU 核心数减 1 | 并行处理进程数 |
| `--max-side` | `1400` | 处理前将图片最长边缩放到该尺寸以内 |

示例：

```bash
python3 generate_tongue_noise_samples.py \
  --input-dir input_images \
  --output-dir output_images \
  --count 20 \
  --seed 2026 \
  --workers 4 \
  --max-side 1200 \
  --overwrite
```

## 下载脚本说明

`download_open_images.py` 使用 Wikimedia Commons API 搜索图片，并下载缩略图或原图。脚本会限制单文件大小、支持 429 限流重试，并通过 `--delay` 控制下载间隔。

常用参数：

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--query` | 必填 | 搜索关键词，可重复传入 |
| `--output-dir` | `input_images` | 图片保存目录 |
| `--limit` | `100` | 总保存图片数量 |
| `--per-page` | `20` | 每次 API 搜索返回数量 |
| `--width` | `1200` | 下载缩略图宽度 |
| `--delay` | `2.0` | 每次下载后的等待秒数 |
| `--timeout` | `20.0` | 网络请求超时时间 |
| `--max-mb` | `15.0` | 单张图片最大体积 |
| `--contact` | 必填 | 写入 User-Agent 的邮箱或 URL |
| `--retries` | `3` | HTTP 429 限流重试次数 |
| `--max-consecutive-failures` | `20` | 单个关键词连续失败到达该次数后停止 |

## 注意事项

- 下载脚本只负责收集公开托管图片，使用数据前请检查原始图片的授权和使用范围。
- 建议为 Wikimedia 请求设置真实 `--contact`，并保持合理 `--delay`，避免高频请求。
- 生成脚本默认跳过已存在的输出文件，如需重新生成请使用 `--overwrite`。
- 如果需要可复现的数据集，请固定 `--seed`，并确保输入文件名和样本索引不变。
- `input_images/` 和 `output_images/` 当前仅保留 `.gitkeep`，实际图片数据通常不建议直接提交到代码仓库。
