#!/usr/bin/env python3
"""
Download openly hosted images from Wikimedia Commons into input_images/.

Examples:
    python3 download_open_images.py --query landscape --limit 100
    python3 download_open_images.py --query landscape --query food --limit 200
"""

# 启动命令：python3 download_open_images.py --query mouth --limit 300 --contact 949700303@qq.com --delay 3 --per-page 10 

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import mimetypes
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


API_URL = "https://commons.wikimedia.org/w/api.php"
DEFAULT_OUTPUT_DIR = Path("input_images")
DEFAULT_USER_AGENT = "zaodian-image-test-collector/1.0"
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tif", ".tiff"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Download public test images into input_images/.")
    parser.add_argument(
        "--query",
        action="append",
        required=True,
        help="search keyword, can be passed multiple times",
    )
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--limit", type=int, default=100, help="total images to save")
    parser.add_argument("--per-page", type=int, default=20, help="API page size")
    parser.add_argument("--width", type=int, default=1200, help="download thumbnail width")
    parser.add_argument("--delay", type=float, default=2.0, help="seconds to wait between downloads")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--max-mb", type=float, default=15.0)
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    parser.add_argument(
        "--contact",
        help="email or URL to include in User-Agent, recommended by Wikimedia policy",
    )
    parser.add_argument("--retries", type=int, default=3, help="retries for HTTP 429 responses")
    parser.add_argument(
        "--max-consecutive-failures",
        type=int,
        default=20,
        help="stop a query after this many consecutive download failures",
    )
    return parser.parse_args()


def build_user_agent(user_agent: str, contact: str | None) -> str:
    if contact:
        return f"{user_agent} ({contact}) Python-urllib/3"
    return f"{user_agent} (local test data collection; add --contact) Python-urllib/3"


def open_with_retry(
    request: urllib.request.Request,
    timeout: float,
    retries: int,
) -> urllib.response.addinfourl:
    for attempt in range(retries + 1):
        try:
            return urllib.request.urlopen(request, timeout=timeout)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt >= retries:
                raise

            retry_after = exc.headers.get("Retry-After")
            if retry_after and retry_after.isdigit():
                wait_seconds = int(retry_after)
            else:
                wait_seconds = 30 * (attempt + 1)

            print(f"rate limited, waiting {wait_seconds}s before retrying: {request.full_url}")
            time.sleep(wait_seconds)

    raise RuntimeError("unreachable retry state")


def request_json(url: str, user_agent: str, timeout: float, retries: int) -> dict:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Api-User-Agent": user_agent,
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        },
    )
    with open_with_retry(request, timeout, retries) as response:
        data = response.read()
        if response.headers.get("Content-Encoding", "").lower() == "gzip":
            data = gzip.decompress(data)
        return json.loads(data.decode("utf-8"))


def request_bytes(
    url: str,
    user_agent: str,
    timeout: float,
    max_bytes: int,
    retries: int,
) -> tuple[bytes, str]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": user_agent,
            "Api-User-Agent": user_agent,
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        },
    )
    with open_with_retry(request, timeout, retries) as response:
        content_type = response.headers.get("Content-Type", "")
        content_length = response.headers.get("Content-Length")
        if content_length and int(content_length) > max_bytes:
            raise ValueError("image is larger than --max-mb")

        data = response.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("image is larger than --max-mb")

    return data, content_type


def commons_search_url(query: str, per_page: int, width: int, offset: int) -> str:
    params = {
        "action": "query",
        "format": "json",
        "generator": "search",
        "gsrnamespace": "6",
        "gsrsearch": query,
        "gsrlimit": str(per_page),
        "gsroffset": str(offset),
        "prop": "imageinfo",
        "iiprop": "url|mime|size",
        "iiurlwidth": str(width),
    }
    return API_URL + "?" + urllib.parse.urlencode(params)


