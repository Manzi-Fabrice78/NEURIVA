import json, os, re, secrets, sqlite3, time, urllib.parse, urllib.request
from datetime import date, timedelta
from flask import Flask, abort, g, redirect, render_template, request, send_file, session
from werkzeug.security import check_password_hash, generate_password_hash
import chat, model

app = Flask(__name__, template_folder=".", static_folder=None)
app.url_map.redirect_defaults = False
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=20000,
                  SESSION_COOKIE_SECURE=bool(os.getenv("HTTPS")))
if os.getenv("HTTPS"):
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app)
DB = os.getenv("DATABASE", "neuriva.db")
LANGS = {"en": "English", "rw": "Kinyarwanda", "fr": "Français", "sw": "Kiswahili", "es": "Español"}
PAGES = ["home", "assistant", "learn", "memory", "neuro", "family", "research", "knowledge", "settings"]
# Menu drafts in rw, fr, sw, es need fluent review.
NAV = {
    "en": "Home,Assistant,Learn,Memory,Neuro Education,Family,Research,Knowledge,Settings",
    "rw": "Ahabanza,Umufasha,Kwiga,Kwibuka,Ubwonko,Umuryango,Ubushakashatsi,Ubumenyi,Igenamiterere",
    "fr": "Accueil,Assistant,Apprendre,Mémoire,Neuro-éducation,Famille,Recherche,Savoirs,Réglages",
    "sw": "Nyumbani,Msaidizi,Jifunze,Kumbukumbu,Elimu ya ubongo,Familia,Utafiti,Maarifa,Mipangilio",
    "es": "Inicio,Asistente,Aprender,Memoria,Neuroeducación,Familia,Investigación,Conocimiento,Ajustes",
}
SEED = [
    ("Brain basics", "How the brain is organised", "Connected brain regions work together. The cerebrum supports thinking and movement, the cerebellum coordination, and the brainstem breathing and heart rate. Neurons pass signals.", "https://www.ninds.nih.gov/publications/know-your-brain-brain-basics"),
    ("Neurological education", "Understanding epilepsy", "Epilepsy is a long-term brain condition involving repeated seizures. It is not contagious. Seek urgent help if a seizure lasts over 5 minutes, repeats without recovery, or causes injury or breathing trouble.", "https://www.who.int/news-room/fact-sheets/detail/epilepsy"),
    ("Neurological education", "Looking after brain health", "Brain health covers thinking, emotions, behaviour and movement across life. Ask a qualified professional about changes that concern you.", "https://www.who.int/health-topics/brain-health"),
]

def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close(_):
    if "db" in g: g.db.close()

