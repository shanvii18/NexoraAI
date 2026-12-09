# Deploying NEXORA for free

The frontend is already on Vercel. To make uploads work on the live site, the
FastAPI backend needs a home and a database. Everything below is on free tiers
with **no credit card**. It takes about 15 minutes.

```
Browser ──► Vercel (React frontend) ──► Render (FastAPI, Docker) ──► MongoDB Atlas (M0)
                                                   └──────────────► Gemini API (free tier)
```

## 1. Gemini API key (2 min)

1. Open https://aistudio.google.com/apikey and sign in.
2. **Create API key** and copy it. Keep it secret: never commit it.

## 2. MongoDB Atlas free cluster (5 min)

1. Sign up at https://www.mongodb.com/cloud/atlas/register.
2. **Create** → choose the **M0 Free** tier → any region near you.
3. **Database Access** → add a user with a strong password (role: *Read and write to any database*).
4. **Network Access** → **Add IP Address** → `0.0.0.0/0`. Render's free tier has no fixed IP, so this is required. The password still protects the database.
5. **Connect** → **Drivers** → copy the connection string. It looks like
   `mongodb+srv://USER:PASSWORD@cluster0.xxxxx.mongodb.net/?retryWrites=true&w=majority`.
   Put your real password in place of `<password>`.

## 3. Render: deploy the API (5 min)

1. Sign up at https://render.com with your GitHub account.
2. **New** → **Blueprint** → select the `NexoraAI` repository. Render reads [`render.yaml`](../render.yaml).
3. When asked, paste:
   - `GEMINI_API_KEY` → the key from step 1
   - `MONGODB_URI` → the connection string from step 2
4. **Apply**. The first Docker build takes a few minutes.
5. Open `https://<your-service>.onrender.com/health`. You should see
   `{"status":"ok","service":"nexora-backend"}`.
6. Open `https://<your-service>.onrender.com/api/config` and check that
   `gemini_configured` and `database_connected` are both `true`.

> Free Render services **sleep after 15 minutes idle** and take 1-2 minutes to wake.
> `.github/workflows/keep-warm.yml` pings `/health` every 10 minutes to keep the API
> awake (free on a public repo; set a repository variable `API_URL` if your URL differs).
> If a visitor still hits a cold start, the site shows a "Waking up the free API server"
> banner and keeps retrying for up to 150 seconds instead of falling back to sample data.

## 4. Vercel: point the frontend at the API (2 min)

1. Vercel → your project → **Settings** → **Environment Variables**.
2. Add `VITE_API_BASE` = `https://<your-service>.onrender.com` (no trailing slash) for **Production**.
3. **Deployments** → latest → **Redeploy**. `VITE_*` variables are baked in at build time, so a redeploy is required.

## 5. Check the live site

1. Open https://nexora-ai-opal-tau.vercel.app/ingestion.
2. Click **Use sample catalogue** → **Start Enrichment**.
3. Within a minute or two, 13 rows are processed and 1 duplicate is skipped. Flagged rows appear in **Review Queue**, and **Dashboard** shows real numbers.

## Troubleshooting: `database_connected` is `false`

Open `https://<your-service>.onrender.com/health/db`. When the database is down, it says why
in the `issue` field (it never shows your password):

| `issue` | Meaning | Fix |
|---|---|---|
| `not_configured` | `MONGODB_URI` is not set, so the API tried `localhost` | Render → service → **Environment** → add `MONGODB_URI` → **Save, rebuild and deploy** |
| `unreachable` | Atlas did not answer | Atlas → **Network Access** → **Add IP Address** → **Allow access from anywhere** (`0.0.0.0/0`); check the cluster isn't paused |
| `auth_failed` | Wrong username or password | Atlas → **Database Access** → **Edit** user → set a new password using only letters and digits → put it in `MONGODB_URI` on Render |
| `invalid_uri` | The connection string is malformed | Replace `<password>` (including the `< >`) with the real password; no spaces |

After changing an environment variable, Render redeploys automatically. Wait for **Live**, then
check `/health/db` again. The same reason appears in the Render **Logs** as
`MongoDB unavailable at startup [...]`.

## Demo safety limits

Every row is one Gemini call, and a public link can be used by anyone. `render.yaml`
therefore sets `MAX_ROWS_PER_RUN=50` and `PIPELINE_CONCURRENCY=3`. If the free
Gemini quota runs out, rows fail with a clear message. They never fall back to
fake data.

## Run everything locally instead

```powershell
copy backend\.env.example backend\.env   # add GEMINI_API_KEY
docker compose up --build                # MongoDB + API on http://localhost:8010
npm install; npm run dev                 # frontend on http://localhost:8080
```
