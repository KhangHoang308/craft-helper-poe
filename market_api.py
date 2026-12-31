from urllib.parse import quote
import requests
from config import CURRENT_LEAGUE


def fetch_poe_ninja_prices(league=CURRENT_LEAGUE, item_type="ClusterJewel"):
    encoded_league = quote(league.strip())
    is_exchange = item_type in ["Currency", "Fragment", "Essence", "Fossil", "Scarab", "Oil"]

    if is_exchange:
        candidate_urls = [
            f"https://poe.ninja/poe1/api/economy/exchange/current/overview?league={encoded_league}&type={item_type}",
            f"https://poe.ninja/api/data/currencyoverview?league={encoded_league}&type={item_type}",
        ]
    else:
        candidate_urls = [
            f"https://poe.ninja/poe1/api/economy/stash/current/item/overview?league={encoded_league}&type={item_type}",
            f"https://poe.ninja/poe1/api/economy/item/current/overview?league={encoded_league}&type={item_type}",
            f"https://poe.ninja/api/data/itemoverview?league={encoded_league}&type={item_type}",
        ]

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) PoECraftSuite/2.0",
        "Accept": "application/json",
    }

    for url in candidate_urls:
        try:
            res = requests.get(url, headers=headers, timeout=15)
            if res.status_code != 200:
                continue
            data = res.json()
            lines = data.get("lines", [])
            if not lines:
                continue

            items_map = {
                it.get("id"): (it.get("name") or it.get("id"))
                for it in data.get("items", [])
                if it.get("id")
            }

            results = []
            for entry in lines:
                entry_id = entry.get("id")
                name = (
                    entry.get("name")
                    or entry.get("currencyTypeName")
                    or items_map.get(entry_id)
                    or entry_id
                    or "Unknown"
                )
                extra_info = []
                if entry.get("levelRequired"):
                    extra_info.append(f"ilvl {entry['levelRequired']}+")
                if entry.get("variant"):
                    extra_info.append(str(entry["variant"]))
                if entry.get("baseType") and entry.get("baseType") != name:
                    extra_info.append(str(entry["baseType"]))

                display_name = f"{name} ({', '.join(extra_info)})" if extra_info else str(name)
                chaos_val = (
                    entry.get("primaryValue")
                    if entry.get("primaryValue") is not None
                    else entry.get("chaosValue", entry.get("chaosEquivalent", 0))
                )
                qty_val = (
                    entry.get("count")
                    if entry.get("count") is not None
                    else entry.get("listingCount", entry.get("volumePrimaryValue", 0))
                )
                results.append({
                    "name": display_name,
                    "chaos": float(chaos_val or 0),
                    "count": int(qty_val or 0),
                })

            results.sort(key=lambda x: (x["count"], x["chaos"]), reverse=True)
            return results
        except Exception:
            continue
    return []