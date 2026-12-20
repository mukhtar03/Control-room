import json, math, os, sqlite3, time

PATH = os.getenv("DB_PATH", "data/app.db")
os.makedirs(os.path.dirname(PATH) or ".", exist_ok=True)
TRIAL_DAYS = int(os.getenv("TRIAL_DAYS", "7"))


def _q(sql, args=(), fetch=False):
    c = sqlite3.connect(PATH)
    try:
        c.row_factory = sqlite3.Row
        rows = c.execute(sql, args).fetchall() if fetch else c.execute(sql, args)
        c.commit()
        return rows
    finally:
        c.close()


for stmt in (
    "CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)",
    "CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, goal TEXT, status TEXT, created REAL)",
    "CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT, data TEXT)",
):
    _q(stmt)


def meta_get(k):
    r = _q("SELECT v FROM meta WHERE k=?", (k,), True)
    return r[0]["v"] if r else None


def meta_set(k, v):
    _q("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, str(v)))


def add_run(run_id, goal):
    _q("INSERT INTO runs VALUES(?,?,?,?)", (run_id, goal, "running", time.time()))


def set_status(run_id, status):
    _q("UPDATE runs SET status=? WHERE id=?", (status, run_id))


def add_event(run_id, ev):
    _q("INSERT INTO events(run_id, data) VALUES(?,?)", (run_id, json.dumps(ev)))


def events(run_id):
    return [json.loads(r["data"]) for r in _q("SELECT data FROM events WHERE run_id=? ORDER BY id", (run_id,), True)]


def list_runs(n=8):
    return [dict(r) for r in _q("SELECT id, goal, status, created FROM runs ORDER BY created DESC LIMIT ?", (n,), True)]


def plan():
    first = meta_get("first_seen")
    if not first:
        first = time.time()
        meta_set("first_seen", first)
    left = max(0, math.ceil(TRIAL_DAYS - (time.time() - float(first)) / 86400))
    paid = meta_get("licensed") == "1"
    status = "paid" if paid else ("trial" if left else "expired")
    return {"status": status, "days_left": left, "upgrade_url": os.getenv("UPGRADE_URL", "")}


def activate(key):
    keys = {k.strip() for k in os.getenv("LICENSE_KEYS", "").split(",") if k.strip()}
    if key.strip() and key.strip() in keys:
        meta_set("licensed", "1")
        return True
    return False
