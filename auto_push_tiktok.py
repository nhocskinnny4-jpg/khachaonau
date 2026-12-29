#!/usr/bin/env python3
"""
auto_push_tiktok.py — Tự động gia hạn TikTok OAuth token (refresh_token 180 ngày),
lấy video dọc 9:16 từ local hoặc Google Drive (gdrive CLI), đẩy thẳng vào Hộp thư
TikTok (@khachaonau) theo đúng thứ tự hàng đợi queue_tiktok.json.

Không lưu cứng secret hay token trong mã nguồn.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SCRATCH = Path(
    "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/"
    "611988d9-4163-4083-93f0-747430e34471/scratch"
)
TOKEN_FILE = SCRATCH / ".tiktok_token.json"
QUEUE_FILE = SCRATCH / "queue_tiktok.json"
CLIENT_KEY = "sbaw3xtjs6yltf0doa"

TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
INIT_INBOX_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
STATUS_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"
CHUNK_SIZE = 10 * 1024 * 1024


def refresh_access_token(force: bool = False) -> str:
    if not TOKEN_FILE.exists():
        raise RuntimeError(f"Chưa có file token: {TOKEN_FILE}")

    data = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
    now = time.time()
    obtained_at = data.get("obtained_at", 0)
    expires_in = int(data.get("expires_in", 7200))

    if not force and obtained_at and (now - obtained_at) < (expires_in - 300):
        return data["access_token"]

    secret = os.environ.get("TIKTOK_SANDBOX_SECRET", "").strip()
    refresh_tok = data.get("refresh_token", "").strip()
    if not secret or not refresh_tok:
        # Fall back to existing access_token if refresh credentials missing
        return data["access_token"]

    form = urllib.parse.urlencode(
        {
            "client_key": CLIENT_KEY,
            "client_secret": secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_tok,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        TOKEN_URL,
        data=form,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        new_data = json.loads(resp.read().decode("utf-8"))

    if "access_token" not in new_data:
        raise RuntimeError(
            f"Refresh token thất bại: {json.dumps({k: v for k, v in new_data.items() if 'token' not in k}, ensure_ascii=False)}"
        )

    new_data["obtained_at"] = int(now)
    TOKEN_FILE.write_text(json.dumps(new_data, indent=2), encoding="utf-8")
    os.chmod(TOKEN_FILE, 0o600)
    return new_data["access_token"]


def api_post_json(url: str, token: str, payload: dict) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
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


def ensure_video_local(item: dict) -> Path:
    lp = Path(item["local_path"])
    if lp.exists() and lp.stat().st_size > 0:
        return lp
    lp.parent.mkdir(parents=True, exist_ok=True)
    drive_id = item.get("drive_id", "").strip()
    if not drive_id:
        raise FileNotFoundError(f"Không có file local lẫn drive_id cho {item['filename']}")
    for attempt in range(1, 5):
        res = subprocess.run(
            ["gdrive", "readonly", "download", drive_id, "--out", str(lp)],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and lp.exists():
            return lp
        time.sleep(8)
    raise RuntimeError(f"Không tải được video từ Drive ({drive_id}): {res.stderr}")


def push_to_inbox(video_path: Path, token: str) -> dict:
    size = video_path.stat().st_size
    if size <= 64 * 1024 * 1024:
        chunk_size = size
        total_chunks = 1
    else:
        chunk_size = CHUNK_SIZE
        total_chunks = math.ceil(size / chunk_size)

    init_resp = api_post_json(
        INIT_INBOX_URL,
        token,
        {
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": chunk_size,
                "total_chunk_count": total_chunks,
            }
        },
    )
    if init_resp.get("error", {}).get("code") not in (None, "ok"):
        raise RuntimeError(f"TikTok init error: {json.dumps(init_resp, ensure_ascii=False)}")

    pub_id = init_resp["data"]["publish_id"]
    up_url = init_resp["data"]["upload_url"]

    with video_path.open("rb") as f:
        for idx in range(total_chunks):
            start = idx * chunk_size
            chunk = f.read(chunk_size)
            end = start + len(chunk) - 1
            put_req = urllib.request.Request(
                up_url,
                data=chunk,
                method="PUT",
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {start}-{end}/{size}",
                },
            )
            with urllib.request.urlopen(put_req, timeout=180) as resp:
                if resp.status not in (200, 201, 206):
                    raise RuntimeError(f"Upload chunk {idx+1} status={resp.status}")

    status_val = "PROCESSING_UPLOAD"
    status_resp = {}
    for _ in range(6):
        time.sleep(4)
        status_resp = api_post_json(STATUS_URL, token, {"publish_id": pub_id})
        status_val = status_resp.get("data", {}).get("status", "")
        if status_val in ("SEND_TO_USER_INBOX", "FAILED"):
            break
    return {"publish_id": pub_id, "status": status_val, "raw": status_resp}


def main() -> None:
    parser = argparse.ArgumentParser(description="Auto push next TikTok clip from queue")
    parser.add_argument("--next", action="store_true", help="Đẩy video pending tiếp theo trong hàng đợi")
    parser.add_argument("--status", action="store_true", help="Xem trạng thái hàng đợi")
    parser.add_argument("--test-refresh", action="store_true", help="Kiểm tra tự gia hạn token")
    args = parser.parse_args()

    if args.test_refresh:
        tok = refresh_access_token(force=True)
        print(f"[REFRESH_OK] token_len={len(tok)}")
        return

    queue = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    if args.status:
        done = sum(1 for x in queue if x["status"] == "pushed")
        print(f"Queue: {done}/{len(queue)} pushed")
        for x in queue:
            print(f"  - [{x['status']}] Ngày {x['day']} {x['slot_vn']} | {x['filename']}")
        return

    if args.next:
        item = next((x for x in queue if x["status"] == "pending"), None)
        if not item:
            print("QUEUE_EMPTY: Đã đẩy hết toàn bộ video trong hàng đợi!")
            return
        vp = ensure_video_local(item)
        tok = refresh_access_token(force=False)
        res = push_to_inbox(vp, tok)
        if res["status"] == "FAILED":
            print("PUSH_FAILED:", json.dumps(res, ensure_ascii=False), file=sys.stderr)
            sys.exit(1)
        item["status"] = "pushed"
        item["publish_id"] = res["publish_id"]
        item["pushed_at"] = int(time.time())
        QUEUE_FILE.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            json.dumps(
                {
                    "ok": True,
                    "day": item["day"],
                    "slot_vn": item["slot_vn"],
                    "type": item["type"],
                    "filename": item["filename"],
                    "publish_id": res["publish_id"],
                    "tiktok_status": res["status"],
                    "caption": item["caption"],
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
