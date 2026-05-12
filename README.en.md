# Image Crawler and Noise Sample Generator

A lightweight Python project for preparing image-recognition test data. It provides two main tools:

- Download openly hosted images from Wikimedia Commons into `input_images/`.
- Generate noisy hard-negative samples with noise, compression artifacts, color cast, blur, and tongue-like overlays into `output_images/`.

The project is useful for robustness testing in tongue-image recognition, image classification, object detection, or similar computer-vision workflows.

## Project Structure

```text
.
├── download_open_images.py          # Download public images from Wikimedia Commons
├── generate_tongue_noise_samples.py # Generate noisy tongue-like hard-negative samples
├── input_images/                    # Source image directory
├── output_images/                   # Generated image directory
├── requirements.txt                 # Python dependencies
├── README.md
└── README.en.md
```

## Requirements

- Python 3.9 or later
- `numpy`
- `opencv-python`

Install dependencies:

```bash
python3 -m pip install -r requirements.txt
```

## Basic Workflow

1. Prepare source images

Put `.jpg`, `.jpeg`, `.png`, `.bmp`, `.webp`, or `.gif` files into `input_images/`. You can also use the downloader script to collect public images from Wikimedia Commons.

2. Download public images

Wikimedia requests should include a contact email or URL:

```bash
python3 download_open_images.py --query mouth --limit 100 --contact your-email@example.com
```

You can pass multiple search keywords:

```bash
python3 download_open_images.py \
  --query mouth \
  --query tongue \
  --limit 200 \
  --per-page 20 \
  --delay 2 \
  --contact your-email@example.com
```

Downloaded files are saved into `input_images/`. The script also appends source metadata to `input_images/download_metadata.jsonl`, including the source URL, original URL, title, MIME type, and related fields.

3. Generate noisy samples

```bash
python3 generate_tongue_noise_samples.py --count 10 --shuffle
```

By default, the generator reads images from `input_images/` and creates 10 samples per source image in `output_images/`. Output filenames use this format:

```text
<source_stem>_tongue_noise_<sample_index>.jpg
```

## Generator Details

`generate_tongue_noise_samples.py` randomly combines several perturbations:

- Gaussian noise
- Salt-and-pepper noise
- Purple/red color cast
- Gaussian blur
- JPEG compression artifacts
- Contrast and saturation changes
- Semi-transparent tongue-like body, coating, and speckle overlays

Common options:

| Option | Default | Description |
| --- | --- | --- |
| `--input-dir` | `input_images` | Source image directory |
| `--output-dir` | `output_images` | Output image directory |
| `--count` | `10` | Number of samples to generate per source image |
| `--seed` | None | Set a seed for reproducible output |
| `--shuffle` | Off | Shuffle input image order before processing |
| `--max-images` | None | Only process the first N input images |
| `--overwrite` | Off | Overwrite existing output files |
| `--workers` | CPU count minus 1 | Parallel worker processes |
| `--max-side` | `1400` | Resize the longest side before processing |

Example:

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

## Downloader Details

`download_open_images.py` searches Wikimedia Commons through its API and downloads thumbnails or original files. It limits the maximum file size, retries HTTP 429 rate-limit responses, and uses `--delay` to avoid overly frequent requests.

Common options:

| Option | Default | Description |
| --- | --- | --- |
| `--query` | Required | Search keyword, can be passed multiple times |
| `--output-dir` | `input_images` | Directory to save downloaded images |
| `--limit` | `100` | Total number of images to save |
| `--per-page` | `20` | API page size |
| `--width` | `1200` | Thumbnail width to request |
| `--delay` | `2.0` | Seconds to wait after each download |
| `--timeout` | `20.0` | Request timeout in seconds |
| `--max-mb` | `15.0` | Maximum size per image |
| `--contact` | Required | Email or URL included in the User-Agent |
| `--retries` | `3` | Retries for HTTP 429 responses |
| `--max-consecutive-failures` | `20` | Stop one query after this many consecutive failures |

## Notes

- The downloader only collects openly hosted images. Check the original license and usage terms before using the data.
- Use a real `--contact` value for Wikimedia requests and keep a reasonable `--delay`.
- The generator skips existing output files by default. Use `--overwrite` to regenerate them.
- For reproducible datasets, set `--seed` and keep source filenames and sample indexes unchanged.
- `input_images/` and `output_images/` currently keep only `.gitkeep` files. Large generated datasets are usually better kept outside the Git repository.
