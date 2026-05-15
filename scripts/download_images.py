#!/usr/bin/env python3
"""
B站图片批量下载脚本

用法:
    python3 download_images.py --urls "url1,url2,..." --output-dir ./images --prefix 001
    python3 download_images.py --url-file urls.txt --output-dir ./images --prefix 001

功能:
    - 批量下载B站图片到指定目录
    - 自动清理缩略图参数（@后缀），下载原图
    - 自动补全 https: 协议头
    - 去重（同一张图片的原图和缩略图只保留一个）
    - 输出 JSON 格式的 URL→本地路径映射

输出:
    在 stdout 输出 JSON 映射:
    {
        "https://i0.hdslb.com/bfs/article/xxx.png": "images/001_img_01.png",
        ...
    }
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.request
import urllib.error
from pathlib import Path


def clean_image_url(url: str) -> str:
    """清理B站图片URL，去除缩略图参数，获取原图"""
    url = url.strip()
    # 补全协议头
    if url.startswith("//"):
        url = "https:" + url
    elif not url.startswith("http"):
        url = "https://" + url
    # 去除 @ 后面的缩略参数 (如 @1192w.webp, @264w_264h_1e_1c.avif)
    url = re.sub(r"@[\w_.]+$", "", url)
    return url


def get_extension(url: str) -> str:
    """从URL中提取文件扩展名"""
    path = url.split("?")[0].split("#")[0]
    ext = os.path.splitext(path)[1].lower()
    if ext in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".bmp", ".svg"):
        return ext
    return ".jpg"  # 默认


def deduplicate_urls(urls: list[str]) -> list[str]:
    """去重：同一张图片可能有原图和缩略图两个URL"""
    seen_bases = {}
    result = []
    for url in urls:
        cleaned = clean_image_url(url)
        # 提取基础路径（去掉扩展名后的hash部分作为key）
        base = re.sub(r"\.\w+$", "", cleaned)
        if base not in seen_bases:
            seen_bases[base] = cleaned
            result.append(cleaned)
    return result


def download_image(url: str, save_path: str, retries: int = 3) -> bool:
    """下载单张图片，带重试"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Referer": "https://www.bilibili.com/",
    }
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
                os.makedirs(os.path.dirname(save_path), exist_ok=True)
                with open(save_path, "wb") as f:
                    f.write(data)
                return True
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            if attempt < retries - 1:
                time.sleep(1)
                continue
            print(f"  Failed to download {url}: {e}", file=sys.stderr)
            return False
    return False


def main():
    parser = argparse.ArgumentParser(description="B站图片批量下载")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--urls", help="逗号分隔的图片URL列表")
    group.add_argument("--url-file", help="包含图片URL的文件（每行一个）")
    parser.add_argument("--output-dir", required=True, help="图片保存目录")
    parser.add_argument("--prefix", default="000", help="文件名前缀（如 001）")
    parser.add_argument("--delay", type=float, default=0.3, help="下载间隔（秒）")
    args = parser.parse_args()

    # 解析URL列表
    if args.urls:
        raw_urls = [u.strip() for u in args.urls.split(",") if u.strip()]
    else:
        with open(args.url_file, "r") as f:
            raw_urls = [line.strip() for line in f if line.strip()]

    if not raw_urls:
        print(json.dumps({}))
        return

    # 清理和去重
    cleaned_urls = deduplicate_urls(raw_urls)
    print(f"Found {len(raw_urls)} URLs, {len(cleaned_urls)} unique after dedup", file=sys.stderr)

    # 下载
    mapping = {}
    for i, url in enumerate(cleaned_urls, 1):
        ext = get_extension(url)
        filename = f"{args.prefix}_img_{i:02d}{ext}"
        save_path = os.path.join(args.output_dir, filename)
        rel_path = os.path.join("images", filename)

        print(f"  [{i}/{len(cleaned_urls)}] Downloading: {url[:80]}...", file=sys.stderr)
        if download_image(url, save_path):
            # 映射原始URL和清理后的URL都指向同一本地文件
            mapping[url] = rel_path
            # 也为原始的带@后缀的URL建立映射
            for raw_url in raw_urls:
                cleaned_raw = clean_image_url(raw_url)
                if cleaned_raw == url:
                    mapping[raw_url.strip()] = rel_path
                    if raw_url.strip().startswith("//"):
                        mapping["https:" + raw_url.strip()] = rel_path

        if i < len(cleaned_urls):
            time.sleep(args.delay)

    # 输出映射
    print(json.dumps(mapping, ensure_ascii=False, indent=2))
    print(f"Downloaded {len([v for v in set(mapping.values())])} images", file=sys.stderr)


if __name__ == "__main__":
    main()
