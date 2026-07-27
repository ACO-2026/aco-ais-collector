import json, os, urllib.request, urllib.parse

DL_KEY = os.environ["DATALASTIC_API_KEY"]
INGEST_KEY = os.environ["INGEST_KEY"]
DASHBOARD = "https://acoen-bunkering.pages.dev/api/ingest"

# Egyptian corridor: center points + radius
AREAS = [
    {"name": "Port Said",  "lat": 31.30, "lon": 32.35, "radius": 30},
    {"name": "Suez",       "lat": 29.90, "lon": 32.55, "radius": 30},
    {"name": "Alexandria", "lat": 31.25, "lon": 29.90, "radius": 30},
]

def fetch_area(area):
    params = urllib.parse.urlencode({
        "api-key": DL_KEY,
        "lat": area["lat"],
        "lon": area["lon"],
        "radius": area["radius"],
    })
    url = "https://api.datalastic.com/api/v0/vessel_inradius?" + params
    req = urllib.request.Request(url, headers={"user-agent": "ACO-collector/2.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            body = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        print(f"{area['name']}: HTTP {e.code}:", e.read().decode()[:300])
        return []
    except Exception as e:
        print(f"{area['name']}: failed:", repr(e))
        return []
    data = body.get("data") or {}
    vessels = data.get("vessels") or data if isinstance(data, list) else data.get("vessels") or []
    if not isinstance(vessels, list):
        vessels = []
    print(f"{area['name']}: {len(vessels)} vessels")
    return vessels

def main():
    ships = {}
    for area in AREAS:
        for v in fetch_area(area):
            key = str(v.get("mmsi") or v.get("uuid") or v.get("imo") or "")
            if not key:
                continue
            name = (v.get("name") or "").strip()
            if not name:
                continue
            rec = ships.setdefault(key, {"mmsi": str(v.get("mmsi") or "")})
            rec["name"] = name
            if v.get("imo"):
                rec["imo"] = str(v["imo"])
            if v.get("lat"):
                rec["lat"] = v["lat"]
            if v.get("lon"):
                rec["lon"] = v["lon"]
            if v.get("type"):
                rec["type"] = v["type-specific"]
            if v.get("destination"):
                rec["dest"] = str(v["destination"]).strip()
    result = list(ships.values())
    print(f"collected {len(result)} unique vessels")
    deliver(result)

def deliver(vessels):
    data = json.dumps({"vessels": vessels[:500]}).encode()
    req = urllib.request.Request(
        DASHBOARD, data=data, method="POST",
        headers={
            "content-type": "application/json",
            "x-ingest-key": INGEST_KEY,
            "user-agent": "Mozilla/5.0 (compatible; ACO-collector/2.0)",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print("dashboard reply:", r.read().decode())
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, "refusal body:", e.read().decode()[:600])
        raise

if __name__ == "__main__":
    main()
