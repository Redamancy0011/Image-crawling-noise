#!/usr/bin/env python3
"""
Generate noisy hard-negative images for tongue-image recognition testing.

Put source images in input_images/, then run:
    python3 generate_tongue_noise_samples.py --count 10 --shuffle
"""

from __future__ import annotations

import argparse
import hashlib
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path


DEFAULT_INPUT_DIR = Path("input_images")
DEFAULT_OUTPUT_DIR = Path("output_images")
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".gif"}

cv2 = None
np = None


def ensure_image_libs() -> None:
    global cv2, np

    if cv2 is not None and np is not None:
        return

    try:
        import cv2 as imported_cv2
        import numpy as imported_np
    except ModuleNotFoundError:
        print("numpy and opencv-python are required. Install with: python3 -m pip install -r requirements.txt")
        sys.exit(1)

    cv2 = imported_cv2
    np = imported_np
    cv2.setNumThreads(1)


def clamp_uint8(image):
    return np.clip(image, 0, 255).astype(np.uint8)


def read_image(path: Path):
    data = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("OpenCV could not decode image")
    return image


def write_jpeg(path: Path, image, quality: int = 90) -> None:
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise ValueError("OpenCV could not encode JPEG")
    path.write_bytes(encoded.tobytes())


def resize_to_max_side(image, max_side: int):
    height, width = image.shape[:2]
    current_max = max(width, height)
    if current_max <= max_side:
        return image

    scale = max_side / current_max
    new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
    return cv2.resize(image, new_size, interpolation=cv2.INTER_AREA)


def add_gaussian_noise(image, rng, sigma: float):
    noise = rng.normal(0, sigma, image.shape).astype(np.float32)
    return clamp_uint8(image.astype(np.float32) + noise)


def add_salt_pepper_noise(image, rng, amount: float):
    out = image.copy()
    height, width = out.shape[:2]
    count = int(height * width * amount)
    if count <= 0:
        return out

    ys = rng.integers(0, height, size=count)
    xs = rng.integers(0, width, size=count)
    values = rng.choice(np.array([0, 255], dtype=np.uint8), size=count)
    out[ys, xs] = np.stack([values, values, values], axis=1)
    return out


def add_color_cast(image, alpha: float):
    cast = np.full_like(image, (130, 80, 185), dtype=np.uint8)
    return cv2.addWeighted(image, 1 - alpha, cast, alpha, 0)


def add_jpeg_artifacts(image, quality: int):
    ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        return image
    decoded = cv2.imdecode(encoded, cv2.IMREAD_COLOR)
    return decoded if decoded is not None else image


