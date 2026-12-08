import json, os, secrets
from flask import Flask, jsonify, request, render_template
from flask_sqlalchemy import SQLAlchemy
from engine import optimize
from places import nearby

app = Flask(__name__)
uri = os.getenv("DATABASE_URL", "sqlite:///meetup.db")
if uri.startswith("postgres://"):
    uri = uri.replace("postgres://", "postgresql://", 1)
app.config["SQLALCHEMY_DATABASE_URI"] = uri
db = SQLAlchemy(app)


class Group(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(16), unique=True, index=True)
    name = db.Column(db.String(80))
    result = db.Column(db.Text)  # JSON of last optimisation


class Member(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey("group.id"), index=True)
    name = db.Column(db.String(40))
    token = db.Column(db.String(64), unique=True)
    lat = db.Column(db.Float)
    lon = db.Column(db.Float)


with app.app_context():
    db.create_all()


def err(msg, code=400):
    return jsonify(error=msg), code


def auth(code):
    g = Group.query.filter_by(code=code).first()
    if not g:
        return None, None
    m = Member.query.filter_by(group_id=g.id, token=request.headers.get("X-Token", "")).first()
    return g, m


def add_member(g, name):
    name = (name or "").strip()[:40]
    if not name:
        return None
    m = Member(group_id=g.id, name=name, token=secrets.token_urlsafe(24))
    db.session.add(m); db.session.commit()
    return m


@app.get("/")
@app.get("/g/<code>")
def index(code=None):
    return render_template("index.html")


@app.post("/api/groups")
def create():
    d = request.get_json(silent=True) or {}
    name = (d.get("name") or "").strip()[:80]
    if not name:
        return err("Group name required")
    g = Group(code=secrets.token_urlsafe(6), name=name)
    db.session.add(g); db.session.commit()
    m = add_member(g, d.get("your_name"))
    if not m:
        return err("Your name required")
    return jsonify(code=g.code, token=m.token), 201


@app.post("/api/groups/<code>/join")
def join(code):
    g = Group.query.filter_by(code=code).first()
    if not g:
        return err("Group not found", 404)
    m = add_member(g, (request.get_json(silent=True) or {}).get("name"))
    return (jsonify(token=m.token), 201) if m else err("Name required")


@app.get("/api/groups/<code>")
def info(code):
    g, m = auth(code)
    if not m:
        return err("Not a member", 403)
    mem = Member.query.filter_by(group_id=g.id).order_by(Member.id).all()
    return jsonify(name=g.name, me=m.id, result=json.loads(g.result) if g.result else None,
                   members=[{"id": x.id, "name": x.name, "lat": x.lat, "lon": x.lon} for x in mem])


@app.route("/api/groups/<code>/location", methods=["POST", "DELETE"])
def location(code):
    g, m = auth(code)
    if not m:
        return err("Not a member", 403)
    if request.method == "DELETE":
        m.lat = m.lon = None
    else:
        d = request.get_json(silent=True) or {}
        try:
            lat, lon = float(d["lat"]), float(d["lon"])
        except (KeyError, TypeError, ValueError):
            return err("lat/lon required")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return err("Invalid coordinates")
        m.lat, m.lon = lat, lon
    db.session.commit()
    return jsonify(ok=True)


@app.post("/api/groups/<code>/optimize")
def run(code):
    g, m = auth(code)
    if not m:
        return err("Not a member", 403)
    mode = (request.get_json(silent=True) or {}).get("mode", "balanced")
    if mode not in ("fastest", "fairest", "balanced"):
        return err("Invalid mode")
    mem = [x for x in Member.query.filter_by(group_id=g.id).order_by(Member.id) if x.lat is not None]
    try:
        opts = optimize([(x.lat, x.lon) for x in mem], mode)
    except ValueError as e:
        return err(str(e))
    for o in opts:
        o["places"] = nearby(o["lat"], o["lon"])
    res = {"mode": mode, "names": [x.name for x in mem], "options": opts, "chosen": None}
    g.result = json.dumps(res); db.session.commit()
    return jsonify(res)


@app.post("/api/groups/<code>/select")
def select(code):
    g, m = auth(code)
    if not m or not g.result:
        return err("Not allowed", 403)
    res = json.loads(g.result)
    i = (request.get_json(silent=True) or {}).get("index")
    if not isinstance(i, int) or not 0 <= i < len(res["options"]):
        return err("Invalid option")
    res["chosen"] = i
    g.result = json.dumps(res); db.session.commit()
    return jsonify(res)


if __name__ == "__main__":
    app.run(debug=True)