def strip_tracking_query(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.netloc != "upload.wikimedia.org":
        return url
    return urllib.parse.urlunparse(parsed._replace(query="", fragment=""))


def extension_from_url(url: str, content_type: str) -> str:
    content_ext = mimetypes.guess_extension(content_type.split(";", 1)[0].strip())
    if content_ext == ".jpe":
        return ".jpg"
    if content_ext in IMAGE_EXTENSIONS:
        return content_ext

    url_ext = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if url_ext in IMAGE_EXTENSIONS:
        return url_ext

    return ".jpg"


def iter_commons_images(
    query: str,
    per_page: int,
    width: int,
    user_agent: str,
    timeout: float,
    retries: int,
):
    offset = 0
    while True:
        data = request_json(commons_search_url(query, per_page, width, offset), user_agent, timeout, retries)
        pages = data.get("query", {}).get("pages", {})
        if not pages:
            return

        for page in pages.values():
            imageinfo = page.get("imageinfo") or []
            if not imageinfo:
                continue
            info = imageinfo[0]
            url = info.get("thumburl") or info.get("url")
            original_url = info.get("url")
            mime = info.get("mime", "")
            if url and mime.startswith("image/"):
                yield {
                    "query": query,
                    "title": page.get("title"),
                    "url": strip_tracking_query(url),
                    "original_url": strip_tracking_query(original_url) if original_url else None,
                    "descriptionurl": info.get("descriptionurl"),
                    "mime": mime,
                    "source_size": info.get("size"),
                }

        offset += per_page
        if "continue" not in data:
            return


def safe_slug(value: str) -> str:
    keep = []
    for char in value.lower():
        keep.append(char if char.isalnum() else "_")
    return "_".join(part for part in "".join(keep).split("_") if part)[:60] or "image"


def save_metadata(output_dir: Path, record: dict) -> None:
    metadata_path = output_dir / "download_metadata.jsonl"
    with metadata_path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    max_bytes = int(args.max_mb * 1024 * 1024)

    if not args.contact:
        print("error: --contact is required for Wikimedia requests. Use an email or URL, for example:")
        print("  python3 download_open_images.py --query landscape --limit 100 --contact your-email@example.com")
        return

    user_agent = build_user_agent(args.user_agent, args.contact)

    saved = 0
    seen_urls: set[str] = set()

    for query in args.query:
        if saved >= args.limit:
            break

        print(f"search: {query}")
        consecutive_failures = 0
        for item in iter_commons_images(query, args.per_page, args.width, user_agent, args.timeout, args.retries):
            if saved >= args.limit:
                break
            if consecutive_failures >= args.max_consecutive_failures:
                print(f"stop query after {consecutive_failures} consecutive failures: {query}")
                break

            image_url = item["url"]
            if image_url in seen_urls:
                continue
            seen_urls.add(image_url)

            fallback_url = item.get("original_url")
            try:
                data, content_type = request_bytes(image_url, user_agent, args.timeout, max_bytes, args.retries)
            except Exception as exc:
                if fallback_url and fallback_url != image_url and fallback_url not in seen_urls:
                    seen_urls.add(fallback_url)
                    try:
                        data, content_type = request_bytes(fallback_url, user_agent, args.timeout, max_bytes, args.retries)
                        image_url = fallback_url
                    except Exception as fallback_exc:
                        consecutive_failures += 1
                        print(f"failed: {image_url} ({exc}); fallback failed: {fallback_url} ({fallback_exc})")
                        continue
                else:
                    consecutive_failures += 1
                    print(f"failed: {image_url} ({exc})")
                    continue

            digest = hashlib.sha1(data).hexdigest()[:12]
            ext = extension_from_url(image_url, content_type)
            filename = f"{saved + 1:04d}_commons_{safe_slug(query)}_{digest}{ext}"
            output_path = args.output_dir / filename
            output_path.write_bytes(data)

            saved += 1
            record = {
                "file": str(output_path),
                **item,
            }
            save_metadata(args.output_dir, record)
            print(output_path)
            consecutive_failures = 0
            time.sleep(args.delay)

    print(f"saved {saved} image(s) to {args.output_dir}")


if __name__ == "__main__":
    main()
