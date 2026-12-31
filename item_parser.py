import os
import re
import json
from datetime import datetime
import requests
from config import MOD_POOL_FILE, REPOE_MODS_URL


def load_mod_pool():
    if os.path.exists(MOD_POOL_FILE):
        try:
            with open(MOD_POOL_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    try:
        res = requests.get(REPOE_MODS_URL, timeout=30)
        if res.status_code == 200:
            data = res.json()
            slim = {}
            for mod_id, info in data.items():
                gen_type = info.get("generation_type")
                if gen_type in ["prefix", "suffix"]:
                    slim[info.get("name", "").lower()] = {
                        "id": mod_id,
                        "type": gen_type,
                        "ilvl": info.get("required_level", 1),
                    }
            with open(MOD_POOL_FILE, "w", encoding="utf-8") as f:
                json.dump(slim, f, ensure_ascii=False)
            return slim
    except Exception:
        pass
    return {}


def parse_item_and_report(raw_text, avg_cost=0.0, sell_price=0.0):
    mod_pool = load_mod_pool()
    prefixes, suffixes, unknowns = [], [], []
    lines = [l.strip() for l in raw_text.splitlines() if l.strip()]
    header_pattern = re.compile(
        r'^\{\s*(Prefix|Suffix)\s+Modifier\s+"([^"]+)"(?:\s+\(Tier:\s*(\d+)\))?(?:\s*[—-]\s*([^}]+))?\s*\}$',
        re.IGNORECASE,
    )

    i = 0
    found_adv = False
    while i < len(lines):
        m = header_pattern.match(lines[i])
        if m:
            found_adv = True
            mod_type, mod_name = m.group(1).lower(), m.group(2).strip()
            tier, tags = m.group(3) or "?", (m.group(4) or "").strip()
            desc_lines = []
            j = i + 1
            while j < len(lines) and not lines[j].startswith("{") and lines[j] != "--------":
                desc_lines.append(lines[j])
                j += 1
            pool_info = mod_pool.get(mod_name.lower(), {})
            entry = {
                "name": mod_name,
                "tier": tier,
                "tags": tags,
                "ilvl_req": pool_info.get("ilvl", "?"),
                "desc": " / ".join(desc_lines),
            }
            (prefixes if mod_type == "prefix" else suffixes).append(entry)
            i = j
        else:
            i += 1

    if not found_adv:
        for block in raw_text.split("--------"):
            bl = block.lower()
            if any(k in bl for k in ["item class:", "rarity:", "requirements:", "sockets:", "item level:", "mirrored", "corrupted"]):
                continue
            for l in block.splitlines():
                ls = l.strip()
                if ls and "(implicit)" not in ls.lower() and "(enchant)" not in ls.lower():
                    unknowns.append(ls)

    ilvl_match = re.search(r"item level:\s*(\d+)", raw_text.lower())
    ilvl = int(ilvl_match.group(1)) if ilvl_match else 86
    influences = [
        inf for inf in ["Shaper", "Elder", "Crusader", "Hunter", "Redeemer", "Warlord"]
        if re.search(rf"\b{inf.lower()}\b", raw_text.lower())
    ]

    out = [
        f"📅 Báo cáo: {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}",
        f"• Item Level : {ilvl}",
        f"• Influence  : {', '.join(influences) if influences else 'Normal'}",
        f"• Chế độ đọc : {'Advanced (Ctrl+Alt+C)' if found_adv else 'Thường (Ctrl+C)'}",
    ]
    if found_adv:
        out.append(f"\n[PREFIX ({len(prefixes)}/3)]:")
        for idx, p in enumerate(prefixes, 1):
            out.append(f"  P{idx}. \"{p['name']}\" (T{p['tier']}, ilvl {p['ilvl_req']}) [{p['tags']}]\n      -> {p['desc']}")
        out.append(f"\n[SUFFIX ({len(suffixes)}/3)]:")
        for idx, s in enumerate(suffixes, 1):
            out.append(f"  S{idx}. \"{s['name']}\" (T{s['tier']}, ilvl {s['ilvl_req']}) [{s['tags']}]\n      -> {s['desc']}")
    else:
        out.append(f"\n[MODS PHÁT HIỆN ({len(unknowns)} dòng)]:")
        for idx, u in enumerate(unknowns, 1):
            out.append(f"  {idx}. {u}")

    risk = (5 if len(influences) >= 2 else (2 if len(influences) == 1 else 0)) + (2 if len(prefixes) + suffixes == 6 else 0)
    tier_txt = "🟢 DỄ (Tier 1 - Profit Craft)" if risk <= 2.5 else ("🟡 TRUNG BÌNH (Tier 2)" if risk <= 5.5 else "🔴 KHÓ / ĐÁNH BẠC (Tier 3)")
    out.append(f"\n📊 ĐÁNH GIÁ RỦI RO: {risk:.1f}/10 -> {tier_txt}")

    if avg_cost > 0 and sell_price > 0:
        profit = sell_price - avg_cost
        roi = (profit / avg_cost) * 100
        out.append(f"💰 Vốn: {avg_cost:.1f} Div | Bán: {sell_price:.1f} Div | Lãi: {profit:+.1f} Div (ROI: {roi:+.1f}%)")

    return "\n".join(out)