# London Blue Plaques Explorer API

Find, explore and review 3,375 of London's commemorative plaques: who lived where, when, and what visitors think of them today.

[![CI](https://github.com/doniyor-py/blue-plaques-api/actions/workflows/ci.yml/badge.svg)](https://github.com/doniyor-py/blue-plaques-api/actions/workflows/ci.yml)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)

- **Live site:** [plaques.doniyor.dev](https://plaques.doniyor.dev)
- **API base URL:** [blue-plaques-api.onrender.com/api/v1.0](https://blue-plaques-api.onrender.com/api/v1.0)
- **Front end (Angular):** [github.com/doniyor-py/blue-plaques-fe](https://github.com/doniyor-py/blue-plaques-fe)

> The API runs on a free hosting plan that sleeps when idle, so the first request after a quiet spell can take up to a minute. Later requests are fast.

| Home | Map |
|---|---|
| ![Home page with search and featured plaques](docs/screenshots/home.png) | ![Map of plaques near the user](docs/screenshots/map.png) |

**Architecture:** Angular on Netlify → Flask API on Render → MongoDB Atlas (with GridFS for photos), and Resend for email.

---

## Features

- **3,375 real plaques** from Open Plaques, with the people they commemorate and their life events
- **Search and filters** by text, borough, colour, category, year erected, and "someone on the plaque was alive in year X"
- **Nearby plaques** with distance and walking time (`$geoNear`)
- **Check-ins and ratings** (history, condition, accessibility), with pagination, sorting and partial edits
- **Photos** re-encoded to strip location data (EXIF/GPS), with thumbnails, stored in GridFS
- **Plaque cards** in list results with `photo_thumb`, `rating` and `review_count`, worked out inside the aggregation so the visits and photos arrays are never sent
- **Analytics** for logged-in users (MongoDB aggregation pipelines): plaques per borough and decade, ratings, top-rated plaques, professions, ages, personal stats and progress
- **Accounts**: sign-up with a human check and an emailed 6-digit code, login with JWT or Google, password reset, admin role
- **Favourites** and **problem reports** reviewed by admins
- **Flask Blueprints**, rate limiting and validation on every input, and automated tests in CI

**Tech stack:** Python 3.12 · Flask (Blueprints, Flask-CORS, Flask-Limiter) · MongoDB 7 with PyMongo and GridFS · JWT (PyJWT) and bcrypt · Cloudflare Turnstile · Pillow · Resend (HTTPS email) · gunicorn · GitHub Actions

---

## Project structure

```
blue-plaques-api/
├── app.py                  creates the app, error handlers, registers the Blueprints
├── globals.py              settings from .env, MongoDB connection, collections and indexes
├── config.py               production start-up checks, local-database check
├── extensions.py           rate limiter shared by the Blueprints
├── decorators.py           @jwt_required, @admin_required
├── helpers.py              pagination, input checks, shared helpers
├── otp.py                  email sending, one-time codes, Turnstile check
├── boroughs.py             the 33 London boroughs
├── blueprints/
│   ├── plaques/plaques.py      plaques, search, nearby, random, most viewed
│   ├── visits/visits.py        check-ins and ratings (sub-documents)
│   ├── photos/photos.py        photo upload and delete
│   ├── auth/auth.py            register, login, logout, password reset
│   ├── users/users.py          profile, favourites, personal stats, admin user list
│   ├── analytics/analytics.py  aggregation pipelines
│   └── reports/reports.py      problem reports
├── scripts/
│   ├── export_public_plaques.py    official plaque data without user content, for a new database
│   └── migrate_photos_to_gridfs.py moves photos from the old uploads/ folder into GridFS
├── convert_real_data.py    turns the raw Open Plaques file into plaques.json
├── create_users.py         creates the test accounts
├── london_plaques_raw.json raw Open Plaques data
├── borough_cache.json      borough of each plaque (from postcodes.io)
├── plaques.json            the dataset to import
├── tests/                  unit tests (run against a separate test database)
├── postman/                Postman collection
├── docs/ENDPOINTS.md       full endpoint reference
├── docs/screenshots/       screenshots used in this README
├── .github/workflows/ci.yml  runs the tests on every push and pull request
├── requirements.txt        every runtime package, pinned
├── .python-version         3.12
└── .env.example
```

---

## Setup

You need **Python 3.12** and **MongoDB** (with the MongoDB Database Tools for `mongoimport`).

### 1. Install

```bash
git clone https://github.com/doniyor-py/blue-plaques-api.git
cd blue-plaques-api
python3 -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
python -m pip install -r requirements.txt
```

### 2. Settings

```bash
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

On Windows use `copy .env.example .env`, and `py` instead of `python3` when creating the virtual environment.

Paste the printed value after `SECRET_KEY=` in `.env`. The app refuses to start with a missing or weak key.

The values in `.env.example` work for local development; the only one to fill in is `SECRET_KEY`. Every setting is described under [Deploying to production](#deploying-to-production).

### 3. Database

Start MongoDB. Skip this if it already runs as a service (for example installed with the Windows installer, or started with `brew services start mongodb-community` on a Mac):

```bash
mongod --dbpath ~/data/db --fork --logpath ~/data/mongod.log
```

Load the data and the test accounts:

```bash
mongoimport --db plaquesDB --collection plaques --file plaques.json --jsonArray --drop
python create_users.py
```

No `mongoimport`? In MongoDB Compass, connect to `mongodb://localhost:27017`, create the database `plaquesDB` with the collection `plaques`, then choose Add Data → Import JSON or CSV file → `plaques.json`.

> `create_users.py` **deletes all existing users** before creating the test accounts.

### 4. Run

```bash
python app.py
```

The API runs at **http://127.0.0.1:5001**. Indexes are created automatically on startup.

### 5. Tests

With MongoDB running:

```bash
venv/bin/python -m unittest discover -s tests -t .
```

The tests use their own database, `plaquesDB_test`, which they empty and fill with sample plaques; `plaquesDB` is never touched. On Windows use `venv\Scripts\python`.

GitHub Actions runs the same command on every push and pull request (Python 3.12 with a MongoDB 7 service container, test-only settings), see `.github/workflows/ci.yml`.

---

## Front end

The Angular front end is in [github.com/doniyor-py/blue-plaques-fe](https://github.com/doniyor-py/blue-plaques-fe). To run both locally, start this API first, then follow the front end's README (`npm install`, then `npm start`) and open http://localhost:4200.

---

## Test accounts

| Username | Password | Role |
|---|---|---|
| `admin1` | `AdminPass123` | admin |
| `user0` … `user9` | `UserPass123` | user |

**Logging in:** `GET /api/v1.0/login` with Basic Auth (username or email) returns a token. Send it in the `x-access-token` header on protected routes, including all analytics routes. Tokens last 30 minutes.

**Signing up in test mode:** send `captcha_token=XXXX.DUMMY.TOKEN.XXXX` with `POST /register`. With `EMAIL_MODE=console`, the 6-digit code appears in the terminal running the app.

---

## Endpoints

The full reference, with every parameter, error message, rate limit and the front-end page that uses each route, is in **[docs/ENDPOINTS.md](docs/ENDPOINTS.md)**. A summary:

All routes start with `/api/v1.0` except `/`. **User** means any logged-in account; **Admin** means an admin account. Paginated routes accept `pn` (page) and `ps` (page size, 1–100) and return `total`, `page`, `page_size` and `pages`.

**Card fields:** `/plaques/search`, `/plaques/nearby` and `/users/me/favourites` add three fields to each plaque, for showing it as a card:

| Field | Meaning |
|---|---|
| `photo_thumb` | full URL of the thumbnail of the plaque's first photo, or `null` if it has none |
| `rating` | average of all ratings (history, condition, accessibility), rounded to 1 decimal, or `null` with no reviews |
| `review_count` | number of visits that include ratings |

### Plaques

| Method | URL | Access | Description |
|---|---|---|---|
| GET | `/` | Public | API information |
| GET | `/plaques` | Public | All plaques, paginated |
| GET | `/plaques/<id>` | Public | One plaque (adds 1 to its views); its visits and photos come from `/visits` and `/photos` |
| POST | `/plaques` | Admin | Add a plaque |
| PUT | `/plaques/<id>` | Admin | Edit a plaque (send only the fields to change) |
| DELETE | `/plaques/<id>` | Admin | Delete a plaque, its photos, reports and favourites |
| GET | `/plaques/search` | Public | Search: `q`, `borough`, `colour`, `category`, `from_year`, `to_year`, `alive_in`, `sort` (`ref`, `year`, `views`), `order`; paginated, with card fields |
| GET | `/plaques/nearby` | Public | `lat`, `lng`, `radius` (metres), `limit`; adds distance, walking minutes and card fields |
| GET | `/plaques/random` | Public | One random plaque, without its visits and photos; optional `borough` |
| GET | `/plaques/most-viewed` | Public | Most viewed plaques; `limit` 1–50 |
| GET | `/boroughs` | Public | The 33 accepted borough names |
| GET | `/colours` | Public | The accepted plaque colours |

### Visits

| Method | URL | Access | Description |
|---|---|---|---|
| GET | `/plaques/<id>/visits` | Public | Visits to a plaque, paginated; `sort` (`date`, `rating`), `order` (`asc`, `desc`) |
| POST | `/plaques/<id>/visits` | User | Check in with `history`, `condition`, `accessibility` (1–5) and an optional `note`; once per day per plaque |
| GET | `/plaques/<id>/visits/<vid>` | Public | One visit |
| PUT | `/plaques/<id>/visits/<vid>` | Owner or admin | Edit any of the ratings or the note |
| DELETE | `/plaques/<id>/visits/<vid>` | Owner or admin | Delete a visit |

### Photos

| Method | URL | Access | Description |
|---|---|---|---|
| POST | `/plaques/<id>/photos` | User | Upload a JPG, PNG or WEBP (`photo`, optional `caption`); max 5 MB, 10 per plaque |
| GET | `/plaques/<id>/photos` | Public | A plaque's photos |
| GET | `/photos/<filename>` | Public | The image file |
| DELETE | `/plaques/<id>/photos/<pid>` | Owner or admin | Delete a photo and its file |

### Accounts

| Method | URL | Access | Description |
|---|---|---|---|
| POST | `/register` | Public | `username`, `email`, `password`, `captcha_token`; emails a 6-digit code |
| POST | `/register/verify` | Public | `email`, `code`; creates the account |
| POST | `/password/forgot` | Public | `email`; emails a reset code |
| POST | `/password/reset` | Public | `email`, `code`, `new_password` |
| GET | `/login` | Basic Auth | Returns a JWT; wrong details give 401 `Wrong email, username or password` |
| POST | `/login/google` | Public | `credential` (Google ID token), `accept_terms` for a new account; returns a JWT |
| GET | `/logout` | User | Ends the token |
| GET | `/users/me` | User | Your profile |
| PUT | `/users/me/password` | User | `old_password`, `new_password` |
| DELETE | `/users/me` | User | `password`; deletes your account, visits and photos |
| GET | `/users` | Admin | All users, paginated |
| DELETE | `/users/<username>` | Admin | Delete a user and their data |

### Favourites and personal stats

| Method | URL | Access | Description |
|---|---|---|---|
| POST | `/users/me/favourites/<id>` | User | Save a plaque |
| GET | `/users/me/favourites` | User | Your saved plaques, with card fields |
| DELETE | `/users/me/favourites/<id>` | User | Remove a saved plaque |
| GET | `/users/me/stats` | User | Your visits, average rating given, boroughs visited |
| GET | `/users/me/progress` | User | Percentage of each borough's plaques you have visited |

### Analytics

All analytics routes need a login (`x-access-token` header).

| Method | URL | Access | Description |
|---|---|---|---|
| GET | `/analytics/boroughs` | User | Plaques and views per borough |
| GET | `/analytics/ratings` | User | Average ratings per borough |
| GET | `/analytics/decades` | User | Plaques erected per decade |
| GET | `/analytics/top-rated` | User | Best average rating; `min_visits`, `limit` |
| GET | `/analytics/professions` | User | People per category |
| GET | `/analytics/ages` | User | Average, youngest and oldest age at death |

### Reports

| Method | URL | Access | Description |
|---|---|---|---|
| POST | `/plaques/<id>/reports` | User | `type` (`missing`, `damaged`, `wrong_info`, `other`), `message`; 5 per hour |
| GET | `/reports` | Admin | All reports, paginated; optional `status` |
| PUT | `/reports/<rid>` | Admin | `status` (`open`, `in_progress`, `resolved`) |

---

## Usage

```bash
# search: literature plaques in Camden for people alive in 1900
curl "http://127.0.0.1:5001/api/v1.0/plaques/search?category=literature&borough=camden&alive_in=1900"

# plaques within 500 m of Trafalgar Square
curl "http://127.0.0.1:5001/api/v1.0/plaques/nearby?lat=51.508&lng=-0.128&radius=500"

# log in and check in at a plaque
TOKEN=$(curl -s -u user1:UserPass123 http://127.0.0.1:5001/api/v1.0/login | python -c "import sys, json; print(json.load(sys.stdin)['token'])")
curl -X POST -H "x-access-token: $TOKEN" -F history=5 -F condition=4 -F accessibility=3 \
     http://127.0.0.1:5001/api/v1.0/plaques/<id>/visits

# analytics need the token too
curl -H "x-access-token: $TOKEN" "http://127.0.0.1:5001/api/v1.0/analytics/top-rated?limit=5"
```

---

## Postman

`postman/Blue_Plaques_API.postman_collection.json` holds a request, with tests, for each route. Import it into Postman, set `base_url` to `http://127.0.0.1:5001/api/v1.0` and the three password variables to the test account passwords, then run the whole collection: it logs in, creates a test plaque, uses it, and deletes everything it created. Tokens are kept in the `user_token`, `user2_token` and `admin_token` variables and sent in the `x-access-token` header.

---

## Data

- **Source:** [Open Plaques](https://openplaques.org) London data (2021 dump), public domain.
- **Conversion:** `convert_real_data.py` keeps only plaques in the 33 London boroughs, finds each plaque's borough from its coordinates (postcodes.io, cached in `borough_cache.json`), splits plaques that name several people, and reads birth, death and life events from the inscriptions.
- **Test data:** the `visits`, ratings and `views` in `plaques.json` are generated for testing. Photos start empty. A cloud database is loaded from a public export without them instead, see [Loading data into a cloud database](#loading-data-into-a-cloud-database).

To rebuild `plaques.json` from the raw file: `python convert_real_data.py` (add `--offline` to use only the cache).

---

## Security

- Passwords and one-time codes are hashed with bcrypt; plain passwords are never stored.
- Logins return a JWT signed with `SECRET_KEY` (32+ random characters, checked at startup) that expires after 30 minutes. Logout, password changes and account deletion invalidate older tokens.
- Admin-only routes are protected by `@admin_required`; users can only edit or delete their own visits and photos.
- Sign-up uses a Cloudflare Turnstile human check and an emailed 6-digit code (10-minute expiry, 5 attempts, single use). Password reset gives the same reply whether or not the email exists.
- Rate limits on login, sign-up, codes, photo uploads and reports.
- All input is validated (types, ranges, lengths, IDs, boroughs, colours); errors return JSON with a 4xx status.
- Uploaded images are re-encoded with Pillow, which removes location data (EXIF/GPS), and are limited in size, pixels and number per plaque.
- Secrets live in `.env`, which is excluded from Git; `.env.example` contains no real values.
- Dependencies are pinned in `requirements.txt` and checked with `pip-audit`.

---

## Deploying to production

### Start command

```bash
gunicorn app:app --workers 1 --threads 4 --bind 0.0.0.0:$PORT
```

`$PORT` is the port your host gives the app. Never use `python app.py` or Flask's debug mode in production.

**Why one worker:** with the default `RATELIMIT_STORAGE_URI=memory://`, each gunicorn worker keeps its own rate-limit counts, so with several workers every limit would be multiplied by the number of workers. One worker with four threads handles concurrent requests while keeping the limits exact. To run more workers, first set `RATELIMIT_STORAGE_URI` to a shared store such as Redis.

### Environment variables

Set these in the host's settings or secret store, never in the repository.

| Variable | What it does | Production value |
|---|---|---|
| `APP_ENV` | `development` (default) or `production`. In production the app refuses to start if any setting marked *checked* below is unsafe, naming the variable but never its value, and it trusts the host's proxy headers (Werkzeug `ProxyFix`) so rate limits see the real client IP and photo links use `https` | `production` |
| `SECRET_KEY` | Signs login tokens. Must be 32+ random characters (checked in every environment) | A new random key, used only in production |
| `MONGO_URI` | MongoDB connection string. Default `mongodb://localhost:27017` | *Checked:* must be set and must not point at localhost. Use a dedicated user with `readWrite` on the app's database only, over TLS |
| `MONGO_DB` | Database name. Default `plaquesDB` (the tests use `plaquesDB_test`) | Your database name |
| `FRONTEND_ORIGINS` | Websites allowed to call the API from a browser (CORS), separated by commas. Default `http://localhost:4200,http://127.0.0.1:4200` | *Checked:* must be set, e.g. `https://plaques.example.com` |
| `TURNSTILE_SECRET` | Cloudflare Turnstile secret for the sign-up human check | *Checked:* a real secret, not one of Cloudflare's test keys. Restrict the widget to your domain in the Cloudflare dashboard |
| `EMAIL_MODE` | `console` prints emails (with their codes) in the log; `smtp` sends them through a mail server; `resend` sends them through the Resend HTTPS API. Default `console` | *Checked:* `resend` (or `smtp`, see below) |
| `RESEND_API_KEY` | Resend API key, sent as a Bearer token; required when `EMAIL_MODE=resend` | *Checked when `resend`:* must be set |
| `EMAIL_FROM` | Sender for `resend`, e.g. `Blue Plaques Explorer <no-reply@mail.example.com>`, on a domain verified in Resend | *Checked when `resend`:* must be set |
| `SMTP_USER`, `SMTP_PASSWORD` | Mail account used to send codes; required when `EMAIL_MODE=smtp` | Only if you use `smtp` |
| `SMTP_HOST`, `SMTP_PORT` | Mail server, reached over SSL. Default `smtp.gmail.com` and `465` | Only if you use `smtp` |
| `GOOGLE_CLIENT_ID` | Optional; enables "Continue with Google" | The OAuth client ID for your production domain |
| `RATELIMIT_STORAGE_URI` | Where rate-limit counts are kept. Default `memory://` (per process, reset on restart) | `memory://` with one worker, or e.g. `redis://host:6379` to share counts |
| `FLASK_DEBUG` | `1` turns on Flask's debugger when running `python app.py` | *Checked:* must not be `1` |

**Sending email in production:** many free hosting plans block outgoing SMTP ports (25, 465 and 587), so `smtp` would fail there. Production therefore uses `EMAIL_MODE=resend`, which sends each email with one HTTPS request to Resend (`https://api.resend.com/emails`, 10-second timeout). Verify your sending domain in Resend and use an address on it for `EMAIL_FROM`. `smtp` still works on hosts that allow it.

If sending an email fails (a network error, a timeout, or an error reply from the mail service), sign-up answers `503` so the user can try again, and password reset gives its usual reply so it never reveals which emails have accounts. Only the error type, or the reply's status code, is written to the server log: never the API key or the reply body.

### Loading data into a cloud database

Don't import `plaques.json` into a live database: it contains generated test check-ins. Load the public export instead, which keeps the official plaque data (titles, inscriptions, people, locations, boroughs and so on) and resets everything users create to a fresh plaque's defaults: `visits` and `photos` become empty lists and `views` becomes 0.

1. Make the export from your local database (it only reads; set `MONGO_DB` if yours isn't `plaquesDB`):

   ```bash
   python scripts/export_public_plaques.py
   ```

   This writes `export/plaques_public.json` (the `export/` folder is not committed).

2. Import it into the cloud database, using the same connection string as `MONGO_URI` (keep it out of your shell history, for example by reading it from a file):

   ```bash
   mongoimport --uri "$MONGO_URI" --db plaquesDB --collection plaques --file export/plaques_public.json --jsonArray --drop
   ```

3. Start the API once so it creates its indexes, then create the first admin account by signing up and setting `admin: true` on it in the database. `create_users.py` only runs against a local database.

Photos live in GridFS (bucket `photos`, in the same database). To move photos from an older install that kept them in `uploads/`, run `python scripts/migrate_photos_to_gridfs.py` with that database's `MONGO_URI` and `MONGO_DB`; it only reports what it would do until you add `--apply`, and it is safe to run twice.

### Also before going live

- Serve the API and the front end over HTTPS only, with an HSTS header.
- Configure a Content-Security-Policy (allowing Google Identity Services, Cloudflare Turnstile and Stadia Maps), HSTS, `X-Content-Type-Options`, `Referrer-Policy` and `Permissions-Policy: geolocation=(self)` on the web server that hosts the Angular site.
- Never run `create_users.py` against a live database: it deletes every account and creates test accounts with published passwords. It refuses to run unless `MONGO_URI` points at localhost.

---

## Known limitations

- Categories come from Open Plaques and are sometimes inaccurate; many plaques are in the category "other".
- Birth, death and life events are read from inscription text, so a small number of names or dates may be incomplete.
- By default rate limits are stored in memory, so they reset when the app restarts and the API should run as a single process (see [Deploying to production](#deploying-to-production)).
- Uploaded photos are stored in MongoDB GridFS, so the database grows with every photo (at most 10 per plaque, resized to 1600 px).

---

## Author

**Doniyor Mekhmonov** · [github.com/doniyor-py](https://github.com/doniyor-py)

Plaque data © [Open Plaques](https://openplaques.org) contributors, public domain.