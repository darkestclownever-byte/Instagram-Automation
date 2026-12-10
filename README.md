# 🎬 Reel Studio — Instagram Bulk Reels Automation

Ek saath **bahut saari Reels upload** karo. App khud:

1. **Caption** likhta hai (hook + body + CTA) — brief se, Hinglish / English / हिंदी me
2. **Hashtag + SEO plan** banata hai — 3-tier mix (broad / mid / niche), spam tags filter
3. **Best posting time** nikalta hai — benchmark curves + niche + aapka own reach data
4. **Reach score (0–100)** deta hai, saath me exactly kya fix karna hai
5. **Queue lagata hai** aur due time pe **Instagram pe publish** karta hai (Graph API)
6. **Insights** wapas laake analytics me dikhata hai

Sab kuch official **Instagram Graph API** se hota hai — koi private/unofficial hack nahi, isliye account ban ka risk nahi.

---

## ⚡ Quick start

```bash
./run.sh                 # venv + deps + server (http://localhost:8000)
```

ya manually:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Khol lo **http://localhost:8000** → pehli baar me **“✨ Demo data se dekho”** dabao,
poora flow (captions, scores, schedule, analytics) bina token ke dikh jayega.

Requirements: Python 3.10+. Koi ffmpeg / Node / database install nahi chahiye
(SQLite + ek chhota pure-Python MP4 parser andar hi hai).

---

## 🧠 Pipeline kaise chalta hai

```
Upload (bulk)                       app/static  →  app/main.py
   │
   ├─ MP4 probe        duration · 9:16 · fps · codec · audio · size      app/mediaprobe.py
   ├─ niche detect     "paneer bowl recipe" → food                       app/services/text.py
   ├─ caption          hook + body + CTA (brief-driven, LLM optional)    app/services/caption.py
   ├─ hashtags         3-tier mix + keyword + location + brand           app/services/hashtags.py
   ├─ reach score      8 components, 100 points + fixes                  app/services/scoring.py
   ├─ posting time     benchmark curve − competition + niche + history   app/services/timing.py
   └─ queue/ publish   due → container → publish → insights              app/services/scheduler.py
```

**Score ke 8 parts:** hook (15) · keywords/SEO (15) · caption structure (10) ·
hashtag plan (15) · posting time (15) · video specs (15) · engagement triggers (10) ·
uniqueness vs queue (5).

**Timing engine layers:** benchmark hour curves (Iconosquare/Buffer/Later/Adobe
studies ka consensus) → niche shift (gym 5–8 am, comedy raat, food lunch+dinner) →
competition penalty (noon sabse crowded) → aapke published reels ka reach →
hard rules (posting days, min gap, daily cap). Slots **din ke hisaab se fill** hote
hain, isliye 20 reels 3 hafte me nahi bikhrte — aapke cap ke hisaab se agle dinon
me lag jaate hain.

---

## 🔐 Dry run vs Live

| Mode | Kya hota hai |
|---|---|
| **Dry run** (default) | Sab kuch simulate — publish, metrics, analytics. Token ki zaroorat nahi. |
| **Live** | Asli Instagram pe publish + asli insights. |

### Live karne ke liye (10 minute)

