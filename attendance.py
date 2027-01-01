#!/usr/bin/env python3
"""تحدي رجال الفجر - attendance tracker: data.json -> attendance.html

  attendance.py init seed.tsv        # id<TAB>name<TAB>count
  attendance.py add day.txt [DATE]   # pasted daily list; +1 for every name in it (DATE = YYYY-MM-DD)
  attendance.py undo                 # revert the last 'add'
  attendance.py remove ID [ID...]    # delete people and renumber 1..N
  attendance.py build                # regenerate attendance.html
  attendance.py sync [CSV]           # recount everything from the Google Sheet (env SHEET_ID) and build
"""
import json, os, re, sys, html, datetime, pathlib, base64

HERE = pathlib.Path(__file__).resolve().parent
DATA = HERE / "data.json"
OUT = HERE / "index.html"
TOTAL = 40
PER_PAGE = 1000   # names per page (1000 = everything on one page)
DAYS_AR = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


ORD1 = ["", "الأول", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن", "التاسع", "العاشر"]
ORD_UNITS = ["", "الحادي", "الثاني", "الثالث", "الرابع", "الخامس", "السادس", "السابع", "الثامن", "التاسع"]
TENS = {2: "العشرون", 3: "الثلاثون", 4: "الأربعون"}


def ordinal(n):
    """Masculine Arabic ordinal for اليوم, 1..49."""
    if n <= 10:
        return ORD1[n]
    t, u = divmod(n, 10)
    if t == 1:
        return ORD_UNITS[u] + " عشر"
    return TENS[t] if u == 0 else f"{ORD_UNITS[u]} و{TENS[t]}"


def norm(name):
    s = re.sub(r"[ً-ْـ]", "", name)          # tashkeel, tatweel
    s = re.sub(r"[أإآ]", "ا", s).replace("ة", "ه").replace("ى", "ي")
    return " ".join(s.split())


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def save(d):
    DATA.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def parse_names(text):
    """Accept the pasted table (id, name, phone, ...) or a plain one-name-per-line list."""
    names = []
    for line in text.splitlines():
        cols = [c.strip() for c in line.split("\t") if c.strip()]
        if not cols:
            continue
        if cols[0].isdigit() and len(cols) > 1:
            cols = cols[1:]
        name = cols[0]
        if "الاسم" in name or not re.search(r"[؀-ۿ]", name):
            continue                                       # header / junk
        names.append(name)
    return names


def cmd_init(path):
    members = []
    for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            i, name, count = line.split("\t")
            members.append({"id": int(i), "name": name.strip(), "count": int(count)})
    save({"total": TOTAL, "days_before_history": max(m["count"] for m in members),
          "members": members, "history": []})


def cmd_add(path, date=None):
    d = load()
    date = date or datetime.date.today().isoformat()
    by_key = {}
    for m in d["members"]:
        by_key.setdefault(norm(m["name"]), []).append(m)
    seen, touched, added, dupes = set(), [], [], []
    for name in parse_names(pathlib.Path(path).read_text(encoding="utf-8")):
        k = norm(name)
        if k in seen:
            dupes.append(name)
            continue
        seen.add(k)
        if k in by_key:
            m = by_key[k][0]          # same name twice in data -> first entry
        else:
            m = {"id": max(x["id"] for x in d["members"]) + 1, "name": name, "count": 0}
            d["members"].append(m)
            by_key[k] = [m]
            added.append(m["id"])
        m["count"] += 1
        touched.append(m["id"])
    d["history"].append({"date": date, "present": touched, "added": added})
    save(d)
    print(f"{date}: {len(touched)} present, {len(added)} new")
    for i in added:
        print("  new:", next(m["name"] for m in d["members"] if m["id"] == i))
    for n in dupes:
        print("  listed twice (counted once):", n)


def cmd_undo():
    d = load()
    if not d["history"]:
        sys.exit("nothing to undo")
    h = d["history"].pop()
    for m in d["members"]:
        if m["id"] in h["present"]:
            m["count"] -= 1
    d["members"] = [m for m in d["members"] if m["id"] not in h["added"]]
    save(d)
    print("undid", h["date"])


def renumber(d):
    """Close gaps so numbers run 1..N in their current order (history follows)."""
    remap = {m["id"]: i for i, m in enumerate(sorted(d["members"], key=lambda m: m["id"]), 1)}
    for m in d["members"]:
        m["id"] = remap[m["id"]]
    for h in d["history"]:
        h["present"] = [remap[i] for i in h["present"] if i in remap]
        h["added"] = [remap[i] for i in h["added"] if i in remap]


def cmd_remove(*ids):
    d = load()
    ids = {int(i) for i in ids}
    for m in d["members"]:
        if m["id"] in ids:
            print("removed", m["id"], m["name"])
    d["members"] = [m for m in d["members"] if m["id"] not in ids]
    renumber(d)
    save(d)


START = datetime.date(2026, 11, 28)        # day 1 of the challenge
ALIASES = {
    "تيم محلص عمرو مخلص عمرو": "تيم مخلص عمرو",
    "عدي محلص عمرو محلص عمرو": "عدي مخلص عمرو",
    "ورد حمزة": "ورد حمزة خطيب", "ورد فراس سرحان سرحان": "ورد فراس سرحان", "امير عمار عابد": "أمير عمار عابد",
    "جود تميم خليليه": "جود تميم خليلية",
    "محمد احمد غزا له": "محمد أحمد غزالة",
    "ادم مفلح": "آدم مفلح سرحان",
    "ربان محمود سرحان": "ريان علاء سرحان",
    "إلياس طلال خطيب": "الياس طلال عباس","احمد غمبض": "أحمد غميض", "آدم خطيب": "آدم حمزة خطيب",
           "عبدالحي محمد مطران": "عبد الحي محمد مطران",
           "عاطف هيثم عاطف": "عاطف هيثم عثمان",
           "عبد الحي مطربان": "عبد الحي محمد مطران", "عباس علي صالح": "عباس علي علي الصالح",
           "عمار احمد عتمان": "عمار أحمد عثمان", "عبد محمد عثمان": "عبد الرحمن محمد عثمان", "جود خطيب": "جود علاء خطيب",
           "عظي مخلص عمرو مخلص عمرو": "عدي مخلص عمرو"}      # sheet spelling -> known name
# days removed by hand (wrong rows in the sheet), applied after MANUAL
EXCLUDE = [("2026-11-28", "يحيى حسن حمدان")]
# past wheel winners: still shown on the wheel (greyed with a trophy) but cannot be drawn again
WINNERS = ["أحمد خالد خطيب", "رواد حسام خطيب", "ريان علاء سرحان", "عمار أحمد عثمان", "مجد ريان مروات"]
MANUAL = [("2026-11-30", "عبيدة خليلية"), ("2026-12-01", "خطاب خالد خطيب"),
          ("2026-11-29", "يحيى حسن حمدان"), ("2026-11-30", "يحيى حسن حمدان"),
          ("2026-11-29", "ورد حمزة خطيب"), ("2026-12-02", "ورد حمزة خطيب"),
          ("2026-12-01", "عدي مخلص عمرو"), ("2026-12-02", "عدي مخلص عمرو"), ("2026-12-03", "عدي مخلص عمرو"),
          ("2026-11-28", "محمد زهير نجم"), ("2026-11-29", "محمد زهير نجم"),
          ("2026-11-28", "سيف زهير نجم"), ("2026-11-29", "سيف زهير نجم"),
          ("2026-12-01", "علي خالد وير"), ("2026-12-02", "علي خالد وير"), ("2026-12-03", "علي خالد وير"), ("2026-12-09", "علي خالد وير"), ("2026-12-12", "علي خالد وير")]     # attendance added by hand (date, name), kept across syncs


def today_local():
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("Asia/Jerusalem")
    except ImportError:                       # python < 3.9: winter time is UTC+2
        tz = datetime.timezone(datetime.timedelta(hours=2))
    return datetime.datetime.now(tz).date()


def sheet_rows(src):
    """Yield (date, "HH:MM" or "", full name) for every confirmed, non-cancelled row."""
    import csv, io, urllib.request
    if src:
        text = pathlib.Path(src).read_text(encoding="utf-8")
    else:
        url = f"https://docs.google.com/spreadsheets/d/{os.environ['SHEET_ID']}/export?format=csv"
        text = urllib.request.urlopen(url, timeout=60).read().decode("utf-8")
    rows = list(csv.reader(io.StringIO(text)))
    head = [norm(c) for c in rows[0]] if rows else []

    def col(*keys, default):
        for i, h in enumerate(head):
            if any(norm(k) in h for k in keys):
                return i
        return default
    c_first = col("الاسم الشخصي", default=1)
    c_father = col("اسم الاب", default=None)
    c_fam = col("العائله", default=2)
    c_ok = col("تاكيد", default=4)
    for r in rows[1:]:
        r += [""] * 12
        m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})", r[0].strip())
        if not m or not r[c_ok].strip() or any("ملغي" in c for c in r):
            continue
        date = datetime.date(int(m[3]), int(m[2]), int(m[1]))
        first, fam = " ".join(r[c_first].split()), " ".join(r[c_fam].split())
        father = " ".join(r[c_father].split()).strip("—–-_. ") if c_father is not None else ""
        if father and not norm(first).endswith(norm(father)):
            first = f"{first} {father}"
        full = first if not fam or norm(first).endswith(norm(fam)) else f"{first} {fam}"
        t = re.search(r"\s(\d{1,2}):(\d{2})", r[0])
        yield date, (f"{int(t[1]):02d}:{t[2]}" if t else ""), full


