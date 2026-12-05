# Deploying to Vercel + Supabase

The live site runs as one Vercel project:

- **Frontend:** the React app (`frontend/`) is built to static files.
- **API:** the Flask API (`backend/`) runs as a Python serverless function (`api/index.py`). Every `/api/*` request goes to it (see `vercel.json`).
- **Database:** Supabase Postgres replaces the local MySQL.
- **Meal photos:** stored in the database (`meal_photos` table), so no Supabase Storage bucket is needed.

Local development is unchanged: XAMPP MySQL, `python run.py` and `npm run dev`.

## What moves to Supabase

`flask --app run copy-staff` copies these from your local MySQL:

| Copied | Not copied |
|---|---|
| Every staff account: employee no., names, surname, job title, email, phone, department, role | Passwords: each person creates a new one at first login, confirming their surname |
| The LADOL Staff List entries (rebuilt from the accounts) | Orders / transactions and wallet top-ups |
| Department names, role names, Settings (prices, serving windows, top-up deadline) | Client companies and their contractors (re-import with `import-customers` if needed) |
| | Meal photos (upload them again in Menu Management) |

The Administrator account (`ADMIN_EMPLOYEE_NO` in `backend/.env`) gets `ADMIN_PASSWORD` from `backend/.env` as its password. Change it after the first login.

## 1. Create the Supabase project

1. Go to https://supabase.com and create a project.
   - Pick the region closest to Lagos (for example London, `eu-west-2`).
   - Save the database password somewhere safe.
2. Click **Connect** at the top of the project. Copy two connection strings and replace `[YOUR-PASSWORD]` in each:
   - **Session pooler** (port `5432`): used once from your PC to copy the staff.
   - **Transaction pooler** (port `6543`): used by Vercel.

   If the password contains characters such as `@ : / ? #`, URL-encode them (for example `@` → `%40`).

## 2. Copy the staff into Supabase (from this PC)

XAMPP MySQL must be running. In PowerShell, from the `backend` folder:

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DATABASE_URL = "<Session pooler connection string>"
flask --app run copy-staff
Remove-Item Env:DATABASE_URL
```

`copy-staff` does the following:

- Creates all tables in Supabase.
- Turns on row level security on every table, so Supabase's public REST API can't read them. The app itself is unaffected.
- Adds the LADOL company, staff menu, roles and default settings.
- Copies the staff from MySQL.

It prints what it copied, for example `Staff copied: 381 added, 1 updated (382 in the source)`. Running it again is safe: existing staff are updated and nothing is duplicated.

Setting `DATABASE_URL` only in that PowerShell window keeps your local app on MySQL. `Remove-Item` clears it again.

## 3. Create the Vercel project

1. Push the code to GitHub (already set up: `padole/ladol-meal-ticketing`).
2. At https://vercel.com, click **Add New → Project** and import the repository.
   - Root Directory: leave it as the repository root.
   - Framework preset: **Other**. `vercel.json` already sets this (`"framework": null`), plus the build command, output folder and API routing. If Vercel picks **Flask** on its own, change it back to **Other**.
3. Before deploying, add these **Environment Variables**:

| Name | Value |
|---|---|
| `DATABASE_URL` | the **Transaction pooler** connection string (port `6543`) |
| `SECRET_KEY` | a long random value; generate one with `python -c "import secrets; print(secrets.token_hex(32))"`. The API refuses to start without it. |
| `ADMIN_EMPLOYEE_NO` | same as in `backend/.env` |

   Type only the value (e.g. the connection string), nothing else. `APP_TIMEZONE` is optional and not needed: it
   defaults to `Africa/Lagos`; if you add it, its value must be exactly `Africa/Lagos`.

4. Click **Deploy**.
5. In **Settings → Functions**, set the function region to the one nearest your Supabase region (for example London, `lhr1`). Every query crosses between the two, so keeping them close makes pages faster.
6. Open `https://<your-project>.vercel.app`:
   - `/api/health` should return `{"status":"ok"}`.
   - Log in with the Administrator account.

Later pushes to `main` redeploy automatically.

## Things that work differently when hosted

- **Time zone:** dates, serving windows and the top-up deadline use Lagos time (`APP_TIMEZONE`), even though Vercel's servers run on UTC.
- **Upload limit:** meal photos are limited to 4 MB, because Vercel rejects request bodies over 4.5 MB.
- **Cookies:** login cookies are marked Secure (HTTPS only) on Vercel.
- **CLI commands** (`import-staff`, `import-customers`, `reset-password`, …) run from your PC against Supabase. Set `$env:DATABASE_URL` as in step 2, run the command, then remove it again:

  ```powershell
  $env:DATABASE_URL = "<Session pooler connection string>"
  flask --app run reset-password EMP000123
  Remove-Item Env:DATABASE_URL
  ```

## Troubleshooting

| Problem | Fix |
|---|---|
| `/api/...` returns 500 right after deploying | Vercel → Project → **Logs**. Usually `DATABASE_URL` or `SECRET_KEY` is missing or wrong. |
| `password authentication failed` | Wrong database password, or special characters not URL-encoded. |
| `copy-staff` can't connect | Use the **Session pooler** string; the "Direct connection" one needs IPv6. |
| `could not parse requirements.txt` | The root `requirements.txt` must list the packages itself (it does); don't change it to `-r backend/requirements.txt`. |
| Every `/api/...` call returns 404 | Framework preset must be **Other** (Settings → Build and Deployment). |
| Pages are slow | Put the Vercel function region next to the Supabase region (step 3.5). |
