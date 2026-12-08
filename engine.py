"""Meeting-point optimisation: own Dijkstra on a road-like grid graph, with
optional real road times from OSRM (falls back to Dijkstra if OSRM is down)."""
import heapq, math, os
import requests

OSRM = os.getenv("OSRM_URL", "https://router.project-osrm.org")
N = 9  # grid is N x N candidate nodes


def haversine(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2-la1)/2)**2 + math.cos(la1)*math.cos(la2)*math.sin((lo2-lo1)/2)**2
    return 12742000 * math.asin(math.sqrt(h))  # metres


def dijkstra(graph, src):
    """graph: {node: [(neighbour, weight), ...]} -> (dist, prev). Unreachable = absent."""
    if src not in graph:
        raise ValueError("source not in graph")
    dist, prev, pq = {src: 0.0}, {}, [(0.0, src)]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, math.inf):
            continue
        for v, w in graph[u]:
            if w < 0:
                raise ValueError("negative weight")
            nd = d + w
            if nd < dist.get(v, math.inf):
                dist[v], prev[v] = nd, u
                heapq.heappush(pq, (nd, v))
    return dist, prev


def path(prev, src, dst):
    if dst != src and dst not in prev:
        return []
    p = [dst]
    while p[-1] != src:
        p.append(prev[p[-1]])
    return p[::-1]


def build_grid(points):
    lats, lons = [p[0] for p in points], [p[1] for p in points]
    pad_la = max((max(lats)-min(lats))*0.2, 0.005)
    pad_lo = max((max(lons)-min(lons))*0.2, 0.005)
    la0, la1, lo0, lo1 = min(lats)-pad_la, max(lats)+pad_la, min(lons)-pad_lo, max(lons)+pad_lo
    coords = {(i, j): (la0+(la1-la0)*i/(N-1), lo0+(lo1-lo0)*j/(N-1))
              for i in range(N) for j in range(N)}
    g = {k: [] for k in coords}
    for (i, j), c in coords.items():
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                k = (i+di, j+dj)
                if k != (i, j) and k in coords:
                    secs = haversine(c, coords[k]) * 1.3 / (30/3.6)  # 30 km/h, 1.3 detour
                    g[(i, j)].append((k, secs))
    return g, coords


def osrm_matrix(points, cands):
    pts = points + cands
    loc = ";".join(f"{p[1]:.6f},{p[0]:.6f}" for p in pts)
    src = ";".join(map(str, range(len(points))))
    dst = ";".join(map(str, range(len(points), len(pts))))
    r = requests.get(f"{OSRM}/table/v1/driving/{loc}",
                     params={"sources": src, "destinations": dst}, timeout=8)
    r.raise_for_status()
    return r.json()["durations"]  # [participant][candidate] seconds or None


def score(times_list, mode):
    tot = [sum(t) for t in times_list]
    mx = [max(t) for t in times_list]
    if mode == "fastest":
        return tot
    if mode == "fairest":
        return mx
    def norm(v):
        lo, hi = min(v), max(v)
        return [0 if hi == lo else (x-lo)/(hi-lo) for x in v]
    n = len(times_list[0])
    avg = [t/n for t in tot]
    return [0.5*a + 0.5*b for a, b in zip(norm(avg), norm(mx))]


def optimize(points, mode="balanced"):
    """points: [(lat, lon)] -> up to 3 distinct options sorted best-first."""
    if len(points) < 2:
        raise ValueError("need at least 2 locations")
    g, coords = build_grid(points)
    keys = list(coords)
    cand = [coords[k] for k in keys]
    matrix, source = None, "dijkstra-grid"
    try:
        m = osrm_matrix(points, cand)
        if all(row and any(x is not None for x in row) for row in m):
            matrix, source = m, "osrm"
    except Exception:
        pass
    if matrix is None:
        matrix = []
        for p in points:
            snap = min(keys, key=lambda k: haversine(p, coords[k]))
            dist, _ = dijkstra(g, snap)
            matrix.append([dist.get(k) for k in keys])
    rows = []
    for c in range(len(keys)):
        t = [matrix[p][c] for p in range(len(points))]
        if any(x is None for x in t):
            continue  # unreachable for someone
        rows.append((c, t))
    if not rows:
        raise ValueError("no reachable meeting points")
    sc = score([t for _, t in rows], mode)
    order = sorted(range(len(rows)), key=lambda i: sc[i])
    diag = haversine(coords[keys[0]], coords[keys[-1]])
    sep = max(300, diag / 5)
    out = []
    for i in order:
        c, t = rows[i]
        if all(haversine(cand[c], (o["lat"], o["lon"])) >= sep for o in out):
            out.append({"lat": cand[c][0], "lon": cand[c][1], "times": [round(x) for x in t],
                        "total": round(sum(t)), "avg": round(sum(t)/len(t)),
                        "max": round(max(t)), "score": round(sc[i], 3), "source": source})
        if len(out) == 3:
            break
    return out