def matcher(members):
    exact = {norm(m["name"]): m["id"] for m in members}
    def fuzzy(k):
        st = k.split()
        hits = [i for kn, i in exact.items()
                if (kt := kn.split())[0] == st[0] and kt[-1] == st[-1]
                and (set(kt) <= set(st) or set(st) <= set(kt))]
        return hits[0] if len(hits) == 1 else None
    # alias targets may since have gained a father name, so resolve them like any name
    alias = {norm(k): exact.get(norm(v)) or fuzzy(norm(v)) for k, v in ALIASES.items()}

    def lev(a, b):
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
            prev = cur
        return prev[-1]

    def typo(k):
        """Unique known name within 2 letter edits (spaces ignored): عتمان/عثمان, الحلبم/الحليم."""
        a = k.replace(" ", "")
        ds = sorted((lev(a, kn.replace(" ", "")), i) for kn, i in exact.items())
        if ds and ds[0][0] <= 2 and (len(ds) == 1 or ds[1][0] >= ds[0][0] + 2):
            return ds[0][1]
        return None

    def match(name):
        k = norm(name)
        if k in exact:
            return exact[k]
        if alias.get(k):
            return alias[k]
        return fuzzy(k) or typo(k)
    return match


def complete_names(members, seen):
    """Lengthen a member's name to 'name father family' when the sheet has it (keeps our spelling)."""
    taken = {norm(m["name"]) for m in members}
    for m in members:
        if m.get("full"):                 # completed once already: don't keep growing on typos
            continue
        mine = norm(m["name"]).split()
        own = dict(zip(mine, m["name"].split()))
        longer, votes = {}, {}
        for n in seen.get(m["id"], ()):
            toks = norm(n).split()
            if set(mine) < set(toks) and toks[0] == mine[0] and toks[-1] == mine[-1]:
                k = " ".join(toks)
                longer[k] = " ".join(own.get(t, w) for t, w in zip(toks, n.split()))
                votes[k] = votes.get(k, 0) + 1
        if not longer:
            continue
        rank = sorted(votes, key=lambda k: (-votes[k], len(k.split())))
        best = rank[0]
        clash = any(not (set(a.split()) <= set(b.split()) or set(b.split()) <= set(a.split()))
                    for a in votes for b in votes)       # two different fathers -> two people?
        tie = clash or len(rank) > 1 and (votes[rank[1]], len(rank[1].split())) == (votes[best], len(best.split()))
        if tie or best in taken:
            print(f"  name not completed (ambiguous): {m['name']} <- {sorted(longer.values())}")
            continue
        top = [best]
        print(f"  name completed: #{m['id']} {m['name']} -> {longer[top[0]]}")
        taken.discard(norm(m["name"]))
        m["name"] = longer[top[0]]
        m["full"] = True
        taken.add(top[0])


def cmd_sync(src=None):
    d = load()
    today = today_local()
    last_day = min(START + datetime.timedelta(days=d["total"] - 1), today)
    match = matcher(d["members"])
    days, times, unknown, seen = {}, {}, {}, {}
    ALIAS_KEYS = {norm(k) for k in ALIASES}
    for date, tm, name in sheet_rows(src):
        if not (START <= date <= last_day):
            continue
        i = match(name)
        if i is None:
            unknown.setdefault(name, set()).add(date)
        else:
            if norm(name) not in ALIAS_KEYS:         # aliased typos must not rename the member
                seen.setdefault(i, []).append(name)
            days.setdefault(date, set()).add(i)
            tt = times.setdefault(date, {})
            if tm and (str(i) not in tt or tm < tt[str(i)]):
                tt[str(i)] = tm
    for ds, name in MANUAL:
        date, i = datetime.date.fromisoformat(ds), match(name)
        if i is None:
            print("  manual entry not matched:", name, ds)
        elif START <= date <= last_day:
            days.setdefault(date, set()).add(i)
    for ds, name in EXCLUDE:
        date, i = datetime.date.fromisoformat(ds), match(name)
        days.get(date, set()).discard(i)
        times.get(date, {}).pop(str(i), None)
    for m in d["members"]:
        m["count"] = sum(m["id"] in ids for ids in days.values())
    complete_names(d["members"], seen)
    n_days = (last_day - START).days + 1
    d["days_before_history"] = 0
    d["history"] = [{"date": (START + datetime.timedelta(days=k)).isoformat(),
                     "present": sorted(days.get(START + datetime.timedelta(days=k), ())), "added": [],
                     "times": times.get(START + datetime.timedelta(days=k), {})}
                    for k in range(n_days)]
    save(d)
    print(f"synced up to {last_day} (day {n_days}/{d['total']})")
    for name, ds in sorted(unknown.items()):
        print("  not on the list (ignored):", name, ", ".join(x.isoformat() for x in sorted(ds)))
    cmd_build()


def cmd_gallery(*paths):
    """Copy banner pictures (banner-dayN.jpg) into gallery/, resized for the web, then rebuild."""
    from PIL import Image
    (HERE / "gallery").mkdir(exist_ok=True)
    for p in paths:
        p = pathlib.Path(p)
        im = Image.open(p).convert("RGB")
        im.thumbnail((1600, 900))
        im.save(HERE / "gallery" / p.name, quality=82, optimize=True, progressive=True)
        print("added", p.name)
    cmd_build()


def data_uri(path, mime):
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()


def cmd_build():
    d = load()
    total = d["total"]
    day = d.get("days_before_history", 0) + len(d["history"])
    members = sorted(d["members"], key=lambda m: m["id"])
    last = d["history"][-1] if d["history"] else None
    present_last = set(last["present"]) if last else set()
    date = datetime.date.fromisoformat(last["date"]) if last else datetime.date.today()
    visits = {}
    for k, h in enumerate(d["history"], d.get("days_before_history", 0) + 1):
        for i in h["present"]:
            visits.setdefault(i, []).append([k, h["date"], h.get("times", {}).get(str(i), "")])
    rows = []
    for m in members:
        pct = 100 * m["count"] / total
        star = '<span class="today" title="حضر اليوم">✦</span>' if m["id"] in present_last else ""
        rows.append(
            f'<li data-id="{m["id"]}" data-n="{html.escape(norm(m["name"]))}" data-k="{m["count"]}" tabindex="0">'
            f'<span class="id">{m["id"]}</span>'
            f'<span class="name">{html.escape(m["name"])}{star}</span>'
            f'<span class="cnt">{m["count"]}/{total}</span>'
            f'<span class="bar"><i style="width:{pct:.2f}%"></i></span></li>')
    gal = []
    for f in sorted((HERE / "gallery").glob("banner-day*.jpg"), key=lambda f: int(re.sub(r"\D", "", f.stem))):
        k = int(re.sub(r"\D", "", f.stem))
        dd = START + datetime.timedelta(days=k - 1)
        cap = f"اليوم {ordinal(k)} – {DAYS_AR[dd.weekday()]} {dd.day}.{dd.month}.{dd.year}"
        gal.append(f'<figure><a href="gallery/{f.name}" data-cap="{cap}"><img src="gallery/{f.name}" alt="{cap}" loading="lazy"></a>'
                   f'<figcaption>{cap}</figcaption></figure>')
    gallery = ('<section class="panel galp"><h3 class="gold">صور أيام التحدي</h3>'
               '<p class="hint">اضغط على الصورة لتكبيرها</p><div class="gal">' + "".join(gal) + '</div></section>') if gal else ""
    byname = {norm(m["name"]): m["id"] for m in members}
    win_ids = []
    for n in WINNERS:
        if norm(n) in byname:
            win_ids.append(byname[norm(n)])
        else:
            print("  winner not found:", n)
    page = TEMPLATE.format(
        winners=json.dumps(win_ids),
        gallery=gallery,
        bg=data_uri(HERE / "mosque.jpg", "image/jpeg"),
        logo=data_uri(HERE / "logo-small.webp", "image/webp"),
        dayword=ordinal(day),
        visits=json.dumps(visits, separators=(",", ":")),
        daydata=json.dumps([[k, h["date"], sorted(([i, h.get("times", {}).get(str(i), "")] for i in h["present"]), key=lambda x: (x[1] or "99", x[0]))]
                            for k, h in enumerate(d["history"], d.get("days_before_history", 0) + 1)], separators=(",", ":")),
        ords=json.dumps([ordinal(k) for k in range(total + 1)], ensure_ascii=False),
        rows="\n".join('<ul class="page">' + "\n".join(rows[i:i + PER_PAGE]) + '</ul>'
                        for i in range(0, len(rows), PER_PAGE)), total=total, day=day,
        date=f"{DAYS_AR[date.weekday()]} {date.day}.{date.month}.{date.year}")
    OUT.write_text(page, encoding="utf-8")
    print(f"wrote {OUT} (day {day}/{total}, {len(members)} names)")


