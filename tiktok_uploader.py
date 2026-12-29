#!/usr/bin/env python3
"""
tiktok_uploader.py — Đẩy video dọc 9:16 lên Hộp thư / Bản nháp (Drafts) TikTok
qua TikTok Content Posting API v2 (endpoint: /v2/post/publish/inbox/video/init/).

Nguyên tắc bảo mật:
- KHÔNG lưu cứng token trong mã nguồn.
- Đọc token từ biến môi trường TIKTOK_ACCESS_TOKEN.

Cách dùng:
  export TIKTOK_ACCESS_TOKEN="<token>"
  python3 tiktok_uploader.py --file Tap01_00_GioiThieu_DatDoSuongDoc_9x16.mp4
  python3 tiktok_uploader.py --folder ./Clips_9x16_Ngay01_Tap01
  python3 tiktok_uploader.py --folder ./Clips_9x16_Ngay01_Tap01 --dry-run
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

INIT_INBOX_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
STATUS_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"
CHUNK_SIZE = 10 * 1024 * 1024  # 10 MB per chunk (TikTok allows 5MB - 64MB; single chunk if <= 64MB)


def api_post_json(url: str, token: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code} from {url}: {body}") from e


def upload_video_to_inbox(video_path: Path, token: str, dry_run: bool = False) -> dict:
    if not video_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file: {video_path}")

    video_size = video_path.stat().st_size
    if video_size == 0:
        raise ValueError(f"File rỗng: {video_path}")

    # TikTok FILE_UPLOAD: single chunk if <= 64MB, else split by CHUNK_SIZE
    if video_size <= 64 * 1024 * 1024:
        chunk_size = video_size
        total_chunk_count = 1
    else:
        chunk_size = CHUNK_SIZE
        total_chunk_count = math.ceil(video_size / chunk_size)

    init_payload = {
        "source_info": {
            "source": "FILE_UPLOAD",
            "video_size": video_size,
            "chunk_size": chunk_size,
            "total_chunk_count": total_chunk_count,
        }
    }

    if dry_run:
        print(f"[DRY-RUN] {video_path.name} ({video_size / (1024*1024):.2f} MB, {total_chunk_count} chunk)")
        return {"dry_run": True, "file": str(video_path)}

    print(f"[INIT] Đang khởi tạo phiên đẩy bản nháp cho: {video_path.name} ({video_size / (1024*1024):.2f} MB)")
    init_resp = api_post_json(INIT_INBOX_URL, token, init_payload)
    err = init_resp.get("error", {})
    if err.get("code") not in (None, "ok"):
        raise RuntimeError(f"TikTok init error: {json.dumps(init_resp, ensure_ascii=False)}")

    data = init_resp.get("data", {})
    publish_id = data.get("publish_id")
    upload_url = data.get("upload_url")
    if not publish_id or not upload_url:
        raise RuntimeError(f"Phản hồi thiếu publish_id/upload_url: {init_resp}")

    with video_path.open("rb") as f:
        for idx in range(total_chunk_count):
            start = idx * chunk_size
            chunk = f.read(chunk_size)
            end = start + len(chunk) - 1
            req = urllib.request.Request(
                upload_url,
                data=chunk,
                method="PUT",
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {start}-{end}/{video_size}",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=180) as resp:
                    if resp.status not in (200, 201, 206):
                        raise RuntimeError(f"Chunk {idx+1} status={resp.status}")
            except urllib.error.HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"Upload chunk {idx+1} lỗi HTTP {e.code}: {body}") from e
            print(f"  -> Đã tải chunk {idx+1}/{total_chunk_count} ({end + 1}/{video_size} bytes)")

    status_resp = api_post_json(STATUS_URL, token, {"publish_id": publish_id})
    print(f"[OK] Đã đẩy vào Hộp thư / Bản nháp TikTok! publish_id={publish_id}")
    print(f"     Trạng thái: {json.dumps(status_resp.get('data', status_resp), ensure_ascii=False)}")
    return {"publish_id": publish_id, "status": status_resp}


def main() -> None:
    parser = argparse.ArgumentParser(description="Đẩy video 9:16 lên Bản nháp TikTok (@khachaonau)")
    parser.add_argument("--file", help="Đường dẫn 1 file .mp4")
    parser.add_argument("--folder", help="Thư mục chứa các file .mp4 cần đẩy")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ kiểm tra file, không gọi API")
    args = parser.parse_args()

    if not args.file and not args.folder:
        parser.error("Cần truyền --file <clip.mp4> hoặc --folder <thu_muc>")

    token = os.environ.get("TIKTOK_ACCESS_TOKEN", "").strip()
    if not token and not args.dry_run:
        print("[LỖI] Chưa thiết lập biến môi trường TIKTOK_ACCESS_TOKEN.", file=sys.stderr)
        sys.exit(1)

    targets: list[Path] = []
    if args.file:
        targets.append(Path(args.file))
    if args.folder:
        targets.extend(sorted(Path(args.folder).glob("*.mp4")))

    if not targets:
        print("[LỖI] Không tìm thấy file .mp4 nào.", file=sys.stderr)
        sys.exit(1)

    for vp in targets:
        upload_video_to_inbox(vp, token, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