1. Instagram account ko **Business** banao (Creator se API publish nahi hota).
2. [developers.facebook.com](https://developers.facebook.com) → **Create app** → type *Business*.
3. App me **Instagram** product add karo, apna business account connect karo.
   Permission: `instagram_business_content_publish` + `instagram_business_manage_insights`.
   App review ke bina bhi **apne hi account** pe kaam karta hai (development mode).
4. **Access token** banao (Graph API Explorer se). Long-lived token ~60 din chalta hai.
5. **IG user id** lao: `GET /me/accounts` → page id → `GET /{page-id}?fields=instagram_business_account`.
6. Settings me **token paste** karo → **🔍 Auto-detect account** dabao → app khud
   IG business id, username, followers aur quota nikaal lega → mode **Live** →
   **✅ Live publish checklist** chala kar saare blockers clear karo.

### ⚠️ Video public URL chahiye

Meta ka server video **khud download** karta hai, file upload endpoint nahi hai. Do options:

* Har reel me **hosted URL** daalo (S3 / Cloudinary / R2 / koi CDN), ya
* App ko public host pe deploy karo (Railway/Render/VPS) aur
  `PUBLIC_MEDIA_BASE_URL=https://aapka-domain.com` set karo — app `/media/<file>`
  pe wahi file serve karta hai.

Localhost pe live publish kaam nahi karega (Meta `localhost` tak nahi pahunch sakta).

---

## 📊 Limits jo app khud enforce karta hai

| Rule | Value |
|---|---|
| API posts / 24h | 100 (Meta limit), app `daily_cap` se aur tight rakhta hai |
| Reel specs | 9:16 · 5–90s · H.264/AAC · ≤100 MB · 23–60 fps |
| Container valid | 24 ghante (expire hone se pehle publish) |
| Hashtags | 3–30 (default 12, 3-tier mix) |
| Caption | 2200 chars |
| Duplicate captions | queue me similarity check + warning |

---

## ⚙️ Settings (UI se, ya `.env`)

`.env.example` copy karo → `.env`. UI wale settings DB me rehte hain, env sirf
boot-time defaults ke liye hai.

| Key | Matlab |
|---|---|
| `niche`, `language`, `tone` | default content voice (niche auto-detect on/off) |
| `brand_name`, `brand_hashtag`, `location` | branded + local hashtags |
| `hashtag_count`, `hashtag_strategy` | 12 tags, `balanced` / `broad` / `niche` |
| `daily_cap`, `min_gap_minutes`, `posting_days`, `avoid_hours` | schedule rules |
| `allow_late_night` | 12–6 am low-competition slots allow |
| `publish_mode` | `dry_run` / `live` |
| `public_media_base_url` | public host jo `/media/*` serve kare |
| `llm_enabled`, `llm_base_url`, `llm_api_key`, `llm_model` | optional AI captions (OpenAI-compatible) |
| `followers` | reach estimate ka base (Test connection se auto-fill) |

LLM optional hai: template engine default hai, LLM fail ho jaye to wapas
template pe aa jata hai (caption kabhi khaali nahi jaata).

---

## 🗂 Project structure

```
app/
  main.py             FastAPI routes + bulk pipeline
  db.py               SQLite schema, settings, activity log
  mediaprobe.py       dependency-free MP4/MOV inspector + Reels preflight
  knowledge/
    niches.py         niche → hashtag tiers, seed keywords
    copy.py           hooks, CTAs, body pools, emoji, playbook
    timing.py         hour curves, competition, niche shifts, benchmarks
  services/
    caption.py        caption generator (+ optional LLM)
    hashtags.py       tiered hashtag builder + validator
    scoring.py        0–100 reach score + fixes
    timing.py         best-slot engine (day-by-day fill)
    instagram.py      Graph API client (container → publish → insights)
    scheduler.py      background worker (publish due, retry, insights)
static/               UI (vanilla JS, no build step)
data/                 sqlite db + uploaded videos (gitignored)
```

---

## 🧪 API cheat-sheet

```
POST /api/upload            multipart: files[], topic, brief, niche, language, auto_process
POST /api/generate-all      sab drafts ko caption + schedule
POST /api/reels/{id}/generate   rewrite (seed se variety)
PATCH /api/reels/{id}       caption/topic/brief/hashtags edit + rescore
POST /api/reels/{id}/schedule   auto best slot (ya {"ts": unixtime})
POST /api/reels/{id}/publish-now
GET  /api/slots?count=6     best upcoming slots
GET  /api/analytics         predicted vs actual, best hours, top tags
GET  /api/export.csv        poora queue/captions CSV me
POST /api/demo              demo data, DELETE /api/demo hatane ke liye
```

---

## 📌 Notes

* **Sirf official API** — unofficial libraries (instagrapi type) fast hote hain par
  account suspend karwa sakte hain. Yahan wo intentionally nahi hai.
* API se **trending audio / Instagram music library** nahi lagti. Audio video file
  ke andar hona chahiye (`audio_name` sirf label set karta hai).
* Reels **cover/thumbnail**: `cover_url` ya `thumb_offset` (ms) support hai.
* Benchmark times **audience ke local timezone** me hote hain — Settings me
  `timezone` sahi rakho (default `Asia/Kolkata`).
* Har account ka peak alag hota hai: 2 hafte test karo, phir Analytics ke
  “Best hours” se confirm karo — engine apne aap us data ko weight dena shuru kar deta hai.

---

## ❓ “Ye mere account pe publish kaise karega?”

App aapke account me login **nahi** karta (password kabhi nahi maangta). Meta ka
official content-publishing API use karta hai, jisme permission ka carrier
**access token** hota hai:

```
aapka token + IG business id
        │
        ├─ POST /{ig-user-id}/media       media_type=REELS, video_url, caption
        │        └─ Meta khud video download karta hai (isliye public URL)
        ├─ GET  /{container-id}           jab tak status_code=FINISHED
        ├─ POST /{ig-user-id}/media_publish  creation_id → reel live 🎉
        └─ GET  /{media-id}/insights      reach · plays · saves · shares
```

* Token **60 din** chalta hai, kabhi bhi Meta dashboard se revoke kar sakte ho.
* App `daily_cap` + Meta ka 24h/100-post quota dono respect karta hai.
* Ek baar `dry_run` me poora flow test karo, phir `live`.

**Auto-detect:** token se account khud mil jata hai — Instagram Login token (`IG…`)
ke liye `graph.instagram.com/me`, Facebook Login token (`EAA…`) ke liye
`/me/accounts` → page → `instagram_business_account`.
