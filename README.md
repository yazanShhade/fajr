# تحدي رجال الفجر – مسجد عمر المختار

**🔗 رابط الصفحة: https://yazanshhade.github.io/fajr/**

صفحة متابعة الحضور في "تحدي رجال الفجر": أربعون يوماً من صلاة الفجر في مسجد عمر المختار، بدأت يوم السبت 28.11.2026.

## ما في الصفحة

- قائمة المشاركين، ولكل واحد منهم عدد الأيام التي حضرها من 40 (مثل 6/40) مع شريط تقدّم.
- رقم اليوم في التحدي وتاريخه.
- الضغط على اسم المشارك يعرض الأيام التي حضرها ووقت تسجيله في كل يوم.
- رسم بياني لعدد الحاضرين في كل يوم، والضغط على أي يوم يعرض أسماء من حضروا فيه.
- بحث بالاسم أو بالعدد (مثلاً 4/40)، وعرض القائمة في عمودين أو ثلاثة أو خمسة.
- سحب بعجلة دوّارة بين من حضر كل أيام الأسبوع أو الفترة المختارة (مثلاً 7/7) لاختيار فائز عشوائياً.
- صور أيام التحدي: صورة المجموعة لكل يوم مع عدد الحاضرين، والضغط على الصورة يكبّرها.

الصفحة لا تعرض أرقام الهواتف ولا أي معلومات شخصية غير الاسم.

## كيف تتحدث

يسجّل المشاركون حضورهم كل صباح في نموذج Google. كل يوم الساعة 6:00 صباحاً يعيد السكربت عدّ الحضور كله من جدول النموذج، ثم يحدّث الأعداد ورقم اليوم والتاريخ وينشر الصفحة.

---

## Technical notes (English)

A static page served by GitHub Pages. `index.html` is generated, so don't edit it by hand.

| File | What it is |
|---|---|
| `attendance.py` | Recounts attendance from the form's sheet and builds `index.html` |
| `data.json` | Participants (id, name, count) and per-day history with form times |
| `index.html` | The generated page, with the images embedded |
| `mosque.jpg`, `logo-small.webp` | Images embedded into the page |
| `gallery/banner-dayN.jpg` | Daily group banners (1600 px) shown at the bottom of the page |
| `.github/workflows/daily.yml` | Daily job (currently disabled; the update runs from a PC cron job instead) |

### Commands

```sh
SHEET_ID=... python3 attendance.py sync   # recount from the Google Form sheet and rebuild
python3 attendance.py sync export.csv     # same, from a downloaded CSV
python3 attendance.py build               # rebuild index.html from data.json
python3 attendance.py remove ID...        # delete participants and renumber 1..N
python3 attendance.py gallery banner-day11.jpg   # add a day's banner to the gallery and rebuild
```

How `sync` works:

- Day 1 is 2026-11-28 and the challenge runs for 40 days. Each run recounts everything from scratch, so running it twice is harmless.
- Form columns are found by their header text, so adding or reordering columns in the form doesn't break it.
- Names are normalised (hamza forms, ة/ه, ى/ي, diacritics) and matched to known participants:
  1. an exact match
  2. a hand-written alias (`ALIASES`)
  3. the same first and last name with the father's name added or missing
  4. a spelling slip of at most two letters, when it fits exactly one participant
- Names that still don't match are printed and ignored until they are added to `data.json`.
- `MANUAL` holds days added by hand, which survive every recount.

**Privacy:** the form's sheet contains phone numbers. Its ID is passed in the `SHEET_ID` environment variable (a repository secret for the workflow) and must never be committed to this public repository.
