import os

CURRENT_LEAGUE = "Covens"
METAMOD_WEAPON_COST_TEXT = "4 Divine Orb + 1 Sacred Orb (Meta 3.30)"

# Đường dẫn Tesseract-OCR trên Windows
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# File lưu cache cục bộ
MOD_POOL_FILE = "poe_mods_cache.json"
LAST_PATCH_FILE = "last_patch_cache.json"

# URL dữ liệu chính thức
REPOE_MODS_URL = "https://raw.githubusercontent.com/brather1ng/RePoE/master/RePoE/data/mods.min.json"
POE_PATCH_RSS = "https://www.pathofexile.com/forum/view-forum/patch-notes/rss"
POE_NEWS_RSS = "https://www.pathofexile.com/news/rss"

# Discord & AI
DISCORD_WEBHOOK_URL = "DÁN_WEBHOOK_URL_DISCORD_CỦA_BẠN_VÀO_ĐÂY"
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")