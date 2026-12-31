import os
import json
import time
import requests
import feedparser
from bs4 import BeautifulSoup
from config import LAST_PATCH_FILE, POE_PATCH_RSS, POE_NEWS_RSS, DISCORD_WEBHOOK_URL


def check_patch_notes_gui(log_cb):
    seen = set()
    if os.path.exists(LAST_PATCH_FILE):
        try:
            with open(LAST_PATCH_FILE, "r", encoding="utf-8") as f:
                seen = set(json.load(f))
        except Exception:
            pass

    new_count = 0
    for rss_url in [POE_PATCH_RSS, POE_NEWS_RSS]:
        try:
            feed = feedparser.parse(rss_url)
            for entry in feed.entries[:5]:
                eid = entry.get("id") or entry.get("link")
                if not eid or eid in seen:
                    continue
                title = entry.get("title", "PoE Update")
                link = entry.get("link", "")
                clean_text = BeautifulSoup(entry.get("summary", "") or "", "html.parser").get_text("\n").strip()[:6000]
                log_cb(f"📢 Bài mới: {title}\nLink: {link}\n")

                if DISCORD_WEBHOOK_URL and "DÁN_WEBHOOK" not in DISCORD_WEBHOOK_URL:
                    requests.post(
                        DISCORD_WEBHOOK_URL,
                        json={
                            "username": "PoE Patch & Meta Radar",
                            "embeds": [{"title": title[:240], "url": link, "description": clean_text[:1500], "color": 16753920}],
                        },
                        timeout=15,
                    )
                    log_cb("✅ Đã gửi thông báo về Discord!\n")

                seen.add(eid)
                new_count += 1
        except Exception as e:
            log_cb(f"[Lỗi RSS]: {e}\n")

    if new_count > 0:
        with open(LAST_PATCH_FILE, "w", encoding="utf-8") as f:
            json.dump(list(seen)[-50:], f, ensure_ascii=False)
    else:
        log_cb(f"[{time.strftime('%H:%M:%S')}] Hiện chưa có Patch Note mới.\n")