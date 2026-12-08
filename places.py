"""Nearby places from OpenStreetMap (Overpass). OSM has no ratings, so we rank by
proximity + completeness of info and enforce category diversity. Nothing is invented."""
import requests
from engine import haversine

URL = "https://overpass-api.de/api/interpreter"
CATS = {"restaurant": "Restaurant", "fast_food": "Restaurant", "cafe": "Cafe", "ice_cream": "Cafe",
        "cinema": "Cinema", "park": "Park", "garden": "Park", "amusement_arcade": "Arcade",
        "bowling_alley": "Entertainment", "mall": "Shopping"}
_cache = {}


def nearby(lat, lon, radius=1200, limit=5):
    key = (round(lat, 3), round(lon, 3))
    if key in _cache:
        return _cache[key]
    a = f"(around:{radius},{lat},{lon})"
    q = (f'[out:json][timeout:20];(nwr{a}[amenity~"^(restaurant|fast_food|cafe|ice_cream|cinema)$"];'
         f'nwr{a}[leisure~"^(park|garden|amusement_arcade|bowling_alley)$"];nwr{a}[shop=mall];);out center 80;')
    try:
        els = requests.post(URL, data={"data": q}, timeout=25,
                            headers={"User-Agent": "MeetUpApp/1.0"}).json().get("elements", [])
    except Exception:
        return []
    seen, items = set(), []
    for e in els:
        t = e.get("tags", {})
        name = t.get("name")
        c = e.get("center") or e
        if not name or "lat" not in c or name.lower() in seen:
            continue
        kind = t.get("amenity") or t.get("leisure") or "mall"
        cat = CATS.get(kind)
        if not cat:
            continue
        seen.add(name.lower())
        d = haversine((lat, lon), (c["lat"], c["lon"]))
        info = sum(k in t for k in ("opening_hours", "website", "addr:street", "phone")) / 4
        items.append({"name": name, "category": cat, "lat": c["lat"], "lon": c["lon"],
                      "distance_m": round(d), "opening_hours": t.get("opening_hours"),
                      "address": " ".join(filter(None, [t.get("addr:housenumber"), t.get("addr:street")])) or None,
                      "score": 0.7*(1 - min(d, radius)/radius) + 0.3*info,
                      "directions": f"https://www.google.com/maps/dir/?api=1&destination={c['lat']},{c['lon']}"})
    items.sort(key=lambda x: -x["score"])
    picked, used = [], set()
    for it in items:  # pass 1: one per category
        if it["category"] not in used and len(picked) < limit:
            picked.append(it); used.add(it["category"])
    for it in items:  # pass 2: fill remaining
        if it not in picked and len(picked) < limit:
            picked.append(it)
    _cache[key] = picked
    return picked