def add_tongue_like_artifact(image, rng, alpha: float):
    height, width = image.shape[:2]
    overlay = image.copy()

    cx = int(rng.integers(width // 3, max(width // 3 + 1, width * 2 // 3)))
    cy = int(rng.integers(height // 3, max(height // 3 + 1, height * 2 // 3)))
    rx = int(rng.integers(max(12, width // 8), max(13, width // 4)))
    ry = int(rng.integers(max(12, height // 8), max(13, height // 3)))
    angle = float(rng.uniform(-25, 25))

    tongue_color = (
        int(rng.integers(105, 166)),
        int(rng.integers(75, 126)),
        int(rng.integers(165, 221)),
    )
    coating_color = (
        int(rng.integers(195, 236)),
        int(rng.integers(190, 226)),
        int(rng.integers(215, 246)),
    )

    cv2.ellipse(overlay, (cx, cy), (rx, ry), angle, 0, 360, tongue_color, -1, lineType=cv2.LINE_AA)

    coating_rx = max(8, int(rx * float(rng.uniform(0.25, 0.45))))
    coating_ry = max(8, int(ry * float(rng.uniform(0.20, 0.40))))
    cv2.ellipse(
        overlay,
        (cx, cy),
        (coating_rx, coating_ry),
        angle,
        0,
        360,
        coating_color,
        -1,
        lineType=cv2.LINE_AA,
    )

    out = cv2.addWeighted(image, 1 - alpha, overlay, alpha, 0)

    dot_count = max(10, width * height // 6000)
    for _ in range(dot_count):
        dot_x = int(rng.integers(max(0, cx - rx), min(width, cx + rx + 1)))
        dot_y = int(rng.integers(max(0, cy - ry), min(height, cy + ry + 1)))
        radius = int(rng.integers(1, max(3, min(width, height) // 120 + 1)))
        opacity = float(rng.uniform(0.10, 0.35))
        speckle = out.copy()
        cv2.circle(speckle, (dot_x, dot_y), radius, (220, 215, 240), -1, lineType=cv2.LINE_AA)
        out = cv2.addWeighted(out, 1 - opacity, speckle, opacity, 0)

    return out


def adjust_contrast(image, factor: float):
    return clamp_uint8((image.astype(np.float32) - 127.5) * factor + 127.5)


def adjust_saturation(image, factor: float):
    hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * factor, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)


def perturb(image, rng, max_side: int):
    out = resize_to_max_side(image, max_side)

    if rng.random() < 0.75:
        out = add_gaussian_noise(out, rng, sigma=float(rng.uniform(8, 34)))
    if rng.random() < 0.45:
        out = add_salt_pepper_noise(out, rng, amount=float(rng.uniform(0.002, 0.018)))
    if rng.random() < 0.55:
        out = add_color_cast(out, alpha=float(rng.uniform(0.08, 0.24)))
    if rng.random() < 0.45:
        kernel = int(rng.choice(np.array([3, 5, 7])))
        out = cv2.GaussianBlur(out, (kernel, kernel), sigmaX=float(rng.uniform(0.3, 1.2)))
    if rng.random() < 0.65:
        out = add_tongue_like_artifact(out, rng, alpha=float(rng.uniform(0.18, 0.44)))
    if rng.random() < 0.45:
        out = adjust_contrast(out, factor=float(rng.uniform(0.75, 1.35)))
    if rng.random() < 0.45:
        out = adjust_saturation(out, factor=float(rng.uniform(0.75, 1.55)))
    if rng.random() < 0.60:
        out = add_jpeg_artifacts(out, quality=int(rng.integers(28, 73)))

    return out


def process_task(task: tuple[str, str, int, int]) -> tuple[bool, str]:
    source_path, output_path, seed, max_side = task
    ensure_image_libs()

    source = Path(source_path)
    output = Path(output_path)
    tmp_path = output.with_name(output.name + ".tmp")
    rng = np.random.default_rng(seed)

    try:
        image = read_image(source)
        sample = perturb(image, rng, max_side)
        write_jpeg(tmp_path, sample, quality=90)
        tmp_path.replace(output)
    except Exception as exc:
        if tmp_path.exists():
            tmp_path.unlink()
        return False, f"skip failed {source}: {exc}"

    return True, str(output)


def iter_images(input_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in input_dir.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )


def default_workers() -> int:
    cpu_count = os.cpu_count() or 1
    return max(1, cpu_count - 1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create noisy tongue-like hard negatives from images in input_images/."
    )
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--count", type=int, default=10, help="samples to generate per source image")
    parser.add_argument("--seed", type=int, default=None, help="set for reproducible output")
    parser.add_argument("--shuffle", action="store_true", help="shuffle input image order before generating")
    parser.add_argument("--max-images", type=int, help="only process the first N input images")
    parser.add_argument("--overwrite", action="store_true", help="overwrite output files that already exist")
    parser.add_argument("--workers", type=int, default=default_workers(), help="parallel worker processes")
    parser.add_argument("--max-side", type=int, default=1400, help="resize source image max side before processing")
    return parser.parse_args()


def make_seed(base_seed: int | None, source: Path, sample_index: int) -> int:
    if base_seed is None:
        return random.SystemRandom().randrange(0, 2**32)

    digest = hashlib.sha1(f"{base_seed}:{source.name}:{sample_index}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def main() -> None:
    args = parse_args()
    if args.seed is not None:
        random.seed(args.seed)

    ensure_image_libs()

    args.input_dir.mkdir(parents=True, exist_ok=True)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    sources = iter_images(args.input_dir)
    if args.shuffle:
        random.shuffle(sources)
    if args.max_images is not None:
        sources = sources[: args.max_images]

    if not sources:
        print(f"No images found in {args.input_dir}. Add jpg/png/webp files and run again.")
        return

    total = len(sources) * args.count
    generated = 0
    skipped_existing = 0
    skipped_failed = 0
    tasks: list[tuple[str, str, int, int]] = []

    print(
        f"processing {len(sources)} source image(s), "
        f"{args.count} sample(s) each, workers={args.workers}, max_side={args.max_side}"
    )

    for sample_index in range(args.count):
        for source in sources:
            output_path = args.output_dir / f"{source.stem}_tongue_noise_{sample_index:03d}.jpg"
            if output_path.exists() and not args.overwrite:
                skipped_existing += 1
                continue
            seed = make_seed(args.seed, source, sample_index)
            tasks.append((str(source), str(output_path), seed, args.max_side))

    if skipped_existing:
        print(f"skip existing: {skipped_existing}")
    if not tasks:
        print(
            "summary: "
            f"generated=0, "
            f"skipped_existing={skipped_existing}, "
            "skipped_failed=0"
        )
        return

    with ProcessPoolExecutor(max_workers=max(1, args.workers)) as executor:
        futures = [executor.submit(process_task, task) for task in tasks]
        for done, future in enumerate(as_completed(futures), start=1):
            ok, message = future.result()
            if ok:
                generated += 1
            else:
                skipped_failed += 1
            print(f"[{done}/{len(tasks)}] {message}")

    print(
        "summary: "
        f"generated={generated}, "
        f"skipped_existing={skipped_existing}, "
        f"skipped_failed={skipped_failed}"
    )


if __name__ == "__main__":
    main()
