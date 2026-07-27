import asyncio, json, os, ssl, time, urllib.request
import websockets

API_KEY = os.environ["AISSTREAM_API_KEY"]
INGEST_KEY = os.environ["INGEST_KEY"]
DASHBOARD = "https://acoen-bunkering.pages.dev/api/ingest"

BOXES = [
    [[30.5, 32.0], [32.0, 33.0]],
    [[29.5, 32.2], [31.5, 32.8]],
    [[30.8, 29.5], [31.5, 30.5]],
]

async def listen_once(ships, seconds):
    msgs = 0
    async with websockets.connect(
        "wss://stream.aisstream.io/v0/stream", ssl=ssl.create_default_context()
    ) as ws:
        await ws.send(json.dumps({
            "APIKey": API_KEY,
            "BoundingBoxes": BOXES,
            "FilterMessageTypes": ["PositionReport", "ShipStaticData"],
        }))
        loop = asyncio.get_event_loop()
        end = loop.time() + seconds
        while loop.time() < end:
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=max(1, end - loop.time()))
            except asyncio.TimeoutError:
                break
            except Exception as e:
                print("socket closed early:", repr(e))
                break
            msgs += 1
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            if isinstance(msg, dict) and msg.get("error"):
                print("AISStream says:", msg.get("error"))
            meta = msg.get("MetaData") or {}
            mmsi = str(meta.get("MMSI") or "")
            if not mmsi:
                continue
            rec = ships.setdefault(mmsi, {"mmsi": mmsi})
            name = (meta.get("ShipName") or "").strip()
            if name:
                rec["name"] = name
            if meta.get("latitude"):
                rec["lat"] = meta["latitude"]
            if meta.get("longitude"):
                rec["lon"] = meta["longitude"]
            sd = (msg.get("Message") or {}).get("ShipStaticData") or {}
            if sd.get("ImoNumber"):
                rec["imo"] = str(sd["ImoNumber"])
            if sd.get("Type"):
                rec["type"] = sd["Type"]
            if sd.get("Destination"):
                rec["dest"] = str(sd["Destination"]).strip()
    return msgs

async def collect():
    ships = {}
    total_msgs = 0
    for attempt in range(1, 4):
        print(f"attempt {attempt} connecting to AISStream...")
        try:
            got = await listen_once(ships, 90)
            total_msgs += got
            print(f"attempt {attempt}: received {got} raw messages")
            if got > 0 and len(ships) > 0:
                break
        except Exception as e:
            print(f"attempt {attempt} failed:", repr(e))
        time.sleep(5)
    print(f"debug: total {total_msgs} raw messages, {len(ships)} unique ships")
    return [v for v in ships.values() if v.get("name")]

def deliver(vessels):
    data = json.dumps({"vessels": vessels}).encode()
    req = urllib.request.Request(
        DASHBOARD, data=data, method="POST",
        headers={
            "content-type": "application/json",
            "x-ingest-key": INGEST_KEY,
            "user-agent": "Mozilla/5.0 (compatible; ACO-collector/1.0)",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print("dashboard reply:", r.read().decode())
    except urllib.error.HTTPError as e:
        print("HTTP", e.code, "refusal body:", e.read().decode()[:600])
        raise

if __name__ == "__main__":
    found = asyncio.run(collect())
    print(f"collected {len(found)} vessels")
    deliver(found)
