#!/usr/bin/env python3
"""
dang_nhap_1_lan.py — Chạy đúng 1 lần trên máy PC để lưu tiktok_config.json cục bộ.
Không gửi bí mật ra ngoài; file tiktok_config.json chỉ nằm trên máy tính của bạn.
"""

import json
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
CONFIG_FILE = BASE_DIR / "tiktok_config.json"
DEFAULT_CLIENT_KEY = "sbaw3xtjs6yltf0doa"
REDIRECT_URI = "https://nhocskinnny4-jpg.github.io/khachaonau/"
TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"


def main() -> None:
    print("=== THIẾT LẬP KẾT NỐI TIKTOK 1 LẦN CHO @khachaonau ===")
    ck = input(f"Client Key (nhấn Enter dùng mặc định {DEFAULT_CLIENT_KEY}): ").strip() or DEFAULT_CLIENT_KEY
    cs = input("Client Secret (Bí mật khách hàng bản Sandbox hoặc Production): ").strip()
    if not cs:
        print("Cần nhập Client Secret!")
        return

    mode = input("Chế độ (Enter = inbox [Sandbox], hoặc gõ direct [Production đã duyệt]): ").strip().lower()
    if mode not in ("inbox", "direct"):
        mode = "inbox"

    scopes = "user.info.basic,video.upload,video.publish" if mode == "direct" else "user.info.basic,video.upload"
    auth_url = (
        "https://www.tiktok.com/v2/auth/authorize/"
        f"?client_key={urllib.parse.quote(ck)}"
        f"&scope={urllib.parse.quote(scopes)}"
        "&response_type=code"
        f"&redirect_uri={urllib.parse.quote(REDIRECT_URI, safe='')}"
        "&state=khachaonau_pc"
    )
    print("\nĐang mở trình duyệt để bạn bấm Ủy quyền cho @khachaonau...")
    print("Nếu trình duyệt không tự mở, hãy copy link này:\n", auth_url)
    webbrowser.open(auth_url)

    returned = input("\nSau khi bấm Ủy quyền, dán nguyên thanh địa chỉ URL trả về (?code=...) vào đây:\n> ").strip()
    parsed = urllib.parse.urlparse(returned)
    qs = urllib.parse.parse_qs(parsed.query)
    if "code" not in qs:
        print("Không tìm thấy tham số ?code= trong đường link!")
        return
    code = qs["code"][0]

    form = urllib.parse.urlencode(
        {
            "client_key": ck,
            "client_secret": cs,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": REDIRECT_URI,
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        TOKEN_URL,
        data=form,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if "access_token" not in data:
        print("Lỗi lấy token:", data)
        return

    cfg = {
        "client_key": ck,
        "client_secret": cs,
        "mode": mode,
        "access_token": data["access_token"],
        "refresh_token": data.get("refresh_token", ""),
        "expires_in": data.get("expires_in", 7200),
        "obtained_at": int(time.time()),
    }
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[THÀNH CÔNG] Đã lưu {CONFIG_FILE} (tự động gia hạn trong 180 ngày)!")
    print("Bây giờ bạn hãy bấm đúp CAI_DAT_TU_DONG.bat để tự động đẩy video mỗi khi mở máy.")


if __name__ == "__main__":
    main()
    input("\nNhấn Enter để đóng...")
