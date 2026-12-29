#!/usr/bin/env python3
"""
pc_auto_push.py — Chạy tự động mỗi khi mở máy Windows (hoặc theo khung giờ).
Chỉ dùng thư viện chuẩn Python 3 (không cần pip install).

Chức năng:
1. Tự gia hạn TikTok access_token bằng refresh_token (hạn 180 ngày) lưu cục bộ trong tiktok_config.json.
2. Đẩy video dọc 9:16 tiếp theo trong thư mục ./videos/ lên Hộp thư TikTok (@khachaonau)
   (hoặc Direct Post nếu đã được TikTok duyệt Production và bật mode="direct").
3. Tối đa 4 video/ngày (khung giờ 11:30, 18:00, 20:30, 22:30) theo queue_pc.json.
4. Xuất CAPTION_VUA_DAY.txt và ghi nhật ký vào lich_su_day_video.log.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "tiktok_config.json"
QUEUE_FILE = BASE_DIR / "queue_pc.json"
VIDEOS_DIR = BASE_DIR / "videos"
LOG_FILE = BASE_DIR / "lich_su_day_video.log"
CAPTION_OUT = BASE_DIR / "CAPTION_VUA_DAY.txt"

TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
INIT_INBOX_URL = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
INIT_DIRECT_URL = "https://open.tiktokapis.com/v2/post/publish/video/init/"
STATUS_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"
CHUNK_SIZE = 10 * 1024 * 1024


def log(msg: str) -> None:
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        raise RuntimeError(
            "Chưa có file tiktok_config.json! Hãy chạy DANG_NHAP_1_LAN.bat trước."
        )
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def save_config(cfg: dict) -> None:
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def refresh_token_if_needed(cfg: dict) -> str:
    now = time.time()
    obtained_at = float(cfg.get("obtained_at", 0))
    expires_in = int(cfg.get("expires_in", 7200))
    if cfg.get("access_token") and obtained_at and (now - obtained_at) < (expires_in - 300):
        return cfg["access_token"]

    form = urllib.parse.urlencode(
        {
            "client_key": cfg["client_key"],
            "client_secret": cfg["client_secret"],
            "grant_type": "refresh_token",
            "refresh_token": cfg["refresh_token"],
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
        raise RuntimeError(f"Gia hạn token lỗi: {new_data}")

    cfg["access_token"] = new_data["access_token"]
    if new_data.get("refresh_token"):
        cfg["refresh_token"] = new_data["refresh_token"]
    cfg["expires_in"] = new_data.get("expires_in", 7200)
    cfg["obtained_at"] = int(now)
    save_config(cfg)
    log("Đã tự động gia hạn TikTok access_token thành công.")
    return cfg["access_token"]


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
        raise RuntimeError(f"HTTP {e.code} từ {url}: {body}") from e


def upload_video(video_path: Path, token: str, mode: str, caption: str) -> dict:
    size = video_path.stat().st_size
    if size <= 64 * 1024 * 1024:
        chunk_size = size
        total_chunks = 1
    else:
        chunk_size = CHUNK_SIZE
        total_chunks = math.ceil(size / chunk_size)

    source_info = {
        "source": "FILE_UPLOAD",
        "video_size": size,
        "chunk_size": chunk_size,
        "total_chunk_count": total_chunks,
    }

    if mode == "direct":
        init_url = INIT_DIRECT_URL
        payload = {
            "post_info": {
                "title": caption[:2200],
                "privacy_level": "PUBLIC_TO_EVERYONE",
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
                "is_aigc": True,
            },
            "source_info": source_info,
        }
    else:
        init_url = INIT_INBOX_URL
        payload = {"source_info": source_info}

    init_resp = api_post_json(init_url, token, payload)
    if init_resp.get("error", {}).get("code") not in (None, "ok"):
        raise RuntimeError(f"Lỗi khởi tạo TikTok: {init_resp}")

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
    for _ in range(6):
        time.sleep(4)
        st = api_post_json(STATUS_URL, token, {"publish_id": pub_id})
        status_val = st.get("data", {}).get("status", "")
        if status_val in ("SEND_TO_USER_INBOX", "PUBLISH_COMPLETE", "FAILED"):
            break

    return {"publish_id": pub_id, "status": status_val}


def main() -> None:
    parser = argparse.ArgumentParser(description="Tự động đẩy video TikTok @khachaonau khi mở máy")
    parser.add_argument("--max-per-run", type=int, default=1, help="Số video tối đa đẩy mỗi lần chạy (mặc định: 1)")
    parser.add_argument("--max-per-day", type=int, default=4, help="Số video tối đa đẩy trong 1 ngày (mặc định: 4)")
    parser.add_argument("--dry-run", action="store_true", help="Chạy thử không gọi API")
    args = parser.parse_args()

    if not QUEUE_FILE.exists():
        log(f"Không tìm thấy {QUEUE_FILE}")
        sys.exit(1)

    queue = json.loads(QUEUE_FILE.read_text(encoding="utf-8"))
    today_str = dt.date.today().isoformat()
    pushed_today = sum(1 for x in queue if x.get("pushed_date") == today_str)

    if pushed_today >= args.max_per_day:
        log(f"Hôm nay ({today_str}) đã đẩy đủ {pushed_today}/{args.max_per_day} video. Dừng.")
        return

    candidates = [x for x in queue if x.get("status") == "pending"]
    if not candidates:
        log("Đã đẩy hết toàn bộ video trong queue_pc.json! Hãy cắt thêm tập mới.")
        return

    to_push = candidates[: min(args.max_per_run, args.max_per_day - pushed_today)]

    if args.dry_run:
        for item in to_push:
            vp = VIDEOS_DIR / item["filename"]
            log(f"[DRY-RUN] Sẽ đẩy: {item['filename']} (tồn tại={vp.exists()})")
        return

    cfg = load_config()
    token = refresh_token_if_needed(cfg)
    mode = cfg.get("mode", "inbox")

    for item in to_push:
        vp = VIDEOS_DIR / item["filename"]
        if not vp.exists():
            log(f"[BỎ QUA] Chưa thấy file video trong thư mục videos/: {vp.name}")
            continue
        log(f"Đang đẩy ({mode}): {vp.name} ...")
        res = upload_video(vp, token, mode, item.get("caption", ""))
        if res["status"] == "FAILED":
            log(f"[LỖI] TikTok báo FAILED cho {vp.name}")
            sys.exit(1)
        item["status"] = "pushed"
        item["pushed_date"] = today_str
        item["publish_id"] = res["publish_id"]
        QUEUE_FILE.write_text(json.dumps(queue, ensure_ascii=False, indent=2), encoding="utf-8")

        CAPTION_OUT.write_text(
            f"VIDEO VỪA ĐẨY LÊN TIKTOK (@khachaonau)\n"
            f"File: {vp.name}\n"
            f"Trạng thái: {res['status']}\n"
            f"Mở app TikTok điện thoại -> Hộp thư -> Thông báo hệ thống để đăng!\n\n"
            f"--- CAPTION COPY-PASTE ---\n"
            f"{item.get('caption', '')}\n",
            encoding="utf-8",
        )
        log(f"[OK] Đã đẩy {vp.name} -> {res['status']} (publish_id={res['publish_id']})")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        log(f"[LỖI] {exc}")
        sys.exit(1)
