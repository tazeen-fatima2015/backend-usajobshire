# USAJobs Hire Solutions — Flask API

Backend for the contact form on the static Hostinger site.
Receives form submissions, stores them in SQLite, and exposes an admin API that `admin.html` consumes.

---

## Project structure

```
usajobs-api/
├── app.py            ← All application code (single file, intentional)
├── requirements.txt  ← Pinned Python dependencies
├── Procfile          ← Start command for Railway / Heroku
├── render.yaml       ← Zero-config Render deployment blueprint
├── .env.example      ← Template for local environment variables
├── .gitignore
└── README.md
```

---

## API reference

### Public

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/health` | Health-check — returns `{ status: "ok" }` |
| `POST` | `/api/submit` | Save a contact form submission |
| `GET`  | `/api/config` | Return live contact details for the site frontend |

**POST /api/submit — request body**
```json
{
  "name":    "Jane Smith",
  "email":   "jane@example.com",
  "phone":   "+1 555 000 0000",
  "jobs":    "GS-13 Program Analyst",
  "service": "Federal Career Blueprint — $169",
  "message": "I need help with my USAJOBS application."
}
```

### Admin (all require `X-Admin-Token` header)

| Method | Path | Description |
|--------|------|-------------|
| `POST`   | `/api/admin/login`                     | Verify password → return token |
| `GET`    | `/api/admin/submissions`               | List all submissions, newest first |
| `POST`   | `/api/admin/submissions/<id>/read`     | Mark one submission as read |
| `DELETE` | `/api/admin/submissions/<id>`          | Delete one submission |
| `GET`    | `/api/admin/config`                    | Get all site config key/value pairs |
| `POST`   | `/api/admin/config`                    | Upsert one or more site config keys |

**Auth flow** — `admin.html` does this automatically:
1. `POST /api/admin/login` with `{ password }` → receives `{ ok, token }`
2. Sends `X-Admin-Token: <token>` header on every subsequent admin request

---

## Environment variables

Set these in the Render or Railway dashboard. Never put them in code.

| Variable | Default | Description |
|----------|---------|-------------|
| `ADMIN_PASSWORD` | `admin123` | Admin panel password — **change this** |
| `ALLOWED_ORIGIN` | `*` | CORS allowed origin, e.g. `https://yourdomain.com` |
| `DB_PATH` | `/tmp/usajobs.db` | SQLite file path — use `/data/usajobs.db` with a Render Disk |
| `PORT` | `5000` | Injected automatically by Render / Railway |

---

## Local development

```bash
# 1 — Clone and enter the directory
git clone <your-repo>
cd usajobs-api

# 2 — Create virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3 — Install dependencies
pip install -r requirements.txt

# 4 — Set environment variables
cp .env.example .env
# Edit .env — change ADMIN_PASSWORD at minimum

# 5 — Run
python app.py
# Server starts at http://localhost:5000
```

Test the health-check:
```bash
curl http://localhost:5000/health
# { "service": "USAJobs Hire Solutions API", "status": "ok" }
```

Test a form submission:
```bash
curl -X POST http://localhost:5000/api/submit \
  -H "Content-Type: application/json" \
  -d '{"name":"Test User","email":"test@example.com","service":"Federal Resume — $99"}'
# { "message": "Submission received.", "ok": true }
```

---

## Deploy to Render (recommended — free tier available)

### Option A — Blueprint (fastest, one click)

1. Push this repo to GitHub.
2. In Render: **New → Blueprint** → connect your repo.
3. Render reads `render.yaml` and creates the service automatically.
4. In the Render dashboard → **Environment** → update `ADMIN_PASSWORD` and `ALLOWED_ORIGIN`.

### Option B — Manual

1. In Render: **New → Web Service** → connect your repo.
2. Set:
   - **Runtime:** Python
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app --bind 0.0.0.0:$PORT --workers 2 --timeout 120`
3. Under **Environment Variables**, add `ADMIN_PASSWORD` and `ALLOWED_ORIGIN`.
4. Click **Deploy**.

### Persistent database on Render

Free-tier Render containers reset on each deploy, which wipes `/tmp/usajobs.db`.
To keep data across deploys:

1. In Render: **New → Disk** → mount path `/data`, size 1 GB.
2. Add environment variable: `DB_PATH=/data/usajobs.db`.

---

## Deploy to Railway

1. Push this repo to GitHub.
2. In Railway: **New Project → Deploy from GitHub Repo** → select your repo.
3. Railway auto-detects Python and reads `Procfile`.
4. Under **Variables**, add `ADMIN_PASSWORD`, `ALLOWED_ORIGIN`, `DB_PATH`.
5. Click **Deploy**.

Railway provides a persistent volume — set `DB_PATH` to a path on that volume.

---

## Connect to Hostinger frontend

After deployment, Render / Railway gives you a public URL like:

```
https://usajobs-api.onrender.com
```

Open `config.js` on Hostinger and set:

```js
API_BASE_URL: 'https://usajobs-api.onrender.com',
```

Also set:

```
ALLOWED_ORIGIN=https://yourdomain.hostinger.com
```

in your Render / Railway environment variables so CORS allows requests from your site.

---

## Security notes

- The admin token is `SHA-256(ADMIN_PASSWORD)`. It is stateless — no session table.
- Use a strong, unique `ADMIN_PASSWORD` in production (16+ random characters).
- Set `ALLOWED_ORIGIN` to your exact domain — never leave it as `*` in production.
- The `X-Forwarded-For` IP is logged per submission for reference.
- The API does not send emails. For email notifications, add an SMTP call inside `submit()` using Python's built-in `smtplib` or a service like SendGrid / Resend.
