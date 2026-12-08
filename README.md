# MeetUp — Find the middle. Find your place.
Python/Flask app: create a group, share the link, everyone drops a location, get 3 distinct meeting points
(Fastest / Fairest / Balanced) plus up to 5 nearby places each.

* Own Dijkstra implementation (`engine.py`) on a grid graph; real road times via OSRM when reachable, Dijkstra fallback otherwise.
* Places from OpenStreetMap Overpass (no API key). OSM has no ratings, so ranking uses proximity, info completeness and category diversity.
* Live updates by 5s polling. Identity = name + secret token per group (no passwords).

## Run locally
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    python app.py          # http://127.0.0.1:5000
    pytest

## Deploy on Render
Push to GitHub → Render → New → Blueprint → pick the repo (`render.yaml` creates web service + Postgres).
