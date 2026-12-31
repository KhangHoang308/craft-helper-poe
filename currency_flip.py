import time
import requests
from config import CURRENT_LEAGUE, DISCORD_WEBHOOK_URL
from market_api import fetch_poe_ninja_prices

GOLD_ESTIMATE_MAP = {
    "divine orb": 250,
    "exalted orb": 150,
    "ancient orb": 200,
    "orb of annulment": 180,
    "orb of alteration": 100,
    "orb of fusing": 100,
    "chromatic orb": 100,
    "orb of alchemy": 100,
    "orb of scouring": 120,
    "orb of regret": 120,
    "vaal orb": 120,
    "awakened sextant": 200,
    "stacked deck": 150,
    "mirror shard": 500,
    "fracturing shard": 350,
}


def estimate_gold_cost(name, chaos_val):
    """Ước lượng Gold cho 1 vòng Mua + Bán (2 lệnh Faustus)."""
    base_gold = GOLD_ESTIMATE_MAP.get(name.lower())
    if base_gold is None:
        if chaos_val >= 50:
            base_gold = 220
        elif chaos_val >= 10:
            base_gold = 160
        else:
            base_gold = 110
    return base_gold * 2


def calculate_manual_flip(buy_chaos_per_unit, sell_chaos_per_unit, div_rate, units, gold_cost_per_trade=0):
    total_cost_c = buy_chaos_per_unit * units
    total_rev_c = sell_chaos_per_unit * units
    profit_c = total_rev_c - total_cost_c
    profit_div = (profit_c / div_rate) if div_rate > 0 else 0
    roi = (profit_c / total_cost_c * 100) if total_cost_c > 0 else 0
    c_per_gold = (profit_c / gold_cost_per_trade) if gold_cost_per_trade > 0 else 0

    return {
        "cost_c": total_cost_c,
        "rev_c": total_rev_c,
        "profit_c": profit_c,
        "profit_div": profit_div,
        "roi": roi,
        "c_per_gold": c_per_gold,
    }


def scan_currency_arbitrage(league=CURRENT_LEAGUE, min_chaos_value=1.0, spread_pct=0.05):
    """
    Sắp xếp theo Demand (count / thanh khoản) từ cao xuống thấp,
    nếu cùng Demand mới xét đến chênh lệch (spread_c).
    """
    items = fetch_poe_ninja_prices(league, "Currency")
    if not items:
        return 0.0, []

    div_rate = 0.0
    for it in items:
        if "divine orb" in it["name"].lower():
            div_rate = it["chaos"]
            break

    candidates = []
    for it in items:
        name_l = it["name"].lower()
        if "chaos orb" in name_l or "divine orb" in name_l:
            continue
        if it["chaos"] < min_chaos_value:
            continue

        mid = it["chaos"]
        buy_target = mid * (1 - spread_pct)
        sell_target = mid * (1 + spread_pct)
        spread_c = sell_target - buy_target

        est_units = max(1, round(div_rate / mid)) if (div_rate > 0 and mid > 0) else 10
        est_gold = estimate_gold_cost(it["name"], mid)
        est_profit_c = spread_c * est_units
        c_per_gold = (est_profit_c / est_gold) if est_gold > 0 else 0.0

        candidates.append({
            "name": it["name"],
            "count": it["count"],
            "chaos": mid,
            "buy_target": buy_target,
            "sell_target": sell_target,
            "spread_c": spread_c,
            "est_gold": est_gold,
            "c_per_gold": c_per_gold,
        })

    candidates.sort(key=lambda x: (x["count"], x["spread_c"]), reverse=True)
    return div_rate, candidates


def send_flip_discord(title, description, color=3447003):
    if not DISCORD_WEBHOOK_URL or "DÁN_WEBHOOK" in DISCORD_WEBHOOK_URL:
        return False
    payload = {
        "username": "PoE Currency Flip Radar",
        "embeds": [{
            "title": title,
            "description": description[:3900],
            "color": color,
            "footer": {"text": f"PoE Craft Suite • {time.strftime('%H:%M:%S')}"},
        }],
    }
    try:
        res = requests.post(DISCORD_WEBHOOK_URL, json=payload, timeout=15)
        return res.status_code in (200, 204)
    except Exception:
        return False


def watch_currency_loop(stop_event, log_cb, league=CURRENT_LEAGUE, interval_sec=300, div_alert_delta=3.0):
    last_div_rate = None

    while not stop_event.is_set():
        div_rate, rows = scan_currency_arbitrage(league)
        now_str = time.strftime("%H:%M:%S")

        if div_rate <= 0:
            log_cb(f"[{now_str}] Không lấy được tỷ giá ({league}), sẽ thử lại sau.\n")
        else:
            is_first = last_div_rate is None
            delta = (div_rate - last_div_rate) if last_div_rate is not None else 0.0

            if is_first or abs(delta) >= div_alert_delta:
                top_lines = [
                    f"{idx}. **{it['name']}** — Demand: `{it['count']}` | Lệch: `{it['spread_c']:.2f}c` | Gold: `~{it['est_gold']}` (`{it['c_per_gold']:.2f} c/G`)"
                    for idx, it in enumerate(rows[:10], 1)
                ]
                change_txt = "Bắt đầu theo dõi" if is_first else f"Biến động: **{delta:+.1f} Chaos**"
                msg = f"**1 Divine Orb = `{div_rate:.1f} Chaos`** ({change_txt})\n\n" + "\n".join(top_lines)
                ok = send_flip_discord(
                    f"💱 Cập nhật tỷ giá {league} (1 Div = {div_rate:.1f}c)",
                    msg,
                    color=5763719 if delta >= 0 else 15548997,
                )
                status = "Đã gửi Discord ✅" if ok else "Chưa gắn Webhook Discord"
                log_cb(f"[{now_str}] 1 Div = {div_rate:.1f}c ({change_txt}) -> {status}\n")
                last_div_rate = div_rate
            else:
                log_cb(f"[{now_str}] 1 Div = {div_rate:.1f}c (lệch {delta:+.1f}c, chưa vượt ngưỡng {div_alert_delta}c).\n")

        for _ in range(interval_sec):
            if stop_event.is_set():
                break
            time.sleep(1)

    log_cb(f"[{time.strftime('%H:%M:%S')}] Đã dừng theo dõi tỷ giá tự động.\n")