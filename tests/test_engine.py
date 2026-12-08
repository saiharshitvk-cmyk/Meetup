import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import pytest
import engine


def g():
    return {"A": [("B", 4), ("C", 2)], "B": [("A", 4), ("D", 3)],
            "C": [("A", 2), ("D", 1)], "D": [("B", 3), ("C", 1)], "E": []}


def test_shortest_paths():
    d, p = engine.dijkstra(g(), "A")
    assert d["D"] == 3 and d["B"] == 4 and d["A"] == 0
    assert engine.path(p, "A", "D") == ["A", "C", "D"]


def test_disconnected():
    d, p = engine.dijkstra(g(), "A")
    assert "E" not in d and engine.path(p, "A", "E") == []


def test_invalid():
    with pytest.raises(ValueError):
        engine.dijkstra(g(), "Z")
    with pytest.raises(ValueError):
        engine.dijkstra({"A": [("B", -1)], "B": []}, "A")


def test_modes_and_distinct(monkeypatch):
    def boom(*a):
        raise RuntimeError
    monkeypatch.setattr(engine, "osrm_matrix", boom)
    pts = [(17.40, 78.40), (17.45, 78.55), (17.35, 78.50)]
    for mode in ("fastest", "fairest", "balanced"):
        out = engine.optimize(pts, mode)
        assert 1 <= len(out) <= 3 and out[0]["source"] == "dijkstra-grid"
        for a in out:
            for b in out:
                if a is not b:
                    assert engine.haversine((a["lat"], a["lon"]), (b["lat"], b["lon"])) > 300
    assert engine.optimize(pts, "fastest")[0]["total"] <= engine.optimize(pts, "fairest")[0]["total"]