def init():
    with sqlite3.connect(DB) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT UNIQUE, pw TEXT);
        CREATE TABLE IF NOT EXISTS plans(id INTEGER PRIMARY KEY, user INTEGER REFERENCES users ON DELETE CASCADE, topic TEXT, title TEXT, explanation TEXT, question TEXT, answer TEXT, day TEXT, confidence TEXT);
        CREATE TABLE IF NOT EXISTS cards(id INTEGER PRIMARY KEY, user INTEGER REFERENCES users ON DELETE CASCADE, front TEXT, back TEXT, due TEXT, gap INTEGER DEFAULT 0, archived INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS articles(id INTEGER PRIMARY KEY, cat TEXT, title TEXT, body TEXT, url TEXT);
        CREATE TABLE IF NOT EXISTS models(user INTEGER PRIMARY KEY REFERENCES users ON DELETE CASCADE, w TEXT);
        CREATE TABLE IF NOT EXISTS preds(user INTEGER REFERENCES users ON DELETE CASCADE, p REAL, y INTEGER);
        CREATE TABLE IF NOT EXISTS results(user INTEGER REFERENCES users ON DELETE CASCADE, test TEXT, score INTEGER, day TEXT);
        CREATE TABLE IF NOT EXISTS events(name TEXT, day TEXT);""")
        for column in ("last TEXT", "ok INTEGER DEFAULT 0", "fail INTEGER DEFAULT 0"):
            try: c.execute(f"ALTER TABLE cards ADD COLUMN {column}")
            except sqlite3.OperationalError: pass  # column already exists
        if not c.execute("SELECT 1 FROM articles").fetchone():
            c.executemany("INSERT INTO articles(cat,title,body,url) VALUES(?,?,?,?)", SEED)
        with open("knowledge.txt", encoding="utf-8") as file:
            for line in file:
                cat, title, body = (part.strip() for part in line.split("|", 2))
                if not c.execute("SELECT 1 FROM articles WHERE title=?", (title,)).fetchone():
                    c.execute("INSERT INTO articles(cat,title,body,url) VALUES(?,?,?,'')", (cat, title, body))

def q(sql, *args):
    with db() as c:
        return c.execute(sql, args).fetchall()

def weights(user):
    row = q("SELECT w FROM models WHERE user=?", user)
    return json.loads(row[0]["w"]) if row else model.START

def log(name):
    q("INSERT INTO events VALUES(?,?)", name, str(date.today()))

hits = {}
def limit(kind, n=10):
    key = (kind, request.remote_addr)
    hits[key] = [t for t in hits.get(key, []) if time.time() - t < 60] + [time.time()]
    if len(hits[key]) > n: abort(429)

def fetch(url, data=None, headers={}):
    with urllib.request.urlopen(urllib.request.Request(url, data, headers), timeout=30) as r:
        return r.read().decode()

def ncbi(tool, **args):
    return fetch(f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/{tool}.fcgi?db=pubmed&" + urllib.parse.urlencode(args))

def act(page, f, user):
    ctx = {}
    today = date.today()
    if page in ("learn", "memory") and not user: abort(403)
    a = f.get("action")
    if a == "lang" and f.get("lang") in LANGS:
        session["lang"] = f["lang"]
    elif a in ("login", "register"):
        limit("login", 5)
        name, pw = f.get("name", "").strip(), f.get("password", "")
        if not re.fullmatch(r"\w{3,30}", name) or len(pw) < 8:
            return {"error": "Use 3 to 30 letters or numbers and a password of at least 8 characters."}
        if a == "register":
            try: q("INSERT INTO users(name,pw) VALUES(?,?)", name, generate_password_hash(pw))
            except sqlite3.IntegrityError: return {"error": "That username is taken."}
        row = q("SELECT * FROM users WHERE name=?", name)
        if not row or not check_password_hash(row[0]["pw"], pw): return {"error": "Wrong username or password."}
        session["user"] = row[0]["id"]
        ctx["notice"] = "Signed in."
    elif a == "logout":
        session.clear()
    elif a == "delete_account" and user:
        q("DELETE FROM users WHERE id=?", user); session.clear()
        ctx["notice"] = "Account and its data deleted."
    elif a == "ask":
        text = f.get("text", "").strip()[:300]
        if text:
            ctx["answer"], session["topic"], ctx["source"] = chat.reply_all(text, session.get("topic"))
            ctx["asked"] = text; log("question")
    elif a == "plan":
        topic = f.get("topic", "").strip()[:200]
        rows = [[p.strip()[:500] for p in line.split("|", 1)] for line in f.get("points", "").splitlines() if "|" in line]
        rows = [r for r in rows if all(r)][:8]
        if not topic or not rows: return {"error": "Enter a topic and at least one line written as: question | answer"}
        for i, (question, answer) in enumerate(rows):
            q("INSERT INTO plans(user,topic,title,explanation,question,answer,day) VALUES(?,?,?,?,?,?,?)", user, topic, f"Session {i + 1}", "", question, answer, str(today + timedelta(i * 2)))
        log("plan")
    elif a == "complete" and f.get("confidence") in ("low", "medium", "high"):
        q("UPDATE plans SET confidence=? WHERE id=? AND user=?", f["confidence"], f.get("id"), user); log("session")
    elif a == "delete_plan":
        q("DELETE FROM plans WHERE topic=? AND user=?", f.get("topic"), user)
    elif a in ("add_card", "edit_card"):
        front, back = f.get("front", "").strip()[:500], f.get("back", "").strip()[:500]
        if not front or not back: return {"error": "Enter a question and an answer."}
        if a == "add_card": q("INSERT INTO cards(user,front,back,due) VALUES(?,?,?,?)", user, front, back, str(today))
        else: q("UPDATE cards SET front=?, back=? WHERE id=? AND user=?", front, back, f.get("id"), user)
    elif a in ("forgot", "remembered"):
        for c in q("SELECT * FROM cards WHERE id=? AND user=?", f.get("id"), user):
            w, got = weights(user), a == "remembered"
            if c["last"]:  # learn only when there is an earlier review to measure from
                days = (today - date.fromisoformat(c["last"])).days
                q("INSERT INTO preds VALUES(?,?,?)", user, model.predict(w, days, c["ok"], c["fail"]), int(got))
                w = model.learn(w, days, c["ok"], c["fail"], got)
                q("INSERT OR REPLACE INTO models VALUES(?,?)", user, json.dumps(w))
            ok, fail = c["ok"] + got, c["fail"] + (not got)
            gap = model.next_gap(w, ok, fail) if got else 1
            q("UPDATE cards SET ok=?, fail=?, last=?, gap=?, due=? WHERE id=?", ok, fail, str(today), gap, str(today + timedelta(gap)), c["id"])
            log("review")
    elif a == "archive":
        q("UPDATE cards SET archived=1-archived WHERE id=? AND user=?", f.get("id"), user)
    elif a == "delete_card":
        q("DELETE FROM cards WHERE id=? AND user=?", f.get("id"), user)
    elif a == "search":
        limit("research")
        term = f.get("term", "").strip()[:300]
        ctx["link"] = "https://pubmed.ncbi.nlm.nih.gov/?term=" + urllib.parse.quote(term)
        try:
            extra = {"datetype": "pdat", "mindate": f["year"], "maxdate": "3000"} if re.fullmatch(r"\d{4}", f.get("year", "")) else {}
            ids = json.loads(ncbi("esearch", term=term, retmax=5, retmode="json", sort="relevance", **extra))["esearchresult"]["idlist"]
            info = json.loads(ncbi("esummary", id=",".join(ids), retmode="json"))["result"] if ids else {}
            ctx["results"] = [info[i] | {"uid": i} for i in ids]
        except Exception:
            ctx["error"] = "Live search failed. Use the PubMed search link."
    elif a == "admin":
        limit("admin", 5)
        real = os.getenv("ADMIN_PASSWORD")
        if real and secrets.compare_digest(f.get("password", "").encode(), real.encode()): session["admin"] = True
        else: return {"error": "Wrong admin password."}
    elif a in ("save_article", "delete_article"):
        if not session.get("admin"): abort(403)
        if a == "delete_article": q("DELETE FROM articles WHERE id=?", f.get("id"))
        elif f.get("url", "").startswith("https://") and f.get("title") and f.get("body"):
            q("INSERT INTO articles(cat,title,body,url) VALUES(?,?,?,?)", f.get("cat"), f["title"], f["body"], f["url"])
        else: return {"error": "Add a title, text and an https source link."}
    return ctx

@app.route("/", defaults={"page": "home"}, methods=["GET", "POST"])
@app.route("/<page>", methods=["GET", "POST"])
def view(page):
    if page not in PAGES + ["admin"]: abort(404)
    ctx = {}
    if request.method == "POST":
        if not secrets.compare_digest(request.form.get("csrf", "").encode(), session.get("csrf", "-").encode()): abort(400)
        try:
            ctx = act(page, request.form, session.get("user"))
        except (OSError, KeyError, ValueError, AttributeError, TypeError) as e:
            app.logger.error("request failed: %s", type(e).__name__)
            ctx = {"error": "This service is unavailable or not set up. Try again later."}
    session.setdefault("csrf", secrets.token_hex(16))
    user, lang = session.get("user"), session.get("lang", "en")
    term = request.args.get("find", "")
    w = weights(user)
    memory = {}
    for c in q("SELECT * FROM cards WHERE user=? AND last IS NOT NULL", user):
        days = (date.today() - date.fromisoformat(c["last"])).days
        memory[c["id"]] = {"now": round(100 * model.predict(w, days, c["ok"], c["fail"])), "curve": model.curve(w, c["ok"], c["fail"])}
    score = q("SELECT COUNT(*) n, AVG((p-y)*(p-y)) brier FROM preds WHERE user=?", user)[0]
    return render_template("index.html", memory=memory, score=score, page=page, user=user, lang=lang, langs=LANGS, term=term,
        nav=list(zip(PAGES, NAV[lang].split(","))), today=str(date.today()),
        plans=q("SELECT * FROM plans WHERE user=? ORDER BY topic, day", user),
        cards=q("SELECT * FROM cards WHERE user=? ORDER BY due", user),
        articles=q("SELECT * FROM articles WHERE title||body||cat LIKE ?", f"%{term}%"),
        stats=q("SELECT name, COUNT(*) n FROM events GROUP BY name") if session.get("admin") else [], **ctx)

TESTS = {
    "reaction": {"name": "Reaction time", "unit": "ms", "low": 80, "high": 3000, "best": min, "about": "Lower is faster. Your screen and touch delay are included."},
    "stroop": {"name": "Stroop effect", "unit": "ms", "low": -3000, "high": 5000, "best": min, "about": "Extra time on clashing words. A smaller number means less interference this time."},
    "span": {"name": "Memory span", "unit": "digits", "low": 0, "high": 15, "best": max, "about": "The longest sequence you recalled. Chunking digits can help."},
}

@app.get("/lab")
def lab():
    user = session.get("user")
    session.setdefault("csrf", secrets.token_hex(16))
    data = {}
    for key, info in TESTS.items():
        scores = [r["score"] for r in q("SELECT score FROM results WHERE user=? AND test=? ORDER BY rowid", user, key)]
        top = max([abs(s) for s in scores] + [1])
        data[key] = {"scores": scores, "bars": [round(95 * max(s, 0) / top) for s in scores[-10:]],
                     "best": info["best"](scores) if scores else None,
                     "average": round(sum(scores) / len(scores)) if scores else None}
    return render_template("lab.html", user=user, tests=TESTS, data=data)

@app.post("/lab/save")
def save_result():
    user, f = session.get("user"), request.form
    if not secrets.compare_digest(f.get("csrf", "").encode(), session.get("csrf", "-").encode()): abort(400)
    if not user: abort(403)
    test, score = f.get("test"), f.get("score", type=int)
    if test not in TESTS or score is None or not TESTS[test]["low"] <= score <= TESTS[test]["high"]: abort(400)
    q("INSERT INTO results VALUES(?,?,?,?)", user, test, score, str(date.today()))
    return {"ok": True}

@app.get("/style.css")
def css():
    return send_file("style.css")

@app.get("/health")
def health():
    return {"ok": True}

init()
if __name__ == "__main__":
    app.run(port=int(os.getenv("PORT", 3000)))
