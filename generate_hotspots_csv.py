import requests
import json
import datetime
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import random

API_KEY = "b9f13c00973013a415b877f26c400d2112f2aa1549859843f77edf9adef0ba44"
base_url = "https://api.relaywireless.com/v1"
headers = {"Authorization": f"Bearer {API_KEY}", "Accept": "application/json"}
OWNER_IDS = [
    "fiNQ4fuWSV8f8UwWjszNiYg24EUv3wAGfTDGpJw73M8",
    "CjPW9QAKKySDEPRtUmBwyb2x9vauGiUiamKmYqro9Pwr"
]

def format_date(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")

def get_num(d, k):
    v = d.get(k)
    return v if v is not None else 0

def fetch_with_retry(url, params):
    max_retries = 10
    for attempt in range(max_retries):
        try:
            r = requests.get(url, headers=headers, params=params, timeout=10)
            if r.status_code == 200:
                return r.json()
            elif r.status_code == 429 or "rate" in r.text.lower():
                time.sleep((attempt + 2) * (1 + random.random()))
            else:
                return {}
        except Exception:
            time.sleep((attempt + 1))
    return {}

def is_active_network(info_block):
    if not info_block: 
        return False
    return any(v is not None for v in info_block.values())

def get_hotspot_data(hotspot, yesterday_start, yesterday_end, last_week_start):
    ecc_key = hotspot.get("ecc_key")
    name = hotspot.get("name", "Unknown")
    result = {
        "Hotspots": name,
        "Labels": "",
        "Messages": 0,
        "Yesterday": 0.0,
        "24h wk avg": 0.0,
        "24h %Δ wk avg": 0.0,
        "Last location assertion": ""
    }
    
    if not ecc_key:
        return result

    params_8_days = {"hotspot_key": ecc_key, "from": format_date(last_week_start), "to": format_date(yesterday_end), "per_page": 100}

    yest_total = 0.0
    week_total = 0.0

    mob_data = fetch_with_retry(f"{base_url}/helium/l2/mobile-reward-shares", params_8_days)
    records = mob_data.get("records", [])
    for rec in records:
        t_str = rec.get("start_period")
        if not t_str: continue
        try:
            t = datetime.datetime.strptime(t_str, "%Y-%m-%d %H:%M:%S UTC").replace(tzinfo=datetime.timezone.utc)
            det = rec.get("reward_detail", {})
            
            amount = (get_num(det, "dc_transfer_reward") + get_num(det, "poc_reward") + get_num(det, "radio_reward") + get_num(det, "subscriber_reward")) / 1e8
            
            if yesterday_start <= t < yesterday_end:
                yest_total += amount
            elif last_week_start <= t < yesterday_start:
                week_total += amount
        except Exception:
            pass

    result["Yesterday"] = yest_total
    result["Messages"] = 0
    result["24h wk avg"] = week_total / 7.0 if week_total > 0 else 0.0

    avg = result["24h wk avg"]
    yest = result["Yesterday"]
    if avg > 0:
        result["24h %Δ wk avg"] = ((yest - avg) / avg) * 100.0
    else:
        result["24h %Δ wk avg"] = 0.0

    return result

def get_nft_uris(wallet):
    uris = []
    page = 1
    rpc_url = "https://api.mainnet-beta.solana.com"
    while True:
        payload = {
            "jsonrpc": "2.0", "id": 1, "method": "searchAssets",
            "params": {"ownerAddress": wallet, "compressed": True, "page": page, "limit": 1000}
        }
        r = requests.post(rpc_url, json=payload).json()
        items = r.get("result", {}).get("items", [])
        if not items: break
        
        for i in items:
            uri = i.get("content", {}).get("json_uri", "")
            if "entities.nft.helium.io" in uri:
                uris.append(uri)
        page += 1
        time.sleep(1)
    return uris

def fetch_ecc(uri):
    try:
        r = requests.get(uri, timeout=10)
        if r.status_code == 200:
            data = r.json()
            name = data.get("name")
            ecc = next((a.get("value") for a in data.get("attributes", []) if a.get("trait_type") == "ecc_compact"), None)
            if ecc:
                return {"name": name, "ecc_key": ecc}
    except Exception:
        pass
    return None

def get_all_hotspots():
    all_uris = []
    for owner_id in OWNER_IDS:
        all_uris.extend(get_nft_uris(owner_id))

    print(f"Discovered {len(all_uris)} Hotspot NFTs on Solana Mainnet.")
    
    all_hotspots = []
    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = {executor.submit(fetch_ecc, u): u for u in all_uris}
        for future in as_completed(futures):
            res = future.result()
            if res:
                all_hotspots.append(res)
    return all_hotspots

def main():
    print("Fetching hotspots from wallet...")
    hotspots = get_all_hotspots()
    
    crane_found = any('Cyan Crane' in h.get('name', '') for h in hotspots)
    if not crane_found:
        print("Prehistoric Cyan Crane not in wallet, fetching specific ECC key...")
        r = requests.get(f"{base_url}/helium/l2/hotspots/1trSuseozD5PADovRm9fF8C4VEaGFdEc6TiCgdXprsqmXRsgw8RMMR8K76PuZvFYnWnYJXpDPt2nsyzVRk7zioHdGfDi2rHezmwgT545fa458Sps2BzuoZHvoXyhbJUCknZf7YhgsSgQwRNrKpWBoU6gnGCvhr1BWumhMUbugDt4JDQ2v1vCyAa7LkA4MGzwyFB3QCjpRstHo4EE3RaNoBUyd4fPTidwoEx3C5rVU5CnZ5c3dhGoE7DAcNQvpBaA4Z1G9QqYJ7FxM8EPhQwDWSeCX3tTzjKWUZ8EniCoBHGQXG8rcSTBFQv9aA7aEb9CqKt3PtH2s1meTcoyStaFBbMAxFNfb1aKt1Kk8udp5Wa4KW", headers=headers)
        if r.status_code == 200:
            hotspots.append(r.json())

    print(f"Total Hotspots to process: {len(hotspots)}")

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    yesterday_start = datetime.datetime(now_utc.year, now_utc.month, now_utc.day, tzinfo=datetime.timezone.utc) - datetime.timedelta(days=1)
    yesterday_end = yesterday_start + datetime.timedelta(days=1)
    last_week_start = yesterday_start - datetime.timedelta(days=7)

    results = []
    with ThreadPoolExecutor(max_workers=5) as executor:
        future_to_hotspot = {
            executor.submit(get_hotspot_data, h, yesterday_start, yesterday_end, last_week_start): h
            for h in hotspots
        }
        
        count = 0
        for future in as_completed(future_to_hotspot):
            try:
                res = future.result()
                results.append(res)
            except Exception:
                pass
            count += 1
            if count % 20 == 0:
                print(f"[{count}/{len(hotspots)}] Processed")

    filename = "Replicated_Hotspots_Report.csv"
    print(f"Writing data to {filename}...")
    with open(filename, mode='w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=[
            "Hotspots", "Labels", "Messages", 
            "Yesterday", "24h wk avg", "24h %Δ wk avg", "Last location assertion"
        ])
        writer.writeheader()
        
        results.sort(key=lambda x: (not "Cyan Crane" in x["Hotspots"], x["Hotspots"]))
        
        for row in results:
            if row["Messages"] == int(row["Messages"]):
                row["Messages"] = int(row["Messages"])
            else:
                row["Messages"] = f'{row["Messages"]:.2f}'
                
            row["Yesterday"] = f'{row["Yesterday"]:.2f}' if isinstance(row["Yesterday"], float) else row["Yesterday"]
            row["24h wk avg"] = f'{row["24h wk avg"]:.2f}' if isinstance(row["24h wk avg"], float) else row["24h wk avg"]
            row["24h %Δ wk avg"] = f'{row["24h %Δ wk avg"]:.2f}' if isinstance(row["24h %Δ wk avg"], float) else row["24h %Δ wk avg"]
            writer.writerow(row)

    print("Success. Script complete.")

if __name__ == "__main__":
    t0 = time.time()
    main()
    print(f"Finished in {time.time() - t0:.2f}s")