CORNER = ('<svg viewBox="0 0 100 100" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.6">'
          '<path d="M4 96V4h92"/><path d="M12 96V12h84" stroke-width=".8"/>'
          '<path d="M12 60c18 0 30-12 30-30 0-10-8-16-15-12s-4 16 6 14"/>'
          '<path d="M60 12c0 18-12 30-30 30-10 0-16-8-12-15s16-4 14 6"/>'
          '<circle cx="12" cy="12" r="3.2" fill="currentColor"/></g></svg>')

TEMPLATE = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<meta name="darkreader-lock">
<title>رجال الفجر</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Tajawal:wght@400;500;700;800;900&display=swap" rel="stylesheet">
<style>
:root{{color-scheme:dark;--navy:#0d1830;--gold:#d9a93a;--gold2:#f6dc8a;--gold3:#a87818;--ink:#f4f1e8;--mute:#b9c1d6;--track:rgba(255,255,255,.12)}}
*{{box-sizing:border-box}}
html,body{{margin:0}}
body{{color:var(--ink);font-family:Tajawal,system-ui,sans-serif;line-height:1.4;background:var(--navy);min-height:100vh}}
.sky{{position:fixed;inset:0;z-index:-1;overflow:hidden;
 background:linear-gradient(180deg,#0a1328 0%,#13224a 45%,#22305a 68%,#7a4a32 88%,#d9813a 100%)}}
.sky::before{{content:"";position:absolute;inset:0;opacity:.9;
 background-image:radial-gradient(1.5px 1.5px at 8% 12%,#fff,transparent),radial-gradient(1px 1px at 22% 30%,#fff,transparent),
 radial-gradient(2px 2px at 35% 8%,#fff,transparent),radial-gradient(1px 1px at 48% 22%,#fff,transparent),
 radial-gradient(1.5px 1.5px at 63% 14%,#fff,transparent),radial-gradient(1px 1px at 72% 34%,#fff,transparent),
 radial-gradient(2px 2px at 86% 9%,#fff,transparent),radial-gradient(1px 1px at 93% 26%,#fff,transparent),
 radial-gradient(1px 1px at 15% 45%,#fff,transparent),radial-gradient(1.5px 1.5px at 80% 48%,#fff,transparent)}}
.sky .mosque{{position:absolute;inset:0;background:url({bg}) center/cover no-repeat;
 opacity:.5;filter:saturate(.75) sepia(.3) brightness(.7) blur(1.5px);
 -webkit-mask-image:linear-gradient(to bottom,transparent 0%,rgba(0,0,0,.35) 25%,#000 70%);mask-image:linear-gradient(to bottom,transparent 0%,rgba(0,0,0,.35) 25%,#000 70%)}}
.sky::after{{content:"";position:absolute;inset:0;background:radial-gradient(120% 40% at 50% 100%,rgba(255,150,60,.35),transparent 70%)}}
.frame{{position:relative;max-width:1240px;margin:14px auto;padding:30px 20px 36px;border:1.5px solid rgba(217,169,58,.75);border-radius:6px;min-height:calc(100vh - 28px)}}
.frame::before{{content:"";position:absolute;inset:6px;border:1px solid rgba(217,169,58,.35);border-radius:4px;pointer-events:none}}
.corner{{position:absolute;width:clamp(40px,8vw,90px);color:var(--gold);pointer-events:none}}
.corner svg{{display:block;width:100%}}
.c1{{top:10px;right:10px;transform:scaleX(-1)}} .c2{{top:10px;left:10px}}
.c3{{bottom:10px;right:10px;transform:scale(-1,-1)}} .c4{{bottom:10px;left:10px;transform:scaleY(-1)}}
header{{text-align:center}}
.dayribbon{{display:inline-flex;align-items:center;gap:clamp(10px,2vw,16px);margin:4px 0 10px;padding:6px clamp(18px,4vw,30px) 6px 8px;border-radius:999px;
 background:rgba(10,19,40,.35);border:2px solid var(--gold);box-shadow:0 0 0 4px rgba(217,169,58,.18),0 10px 28px rgba(0,0,0,.35)}}
.dnum{{display:grid;place-items:center;width:clamp(42px,8vw,58px);height:clamp(42px,8vw,58px);border-radius:50%;
 background:radial-gradient(circle at 35% 30%,#fff3c2,var(--gold) 55%,var(--gold3));color:#3b2a00;font-weight:900;font-size:clamp(22px,4.4vw,32px);box-shadow:inset 0 -2px 4px rgba(0,0,0,.25)}}
.dtxt{{font-weight:900;font-size:clamp(20px,4.6vw,36px);color:#fff;text-shadow:0 2px 6px rgba(0,0,0,.45);letter-spacing:.3px}}
.logo{{display:block;margin:0 auto;width:clamp(130px,24vw,240px);height:auto;filter:drop-shadow(0 6px 18px rgba(0,0,0,.45))}}
.gold{{background:linear-gradient(180deg,var(--gold2) 0%,var(--gold) 55%,var(--gold3) 100%);-webkit-background-clip:text;background-clip:text;color:transparent}}
h1{{font-size:clamp(36px,9vw,80px);font-weight:900;margin:0;line-height:1.15;filter:drop-shadow(0 3px 0 rgba(0,0,0,.35))}}
h2{{font-size:clamp(22px,5vw,42px);font-weight:800;margin:0;line-height:1.3}}
.date{{font-size:clamp(22px,5vw,44px);font-weight:900;margin:4px 0 0;color:#fff;letter-spacing:.5px}}
.wishes{{text-align:center;margin-top:22px;text-shadow:0 2px 8px rgba(0,0,0,.65)}}
.wish{{font-size:clamp(17px,3.4vw,27px);font-weight:700;margin:0}}
.dua{{font-size:clamp(14px,2.7vw,20px);font-weight:500;margin:4px 0 0;color:#e7e2d4}}
.panel{{margin:22px auto 0;max-width:1160px;padding:18px clamp(10px,3vw,32px) 22px;border:1.5px solid rgba(217,169,58,.55);border-radius:22px;
 background:linear-gradient(180deg,rgba(10,19,40,.80) 0%,rgba(12,22,46,.74) 50%,rgba(30,22,30,.80) 100%),url({bg}) center/cover no-repeat;box-shadow:0 20px 60px rgba(0,0,0,.45),inset 0 1px 0 rgba(255,255,255,.06)}}
.panel h3{{text-align:center;font-size:clamp(19px,4vw,32px);font-weight:800;margin:0 0 12px}}
.search{{display:block;width:min(420px,100%);margin:0 auto 14px;font:inherit;font-size:16px;padding:9px 16px;border-radius:999px;
 border:1px solid rgba(217,169,58,.45);background:rgba(255,255,255,.06);color:var(--ink)}}
.search::placeholder{{color:var(--mute)}}
.search:focus{{outline:2px solid var(--gold);outline-offset:1px}}
.hits{{text-align:center;margin:-6px 0 12px;font-weight:800;color:var(--gold2)}}.hits[hidden]{{display:none}}.hits b{{font-size:1.25em}}
ul.page{{list-style:none;margin:0;padding:0;column-gap:clamp(8px,2.6vw,36px);column-rule:1px solid rgba(217,169,58,.3)}}
li{{break-inside:avoid;display:grid;grid-template-columns:1.6em 1fr auto;column-gap:clamp(3px,.8vw,8px);align-items:center;padding:5px 2px 7px}}
li[hidden]{{display:none}}
.id{{font-weight:800;font-size:clamp(10px,1.7vw,18px);color:var(--ink);font-variant-numeric:tabular-nums;text-align:center}}
.name{{background:linear-gradient(180deg,var(--gold2) 0%,var(--gold) 70%,#e3b347 100%);-webkit-background-clip:text;background-clip:text;color:transparent;filter:drop-shadow(0 1px 1.5px rgba(0,0,0,.7));font-weight:800;font-size:clamp(11px,1.9vw,20px);overflow-wrap:anywhere}}
.today{{color:var(--gold2);font-size:.65em;margin-inline-start:4px;vertical-align:.25em}}
.cnt{{direction:ltr;font-weight:800;font-size:clamp(9px,1.6vw,17px);color:var(--mute);font-variant-numeric:tabular-nums}}
.bar{{grid-column:2/4;height:clamp(6px,1vw,9px);margin-top:4px;border:1px solid rgba(255,255,255,.35);border-radius:999px;background:var(--track);overflow:hidden;display:flex;justify-content:flex-end}}
.bar i{{display:block;height:100%;min-width:10px;border-radius:999px;background:linear-gradient(90deg,#1f8a43,#4cc46e 60%,#8ee6a4);box-shadow:0 0 8px rgba(76,196,110,.55)}}
.page[hidden]{{display:none}}
.pager{{display:flex;align-items:center;justify-content:center;gap:14px;margin-top:16px;flex-wrap:wrap}}
.pager button{{font:inherit;font-weight:800;font-size:16px;color:#1c1405;background:linear-gradient(180deg,var(--gold2),var(--gold));border:0;border-radius:999px;padding:8px 18px;cursor:pointer;box-shadow:0 4px 14px rgba(0,0,0,.35)}}
.pager button:disabled{{opacity:.35;cursor:default}}
.dots{{display:flex;gap:8px}}
.dots span{{width:11px;height:11px;border-radius:50%;border:1.5px solid var(--gold);cursor:pointer}}
.dots span.on{{background:var(--gold)}}
.pnum{{color:var(--mute);font-weight:700;width:100%;text-align:center;font-size:14px}}
.searching .pager{{display:none}}
.page li{{cursor:pointer;border-radius:10px;transition:background .15s}}
.page li:hover,.page li:focus-visible{{background:rgba(246,220,138,.08);outline:none}}
.modal{{position:fixed;inset:0;z-index:10;display:none;align-items:center;justify-content:center;padding:16px;background:rgba(4,10,24,.7);backdrop-filter:blur(4px);-webkit-backdrop-filter:blur(4px)}}
.modal.open{{display:flex}}
.card{{position:relative;width:min(440px,100%);max-height:85vh;overflow:auto;padding:22px 20px 18px;border-radius:20px;border:1.5px solid var(--gold);
 background:linear-gradient(180deg,#14234a,#0c1730);box-shadow:0 24px 70px rgba(0,0,0,.6)}}
.card h4{{margin:0 0 4px;font-size:26px;font-weight:900;text-align:center}}
.card .sum{{text-align:center;color:var(--mute);margin:0 0 14px;font-weight:700}}
.card .sum b{{color:#8ee6a4;font-size:20px}}
.card ol{{list-style:none;margin:0;padding:0}}
.card ol li{{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:9px 12px;border-radius:12px;background:rgba(255,255,255,.05);margin-bottom:6px;cursor:default}}
.card .dn{{font-weight:800;color:var(--gold2)}}
.card .dd{{color:var(--ink);font-weight:500}}
.card .tm{{direction:ltr;color:var(--mute);font-variant-numeric:tabular-nums;font-size:14px}}
.card .none{{text-align:center;color:var(--mute)}}
.card .x{{position:absolute;top:10px;left:12px;width:34px;height:34px;border-radius:50%;border:1px solid rgba(217,169,58,.5);background:none;color:var(--gold2);font-size:20px;cursor:pointer}}
.empty{{display:none;text-align:center;color:var(--mute);padding:20px}}
@media (max-width:760px){{li{{grid-template-columns:1.15em 1fr auto;column-gap:3px;row-gap:3px;padding:4px 0 6px}}.name{{background:none;-webkit-text-fill-color:currentColor;color:#f5d36e;filter:none;text-shadow:0 1px 2px rgba(0,0,0,.85);grid-column:2/4;font-size:clamp(10.5px,2.95vw,15px);line-height:1.25;letter-spacing:-.2px}}.id{{font-size:clamp(9px,2.6vw,12px)}}.bar{{grid-column:2;grid-row:2;margin-top:0}}.cnt{{grid-column:3;grid-row:2;font-size:clamp(9px,2.4vw,11px);padding-inline-start:4px}}}}
@media (max-width:600px){{.frame{{margin:4px;padding:22px 4px 26px;min-height:calc(100vh - 8px)}}.panel{{border-radius:16px;padding-inline:6px}}ul.page{{column-gap:8px}}}}
.cols{{display:flex;justify-content:center;gap:6px;margin:0 auto 12px}}
.cols button{{font:inherit;font-weight:800;font-size:14px;padding:5px 14px;border-radius:999px;border:1px solid rgba(217,169,58,.55);background:rgba(255,255,255,.05);color:var(--gold2);cursor:pointer}}
.cols button.on{{background:linear-gradient(180deg,var(--gold2),var(--gold));color:#1c1405}}
ul.page{{column-count:3}}body.c2 ul.page{{column-count:2}}body.c5 ul.page{{column-count:5}}body.c5 li{{grid-template-columns:1.6em 1fr auto;column-gap:4px;row-gap:3px}}body.c5 .name{{grid-column:2/4;font-size:clamp(11px,1.3vw,17px);line-height:1.25}}body.c5 .bar{{grid-column:2;grid-row:2;margin-top:0}}body.c5 .cnt{{grid-column:3;grid-row:2;font-size:clamp(9px,1vw,13px)}}body.c5 ul.page{{column-gap:clamp(8px,1.6vw,22px)}}
@media (max-width:760px){{body.c2 .name{{font-size:clamp(13px,3.9vw,17px)}}body.c2 .cnt{{font-size:clamp(11px,3vw,13px)}}body.c2 .id{{font-size:clamp(11px,3.2vw,14px)}}}}
.panel.chartp h3{{margin-bottom:4px}}
.chartp .hint{{text-align:center;color:var(--mute);font-size:14px;margin:0 0 10px}}
.chart{{display:flex;align-items:flex-end;gap:clamp(1px,.5vw,5px);height:clamp(150px,26vw,230px);padding:18px 2px 0;border-bottom:1px solid rgba(217,169,58,.55)}}
.chart .col{{flex:1 1 0;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;align-items:center;background:none;border:0;padding:0;font:inherit;color:inherit;cursor:pointer;position:relative}}
.chart .col[disabled]{{cursor:default}}
.chart .col i{{display:block;width:100%;min-height:3px;border-radius:4px 4px 0 0;background:linear-gradient(180deg,#8ee6a4,#4cc46e 50%,#1f8a43);box-shadow:0 0 8px rgba(76,196,110,.4)}}
.chart .col.last i{{background:linear-gradient(180deg,var(--gold2),var(--gold) 60%,var(--gold3));box-shadow:0 0 10px rgba(217,169,58,.55)}}
.chart .col[disabled] i{{background:rgba(255,255,255,.10);box-shadow:none}}
.chart .col .v{{font-size:clamp(8px,1.5vw,14px);font-weight:800;color:var(--ink);margin-bottom:2px;direction:ltr;white-space:nowrap}}
.chart .col:not([disabled]):hover i,.chart .col:focus-visible i{{filter:brightness(1.2)}}
.xaxis{{display:flex;gap:clamp(1px,.5vw,5px);padding:3px 2px 0}}
.xaxis span{{flex:1 1 0;min-width:0;text-align:center;font-size:clamp(8px,1.4vw,12px);color:var(--mute);font-weight:700;direction:ltr}}

.drawb{{text-align:center;margin:0 0 12px}}
#wheelb{{font:inherit;font-weight:900;font-size:16px;padding:9px 20px;border-radius:999px;border:0;cursor:pointer;color:#1c1405;
 background:linear-gradient(180deg,var(--gold2),var(--gold));box-shadow:0 4px 14px rgba(217,169,58,.35)}}
#wheelb[disabled]{{opacity:.4;cursor:default}}
.wheelm{{position:fixed;inset:0;z-index:30;display:none;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:12px;background:rgba(4,10,24,.94)}}
.wheelm.open{{display:flex}}
.wheelm h4{{margin:0;font-size:clamp(18px,4.5vw,26px);font-weight:900;color:var(--gold2);text-align:center}}
.wheelm .sub{{margin:-6px 0 0;color:var(--mute);font-size:14px;text-align:center}}
.wwrap{{position:relative;width:min(92vw,calc(100vh - 300px),calc(100dvh - 300px),600px);aspect-ratio:1;flex:none}}
.wwrap canvas{{width:100%;height:100%;display:block;border-radius:50%;box-shadow:0 0 0 6px #d9a93a,0 0 30px rgba(217,169,58,.45)}}
.wwrap .ptr{{position:absolute;left:50%;top:-14px;transform:translateX(-50%);width:0;height:0;border-left:18px solid transparent;border-right:18px solid transparent;border-top:34px solid #fff;filter:drop-shadow(0 3px 4px rgba(0,0,0,.6));z-index:2}}
.wwrap .hub{{position:absolute;left:50%;top:50%;width:16%;aspect-ratio:1;transform:translate(-50%,-50%);border-radius:50%;
 background:radial-gradient(circle at 35% 30%,#fff3c2,#d9a93a 55%,#a87818);box-shadow:0 0 12px rgba(0,0,0,.5);display:grid;place-items:center;font-size:clamp(16px,4vw,28px)}}
.wbtns{{display:flex;gap:10px}}
.wx{{display:flex;align-items:center;gap:8px;margin:-4px 0 0;font-size:14px;font-weight:700;color:var(--ink);cursor:pointer;user-select:none}}
.wx input{{width:18px;height:18px;accent-color:#d9a93a;margin:0}}
.wbtns button{{font:inherit;font-weight:900;font-size:17px;padding:9px 22px;border-radius:999px;border:1px solid rgba(217,169,58,.6);cursor:pointer;background:rgba(255,255,255,.06);color:var(--ink)}}
.wbtns #wspin{{background:linear-gradient(180deg,#8ee6a4,#1f8a43);color:#05230f;border:0}}
.wbtns button[disabled]{{opacity:.45;cursor:default}}
.party{{position:fixed;inset:0;z-index:40;pointer-events:none;overflow:hidden}}
.party i{{position:absolute;font-style:normal;line-height:1;will-change:transform}}
.party .up{{bottom:-80px;animation:rise var(--d) cubic-bezier(.3,.6,.5,1) var(--w) forwards}}
.party .down{{top:-80px;animation:fall var(--d) linear var(--w) forwards}}
@keyframes rise{{0%{{transform:translate(0,0) rotate(0)}}50%{{transform:translate(var(--x),-55vh) rotate(var(--r))}}100%{{transform:translate(calc(var(--x) * -1),-120vh) rotate(0)}}}}
@keyframes fall{{0%{{transform:translate(0,0) rotate(0);opacity:1}}100%{{transform:translate(var(--x),115vh) rotate(var(--r));opacity:.9}}}}
.wwin.pop{{animation:pop .6s ease-out}}
@keyframes pop{{0%{{transform:scale(.4);opacity:0}}70%{{transform:scale(1.15)}}100%{{transform:scale(1);opacity:1}}}}
.wwin{{min-height:2.2em;text-align:center;font-weight:900;font-size:clamp(20px,5.5vw,34px);color:var(--gold2);-webkit-text-fill-color:var(--gold2)}}
.galp .hint{{text-align:center;color:var(--mute);font-size:14px;margin:0 0 12px}}
.gal{{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,420px),1fr));gap:14px}}
.gal figure{{margin:0;border:1px solid rgba(217,169,58,.45);border-radius:12px;overflow:hidden;background:rgba(0,0,0,.25)}}
.gal img{{display:block;width:100%;aspect-ratio:16/9;object-fit:cover;transition:transform .25s}}
.gal a:hover img,.gal a:focus-visible img{{transform:scale(1.03)}}
.gal figcaption{{text-align:center;padding:7px 6px;font-weight:700;color:var(--gold2);-webkit-text-fill-color:var(--gold2)}}
.lbox{{position:fixed;inset:0;z-index:20;display:none;flex-direction:column;align-items:center;justify-content:center;gap:10px;padding:12px;background:rgba(4,10,24,.92)}}
.lbox.open{{display:flex}}
.lbox img{{max-width:100%;max-height:82vh;border-radius:10px;box-shadow:0 0 24px rgba(0,0,0,.6)}}
.lbox p{{margin:0;color:var(--gold2);font-weight:700}}
.lbox .nav{{display:flex;gap:10px;direction:ltr}}
.lbox button{{font:inherit;font-size:18px;padding:6px 16px;border-radius:999px;border:1px solid rgba(217,169,58,.6);background:rgba(255,255,255,.06);color:var(--ink);cursor:pointer}}
.chartp .ylab{{text-align:center;color:var(--mute);font-size:13px;margin-top:6px}}
.card .dn.nm{{cursor:pointer}}
.rangep .wk{{display:flex;flex-wrap:wrap;justify-content:center;gap:6px;margin:0 auto 10px}}
.rangep .wk button{{font:inherit;font-weight:800;font-size:14px;padding:5px 12px;border-radius:999px;border:1px solid rgba(217,169,58,.55);background:rgba(255,255,255,.05);color:var(--gold2);cursor:pointer}}
.rangep .wk button.on{{background:linear-gradient(180deg,var(--gold2),var(--gold));color:#1c1405}}
.rangep .wk button[disabled]{{opacity:.35;cursor:default}}
.rng{{display:flex;flex-wrap:wrap;justify-content:center;align-items:center;gap:8px;margin:0 0 10px;color:var(--mute);font-weight:700}}
.rng select{{font:inherit;font-weight:700;padding:5px 10px;border-radius:10px;border:1px solid rgba(217,169,58,.45);background:#0c1a3a;color:var(--ink)}}
.rsum{{text-align:center;margin:0 0 12px;font-weight:800;color:var(--gold2)}}.rsum b{{font-size:1.2em}}
ul.rlist{{list-style:none;margin:0;padding:0;column-count:3;column-gap:clamp(8px,2.6vw,36px);column-rule:1px solid rgba(217,169,58,.3)}}
@media (max-width:760px){{ul.rlist{{column-count:2}}}}
.rlist li{{cursor:pointer}}
.rsort{{display:flex;justify-content:center;align-items:center;gap:6px;margin:0 0 12px;color:var(--mute);font-weight:700}}
.rsort button{{font:inherit;font-weight:800;font-size:14px;padding:5px 14px;border-radius:999px;border:1px solid rgba(217,169,58,.55);background:rgba(255,255,255,.05);color:var(--gold2);cursor:pointer}}
.rsort button.on{{background:linear-gradient(180deg,var(--gold2),var(--gold));color:#1c1405}}
.rlist .avg{{-webkit-text-fill-color:#9fe3b4;color:#9fe3b4;filter:none;font-size:.72em;font-weight:700;margin:0 14px 0 0;direction:ltr;unicode-bidi:isolate;white-space:nowrap}}
@media (max-width:760px){{.rlist .avg{{display:block;margin:1px 0 0}}}}
.rsum small{{color:var(--mute);font-weight:600;font-size:.8em}}
</style>
</head>
<body>
<div class="sky"><div class="mosque"></div></div>
<div class="frame">
 <span class="corner c1">""" + CORNER.replace("{", "{{").replace("}", "}}") + """</span>
 <span class="corner c2">""" + CORNER.replace("{", "{{").replace("}", "}}") + """</span>
 <span class="corner c3">""" + CORNER.replace("{", "{{").replace("}", "}}") + """</span>
 <span class="corner c4">""" + CORNER.replace("{", "{{").replace("}", "}}") + """</span>
 <header>
  <img class="logo" src="{logo}" alt="مسجد عمر المختار">
  <div class="dayribbon"><span class="dnum">{day}</span><span class="dtxt">اليوم {dayword} للمسابقة</span></div>
  <h1 class="gold">تحدي رجال الفجر</h1>
  <h2 class="gold">مسجد عمر المختار</h2>
  <p class="date">{date}</p>
 </header>
 <section class="panel">
  <h3 class="gold">أبطال التحدي ومعدل الإنجاز ({day}/{total})</h3>
  <input class="search" id="q" type="search" placeholder="ابحث عن اسم أو عدد أيام مثل 4/40…" aria-label="بحث">
  <p class="hits" id="hits" aria-live="polite" hidden></p>
  <div class="cols" role="group" aria-label="عدد الأعمدة"><button type="button" data-c="2">عمودان</button><button type="button" data-c="3">٣ أعمدة</button><button type="button" data-c="5">٥ أعمدة</button></div>
  <div id="list">
{rows}
  </div>
  <nav class="pager" id="pager">
   <button id="prev" type="button">‹ السابق</button>
   <div class="dots" id="dots"></div>
   <button id="next" type="button">التالي ›</button>
   <div class="pnum" id="pnum"></div>
  </nav>
  <p class="empty" id="empty">لا يوجد اسم مطابق</p>
 </section>
 <section class="panel chartp">
  <h3 class="gold">عدد المشاركين في كل يوم</h3>
  <p class="hint">اضغط على أي يوم لعرض أسماء الحاضرين</p>
  <div class="chart" id="chart"></div>
  <div class="xaxis" id="xaxis"></div>
  <p class="ylab">أيام التحدي (1 – {total})</p>
 </section>
 <section class="panel rangep">
  <h3 class="gold">الحضور حسب الأسبوع أو الفترة</h3>
  <div class="wk" id="wk" role="group" aria-label="الأسابيع"></div>
  <div class="rng"><label>من <select id="rf"></select></label><label>إلى <select id="rt"></select></label></div>
  <p class="rsum" id="rsum"></p>
  <input class="search" id="rq" type="search" placeholder="ابحث عن اسم أو عدد أيام مثل 2/7…" aria-label="بحث في القائمة">
  <div class="rsort" role="group" aria-label="الترتيب">ترتيب حسب: <button type="button" data-s="days" class="on">عدد الأيام</button><button type="button" data-s="avg">⏱ متوسط الوقت</button></div>
  <div class="drawb"><button type="button" id="wheelb">🎡 سحب بين من حضر كل الأيام</button></div>
  <p class="hits" id="rhits" aria-live="polite" hidden></p>
  <ul class="rlist" id="rlist"></ul>
  <p class="empty" id="rnone">لا يوجد اسم مطابق</p>
  <p class="empty" id="rempty">لا يوجد حضور في هذه الفترة</p>
 </section>
 {gallery}
 <footer class="wishes">
  <p class="wish">بالتوفيق لجميع المشاركين 🌅</p>
  <p class="dua">نسأل الله أن يجعلنا وإياكم من أهل الفجر والثبات عليه</p>
 </footer>
</div>
<div class="modal" id="modal" role="dialog" aria-modal="true">
 <div class="card">
  <button class="x" id="mx" type="button" aria-label="إغلاق">×</button>
  <h4 class="gold" id="mname"></h4>
  <p class="sum" id="msum"></p>
  <ol id="mlist"></ol>
 </div>
</div>
<script>
(function(){{
 var k='fajr-cols',c=null;try{{c=localStorage.getItem(k)}}catch(e){{}}
 if(c!=='2'&&c!=='3'&&c!=='5')c=window.innerWidth<=600?'2':'3';
 var bs=document.querySelectorAll('.cols button');
 function set(v,save){{document.body.classList.toggle('c2',v==='2');document.body.classList.toggle('c5',v==='5');bs.forEach(function(b){{b.classList.toggle('on',b.dataset.c===v)}});if(save)try{{localStorage.setItem(k,v)}}catch(e){{}}}}
 bs.forEach(function(b){{b.onclick=function(){{set(b.dataset.c,true)}}}});set(c,false);
}})();
const V={visits},ORD={ords},WD=['الأحد','الإثنين','الثلاثاء','الأربعاء','الخميس','الجمعة','السبت'];
const modal=document.getElementById('modal');
const D={daydata},NM={{}};
document.querySelectorAll('.page li').forEach(li=>NM[li.dataset.id]=li.querySelector('.name').firstChild.textContent);
function fmt(ds){{const [y,m,d]=ds.split('-').map(Number),dt=new Date(y,m-1,d);return WD[dt.getDay()]+' '+d+'.'+m+'.'+y}}
function openD(e){{
 const [k,ds,ps]=e;
 document.getElementById('mname').textContent='اليوم '+ORD[k];
 document.getElementById('msum').innerHTML=fmt(ds)+' — حضر <b>'+ps.length+'</b> مشاركاً';
 const ol=document.getElementById('mlist');ol.innerHTML='';
 ps.forEach(([id,tm],j)=>{{
  const row=document.createElement('li');
  row.innerHTML='<span class="dn nm">'+(j+1)+'. '+(NM[id]||id)+'</span><span class="tm">'+(tm||'')+'</span>';
  row.firstChild.onclick=()=>{{const li=document.querySelector('.page li[data-id="'+id+'"]');if(li)openP(li)}};
  ol.appendChild(row);
 }});
 modal.classList.add('open');
}}
(function(){{
 const ch=document.getElementById('chart'),xa=document.getElementById('xaxis'),T={total};
 const by={{}};D.forEach(e=>by[e[0]]=e);
 const mx=Math.max(1,...D.map(e=>e[2].length)),lastK=D.length?D[D.length-1][0]:0;
 for(let k=1;k<=T;k++){{
  const e=by[k],b=document.createElement('button');b.type='button';b.className='col'+(k===lastK?' last':'');
  if(e){{const c=e[2].length;b.innerHTML='<span class="v">'+c+'</span><i style="height:'+(c/mx*88).toFixed(1)+'%"></i>';
   b.title='اليوم '+ORD[k]+': '+c;b.setAttribute('aria-label',b.title);b.onclick=()=>openD(e);}}
  else{{b.disabled=true;b.innerHTML='<i></i>';}}
  ch.appendChild(b);
  const x=document.createElement('span');x.textContent=(k===1||k%5===0||k===lastK)?k:'';xa.appendChild(x);
 }}
}})();
(function(){{
 const T={total},by={{}};D.forEach(e=>by[e[0]]=e);
 const lastK=D.length?D[D.length-1][0]:0,firstK=D.length?D[0][0]:1;
 const wk=document.getElementById('wk'),rf=document.getElementById('rf'),rt=document.getElementById('rt');
 const rl=document.getElementById('rlist'),rs=document.getElementById('rsum'),re=document.getElementById('rempty');
 const rq=document.getElementById('rq'),rh=document.getElementById('rhits'),rn=document.getElementById('rnone');
 const nn=s=>s.replace(/[\u064B-\u0652\u0640]/g,'').replace(/[أإآ]/g,'ا').replace(/ة/g,'ه').replace(/ى/g,'ي').replace(/\s+/g,' ').trim();
 let rdays=0,smode='days';
 function filt(){{
  const raw=rq.value.replace(/[٠-٩]/g,d=>d.charCodeAt(0)-1632),q=nn(raw),k=raw.match(/^\s*(\d+)\s*\/\s*(\d*)\s*$/);
  let shown=0,all=rl.children.length;
  for(const li of rl.children){{const ok=!q||(k?li.dataset.k===String(+k[1]):li.dataset.n.includes(q));li.hidden=!ok;shown+=ok}}
  rh.hidden=!q||!shown;rh.innerHTML='عدد الأسماء: <b>'+shown+'</b>'+(k?' ('+(+k[1])+'/'+rdays+')':'');
  rn.style.display=q&&all&&!shown?'block':'none';
 }}
 rq.addEventListener('input',filt);
 const short=ds=>{{const [y,m,d]=ds.split('-').map(Number);return d+'.'+m}};
 for(const e of D)for(const sel of [rf,rt]){{const o=document.createElement('option');o.value=e[0];o.textContent='اليوم '+e[0]+' · '+short(e[1]);sel.appendChild(o)}}
 const btns=[];
 function mk(label,a,b){{const x=document.createElement('button');x.type='button';x.textContent=label;x.dataset.a=a;x.dataset.b=b;
  if(a>lastK)x.disabled=true;x.onclick=()=>run(a,Math.min(b,lastK));wk.appendChild(x);btns.push(x)}}
 for(let w=0;w*7<T;w++)mk('الأسبوع '+ORD[w+1],w*7+1,Math.min(T,w*7+7));
 mk('كل الأيام',1,T);
 function run(a,b){{
  a=Math.max(a,firstK);if(b<a)[a,b]=[b,a];
  rf.value=a;rt.value=b;
  btns.forEach(x=>x.classList.toggle('on',+x.dataset.a===a&&Math.min(+x.dataset.b,lastK)===b));
  const cnt={{}},tsum={{}},tn={{}};let days=0;
  for(let k=a;k<=b;k++){{const e=by[k];if(!e)continue;days++;for(const [id,tm] of e[2]){{cnt[id]=(cnt[id]||0)+1;
   const t=k>1&&/^(\d{{1,2}}):(\d{{2}})$/.exec(tm||'');if(t){{tsum[id]=(tsum[id]||0)+(+t[1])*60+(+t[2]);tn[id]=(tn[id]||0)+1}}}}}}
  const avg=id=>{{const m=Math.round(tsum[id]/tn[id]);return String(Math.floor(m/60)).padStart(2,'0')+':'+String(m%60).padStart(2,'0')}};
  const am=id=>tn[id]?tsum[id]/tn[id]:1e9;
  const ids=Object.keys(cnt).sort(smode==='avg'?(x,y)=>am(x)-am(y)||cnt[y]-cnt[x]||x-y:(x,y)=>cnt[y]-cnt[x]||x-y);
  rl.innerHTML='';
  for(const id of ids){{
   const li=document.createElement('li');li.tabIndex=0;
   li.innerHTML='<span class="id">'+id+'</span><span class="name"></span><span class="cnt">'+cnt[id]+'/'+days+'</span><span class="bar"><i style="width:'+(cnt[id]/days*100).toFixed(1)+'%"></i></span>';
   li.querySelector('.name').textContent=NM[id]||id;
   if(tn[id]){{const av=document.createElement('span');av.className='avg';av.textContent='⏱ '+avg(id);
    av.title='متوسط وقت التسجيل في '+tn[id]+' '+(tn[id]===1?'يوم':'أيام');li.querySelector('.name').appendChild(av)}}li.dataset.k=cnt[id];li.dataset.n=nn(NM[id]||'');
   const open=()=>{{const m=document.querySelector('.page li[data-id="'+id+'"]');if(m)openP(m)}};
   li.onclick=open;li.onkeydown=ev=>{{if(ev.key==='Enter')open()}};
   rl.appendChild(li);
  }}
  rs.innerHTML=(a===b?'اليوم '+a:'من اليوم '+a+' إلى اليوم '+b)+' ('+days+' '+(days===1?'يوم':'أيام')+') — عدد الأسماء: <b>'+ids.length+'</b><br><small>⏱ متوسط وقت التسجيل لكل اسم (اليوم الأول والأيام بلا وقت لا تُحسب)</small>';
  re.style.display=ids.length?'none':'block';
  rdays=days;filt();
  window.WFULL={{ids:ids.filter(id=>cnt[id]===days),days,a,b}};
  const wb=document.getElementById('wheelb');const nf=window.WFULL.ids.length;
  wb.textContent='🎡 سحب بين من حضر كل الأيام '+days+'/'+days+' ('+nf+')';wb.disabled=nf<2;
 }}
 rf.onchange=rt.onchange=()=>run(+rf.value,+rt.value);
 const sb=document.querySelectorAll('.rsort button');
 sb.forEach(x=>x.onclick=()=>{{smode=x.dataset.s;sb.forEach(y=>y.classList.toggle('on',y===x));run(+rf.value,+rt.value)}});
 const w=Math.floor((lastK-1)/7);run(w*7+1,Math.min(lastK,w*7+7));
}})();

function openP(li){{
 const v=V[li.dataset.id]||[];
 document.getElementById('mname').textContent=li.querySelector('.name').firstChild.textContent;
 document.getElementById('msum').innerHTML='حضر <b>'+v.length+'</b> من {total} يوماً';
 const ol=document.getElementById('mlist');ol.innerHTML='';
 if(!v.length)ol.innerHTML='<li class="none">لا يوجد تسجيل بعد</li>';
 for(const [k,ds,tm] of v){{
  const [y,m,d]=ds.split('-').map(Number),dt=new Date(y,m-1,d);
  const row=document.createElement('li');
  row.innerHTML='<span class="dn">اليوم '+ORD[k]+'</span><span class="dd">'+WD[dt.getDay()]+' '+d+'.'+m+'.'+y+'</span><span class="tm">'+(tm||'')+'</span>';
  ol.appendChild(row);
 }}
 modal.classList.add('open');
}}
document.querySelectorAll('.page li').forEach(li=>{{
 li.addEventListener('click',()=>openP(li));
 li.addEventListener('keydown',e=>{{if(e.key==='Enter')openP(li)}});
}});
const closeP=()=>modal.classList.remove('open');
document.getElementById('mx').onclick=closeP;
modal.addEventListener('click',e=>{{if(e.target===modal)closeP()}});
document.addEventListener('keydown',e=>{{if(e.key==='Escape')closeP()}});
const n=s=>s.replace(/[\\u064B-\\u0652\\u0640]/g,'').replace(/[أإآ]/g,'ا').replace(/ة/g,'ه').replace(/ى/g,'ي').trim();
const pages=[...document.querySelectorAll('.page')],items=[...document.querySelectorAll('.page li')];
const panel=document.querySelector('.panel'),dots=document.getElementById('dots');
let cur=0;
pages.forEach((_,i)=>{{const d=document.createElement('span');d.onclick=()=>show(i);dots.appendChild(d)}});
function show(i){{
 cur=Math.max(0,Math.min(pages.length-1,i));
 pages.forEach((p,k)=>p.hidden=k!==cur);
 [...dots.children].forEach((d,k)=>d.classList.toggle('on',k===cur));
 document.getElementById('prev').disabled=cur===0;
 document.getElementById('next').disabled=cur===pages.length-1;
 document.getElementById('pnum').textContent='صفحة '+(cur+1)+' من '+pages.length;
}}
document.getElementById('prev').onclick=()=>show(cur-1);
document.getElementById('next').onclick=()=>show(cur+1);
if(pages.length<2)document.getElementById('pager').style.display='none';
let x0=null;
panel.addEventListener('touchstart',e=>x0=e.touches[0].clientX,{{passive:true}});
panel.addEventListener('touchend',e=>{{if(x0===null)return;const dx=e.changedTouches[0].clientX-x0;x0=null;
 if(Math.abs(dx)>60&&!panel.classList.contains('searching'))show(cur+(dx>0?1:-1))}});
document.getElementById('q').addEventListener('input',e=>{{
 const raw=e.target.value.replace(/[٠-٩]/g,d=>d.charCodeAt(0)-1632),q=n(raw);let shown=0;
 const k=raw.match(/^\s*(\d+)\s*\/\s*(\d*)\s*$/);          // "4/40" or "4/" -> only that counter
 panel.classList.toggle('searching',!!q);
 for(const li of items){{const ok=!q||(k?li.dataset.k===String(+k[1]):li.dataset.n.includes(q));li.hidden=!ok;shown+=ok}}
 if(q)pages.forEach(p=>p.hidden=![...p.children].some(li=>!li.hidden));else show(cur);
 document.getElementById('empty').style.display=shown?'none':'block';
 const h=document.getElementById('hits');h.hidden=!q||!shown;h.innerHTML='عدد الأسماء: <b>'+shown+'</b>'+(k?' ('+(+k[1])+'/{total})':'');
}});
show(0);
</script>
<div class="wheelm" id="wheelm" role="dialog" aria-modal="true"><h4 id="wtitle"></h4><p class="sub" id="wsub"></p>
<label class="wx"><input type="checkbox" id="wex" checked> استبعاد الفائزين السابقين 🏆</label>
<div class="wwrap"><span class="ptr"></span><canvas id="wcv"></canvas><span class="hub">🌙</span></div>
<p class="wwin" id="wwin" aria-live="polite"></p>
<div class="wbtns"><button type="button" id="wspin">🎡 ابدأ السحب</button><button type="button" id="wclose">إغلاق</button><button type="button" id="wmute" aria-label="الصوت">🔊</button></div></div>

<script>
(()=>{{const M=document.getElementById('wheelm'),cv=document.getElementById('wcv'),ctx=cv.getContext('2d');
const spin=document.getElementById('wspin'),win=document.getElementById('wwin');
const COLS=['#1f8a43','#0e2a63','#c58e1d','#2f6fbf','#146b34','#7a4f0c'];
let names=[],rot=0,busy=false,AC=null,mute=false;
const WIN=new Set({winners}),SESS=new Set(),EX=document.getElementById('wex');
const out=id=>EX.checked&&(WIN.has(+id)||SESS.has(+id));
const pool=()=>names.map((x,i)=>i).filter(i=>!out(names[i][0]));
let OUT=null,UNL=false;
const IOS=/iP(hone|ad|od)/.test(navigator.userAgent)||(navigator.maxTouchPoints>1&&/Mac/.test(navigator.platform));
const SIL='data:audio/wav;base64,UklGRvQHAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YdAHAACAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgICAgA==';
const ac=()=>{{if(!AC){{try{{if(navigator.audioSession)navigator.audioSession.type='playback';
  AC=new (window.AudioContext||window.webkitAudioContext)();
  const c=AC.createDynamicsCompressor();OUT=AC.createGain();OUT.gain.value=1.6;OUT.connect(c);c.connect(AC.destination)}}catch(e){{}}}}
 if(AC&&AC.state!=='running')AC.resume();return AC}};
function unlock(){{const a=ac();if(!a||UNL)return;UNL=true;
 if(IOS)try{{const el=new Audio(SIL);el.loop=true;el.setAttribute('playsinline','');el.play().catch(()=>{{}})}}catch(e){{}}
 try{{const b=a.createBuffer(1,1,22050),src=a.createBufferSource();src.buffer=b;src.connect(a.destination);src.start(0)}}catch(e){{}}}}
['touchend','click','pointerup'].forEach(ev=>document.addEventListener(ev,unlock,{{capture:true,passive:true}}));
function tick(v){{const a=ac();if(!a||mute)return;const t=a.currentTime,o=a.createOscillator(),g=a.createGain();
 o.type='triangle';o.frequency.value=700+v*700;g.gain.setValueAtTime(.22,t);g.gain.exponentialRampToValueAtTime(.001,t+.05);
 o.connect(g);g.connect(OUT||a.destination);o.start(t);o.stop(t+.06)}}
function drum(dur){{const a=ac();if(!a||mute)return;const t=a.currentTime,n=a.sampleRate*dur,b=a.createBuffer(1,n,a.sampleRate),d=b.getChannelData(0);
 for(let i=0;i<n;i++)d[i]=(Math.random()*2-1)*(0.55+0.45*Math.sin(i/a.sampleRate*2*Math.PI*14));
 const src=a.createBufferSource(),f=a.createBiquadFilter(),g=a.createGain();src.buffer=b;f.type='lowpass';f.frequency.value=320;
 g.gain.setValueAtTime(.0001,t);g.gain.exponentialRampToValueAtTime(.18,t+dur*.55);g.gain.exponentialRampToValueAtTime(.001,t+dur);
 src.connect(f);f.connect(g);g.connect(OUT||a.destination);src.start(t);src.stop(t+dur)}}
function fanfare(){{const a=ac();if(!a||mute)return;const t=a.currentTime;
 [[523.25,0,.15],[659.25,.14,.15],[783.99,.28,.15],[1046.5,.42,.9],[783.99,.42,.9],[659.25,.42,.9]].forEach(([f,st,len])=>{{
  const o=a.createOscillator(),g=a.createGain();o.type='square';o.frequency.value=f;const s0=t+st;
  g.gain.setValueAtTime(0,s0);g.gain.linearRampToValueAtTime(.07,s0+.02);g.gain.exponentialRampToValueAtTime(.001,s0+len);
  o.connect(g);g.connect(OUT||a.destination);o.start(s0);o.stop(s0+len+.05)}})}}
function party(){{const P=document.createElement('div');P.className='party';document.body.appendChild(P);
 const B=['🎈','🎈','🎈','🎉'],F=['🌸','🌺','🌷','🌼','💐','🌹','🌻'];
 for(let k=0;k<70;k++){{const up=rnd()<.45,e=document.createElement('i');e.className=up?'up':'down';
  e.textContent=up?B[Math.floor(rnd()*B.length)]:F[Math.floor(rnd()*F.length)];
  e.style.left=(rnd()*96)+'vw';e.style.fontSize=(up?34:22)+rnd()*(up?36:26)+'px';
  e.style.setProperty('--d',(up?4.5:3.5)+rnd()*3+'s');e.style.setProperty('--w',rnd()*2.2+'s');
  e.style.setProperty('--x',(rnd()*160-80)+'px');e.style.setProperty('--r',(rnd()*120-60)+'deg');
  if(up)e.style.filter='hue-rotate('+Math.floor(rnd()*360)+'deg)';P.appendChild(e)}}
 setTimeout(()=>P.remove(),11000)}}
const rnd=()=>{{const u=new Uint32Array(1);crypto.getRandomValues(u);return u[0]/4294967296}};
function size(){{const r=cv.getBoundingClientRect(),d=window.devicePixelRatio||1;cv.width=r.width*d;cv.height=r.height*d;draw()}}
function draw(hl){{const W=cv.width,R=W/2,n=names.length,s=2*Math.PI/n;ctx.clearRect(0,0,W,W);
 for(let i=0;i<n;i++){{const a0=rot+i*s;ctx.beginPath();ctx.moveTo(R,R);ctx.arc(R,R,R-2,a0,a0+s);ctx.closePath();
  const o=out(names[i][0]);ctx.fillStyle=i===hl?'#f2c84b':o?(i%2?'#3a404d':'#454c5b'):COLS[i%COLS.length];ctx.fill();
  ctx.strokeStyle='rgba(255,255,255,.35)';ctx.lineWidth=Math.max(1,W/600);ctx.stroke();
  const mid=a0+s/2,flip=Math.cos(mid)<0;ctx.save();ctx.translate(R,R);ctx.rotate(flip?mid+Math.PI:mid);
  const fs=Math.max(9,Math.min(R*.075,R*s*.62));ctx.font='800 '+fs+'px Tajawal,sans-serif';
  ctx.fillStyle=i===hl?'#1c1405':o?'#aeb5c3':'#fff';ctx.textAlign=flip?'left':'right';ctx.textBaseline='middle';ctx.direction='rtl';
  let t=(o?'🏆 ':'')+names[i][1];const mw=R*.78;while(ctx.measureText(t).width>mw&&t.length>3)t=t.slice(0,-1);
  ctx.fillText(t,flip?-(R-R*.06):R-R*.06,0);ctx.restore()}}}}
function sub(){{const F=window.WFULL,p=pool().length,w=names.length-p;
 document.getElementById('wsub').textContent=(F.a===F.b?'اليوم '+F.a:'من اليوم '+F.a+' إلى اليوم '+F.b)+' — '+names.length+' مشاركاً'+(w?' – فائزون سابقاً: '+w+' – في السحب: '+p:'');
 if(!busy)spin.disabled=p<1}}
EX.onchange=()=>{{if(busy){{EX.checked=!EX.checked;return}}sub();draw()}};
function open(){{const F=window.WFULL;if(!F||F.ids.length<2)return;
 names=F.ids.map(id=>[id,NM[id]||id]);
 for(let i=names.length-1;i>0;i--){{const j=Math.floor(rnd()*(i+1));[names[i],names[j]]=[names[j],names[i]]}}
 document.getElementById('wtitle').textContent='🎡 سحب بين من حضر كل الأيام ('+F.days+'/'+F.days+')';
 win.textContent='';rot=-Math.PI/2;M.classList.add('open');spin.disabled=false;sub();size()}}
function go(){{if(busy)return;busy=true;spin.disabled=true;win.textContent='';win.classList.remove('pop');unlock();ac();
 const P=pool();if(!P.length){{busy=false;sub();return}}const n=names.length,s=2*Math.PI/n,idx=P[Math.floor(rnd()*P.length)],j=(rnd()-.5)*.7;
 let target=-Math.PI/2-(idx+.5+j)*s;const turns=6+Math.floor(rnd()*4);
 while(target<rot+turns*2*Math.PI)target+=2*Math.PI;
 const from=rot,dur=6500+rnd()*1500,t0=performance.now();
 const ease=t=>1-Math.pow(1-t,4);drum(dur/1000);
 const at=r=>Math.floor((((-Math.PI/2-r)%(2*Math.PI))+2*Math.PI)%(2*Math.PI)/s);let last=at(rot);
 (function f(now){{const t=Math.min(1,(now-t0)/dur);rot=from+(target-from)*ease(t);draw();
  const c=at(rot);if(c!==last){{last=c;tick(Math.pow(1-t,3))}}
  if(t<1)requestAnimationFrame(f);else{{draw(idx);win.textContent='🎉 الفائز: '+names[idx][1]+' 🎉';win.classList.add('pop');fanfare();party();setTimeout(()=>{{if(AC&&!busy)AC.suspend()}},4000);busy=false;SESS.add(+names[idx][0]);spin.textContent='🎡 سحب مرة أخرى';sub()}}}})(t0)}}
document.getElementById('wheelb').onclick=open;spin.onclick=go;
const mb=document.getElementById('wmute');mb.onclick=()=>{{mute=!mute;mb.textContent=mute?'🔇':'🔊'}};
document.getElementById('wclose').onclick=()=>{{if(!busy){{M.classList.remove('open');if(AC)AC.suspend();spin.textContent='🎡 ابدأ السحب'}}}};
addEventListener('resize',()=>{{if(M.classList.contains('open'))size()}});
document.addEventListener('keydown',e=>{{if(e.key==='Escape'&&!busy)M.classList.remove('open')}});}})();
</script>
<div class="lbox" id="lbox" role="dialog" aria-modal="true"><img id="limg" alt=""><p id="lcap"></p>
<div class="nav"><button type="button" id="lprev">‹</button><button type="button" id="lx">×</button><button type="button" id="lnext">›</button></div></div>
<script>
(()=>{{const A=[...document.querySelectorAll('.gal a')];if(!A.length)return;
const L=document.getElementById('lbox'),I=document.getElementById('limg'),C=document.getElementById('lcap');let n=0;
const show=k=>{{n=(k+A.length)%A.length;I.src=A[n].href;I.alt=C.textContent=A[n].dataset.cap;L.classList.add('open')}};
const close=()=>L.classList.remove('open');
A.forEach((a,k)=>a.onclick=e=>{{e.preventDefault();show(k)}});
document.getElementById('lx').onclick=close;
document.getElementById('lprev').onclick=()=>show(n-1);document.getElementById('lnext').onclick=()=>show(n+1);
L.onclick=e=>{{if(e.target===L)close()}};
document.addEventListener('keydown',e=>{{if(!L.classList.contains('open'))return;
 if(e.key==='Escape')close();else if(e.key==='ArrowLeft')show(n-1);else if(e.key==='ArrowRight')show(n+1)}});}})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    {"gallery": cmd_gallery, "init": cmd_init, "add": cmd_add, "undo": cmd_undo, "build": cmd_build, "sync": cmd_sync, "remove": cmd_remove}[a[0]](*a[1:])
