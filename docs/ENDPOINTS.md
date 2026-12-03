# Endpoint summary

Every route of the London Blue Plaques Explorer API, taken from the blueprints in `blueprints/`. For setup and an overview, see the [README](../README.md).

## Basics

**Base URL:** `http://127.0.0.1:5001/api/v1.0`. All URLs below are relative to it, except `GET /`, which is at the server root.

**Request bodies** are form fields (`multipart/form-data` or `application/x-www-form-urlencoded`), not JSON. Responses are JSON, except the image files from `GET /photos/<filename>`.

**Authentication**

1. `GET /login` with HTTP Basic auth (username or email, and password) returns `{"token": "..."}`.
2. Send the token in the `x-access-token` header on every protected route.
3. Tokens are JWTs signed with HS256 and expire after **30 minutes**.
4. `GET /logout` adds the token to a blacklist, so it stops working at once. Blacklist entries are deleted automatically when the token would have expired anyway. Changing the password and deleting the account also log the token out, and a password change makes every older token invalid.

**Access levels**

| Access | Meaning |
|---|---|
| Public | no token needed |
| User | any logged-in account |
| Owner | the account that created the item (an admin may also delete, but not edit, other people's visits) |
| Admin | an account with `admin: true` |

Every route that needs a login can return these errors:

| Status | Error |
|---|---|
| 401 | `Token is missing` · `Token is invalid` · `Token has expired, please log in again` · `Token has been logged out` · `Password was changed, please log in again` · `Account no longer exists` |
| 403 | `Admin access required` (admin routes only) |

**Pagination:** paginated routes accept `pn` (page, default 1, 1–100000) and `ps` (page size, default 10, 1–100) and return `total`, `page`, `page_size` and `pages` next to the list. Errors: 400 `pn and ps must be whole numbers` · `pn must be between 1 and 100000` · `ps must be between 1 and 100`. In the tables below, "pagination errors" means these three.

**Errors** always have the form `{"error": "..."}` with a 4xx or 5xx status. These can come from any route:

| Status | Error |
|---|---|
| 404 | `Route not found - check the URL` |
| 405 | `Method not allowed on this route` |
| 413 | `File is too large, maximum 5 MB` |
| 429 | `Too many requests, please try again later` (with a `limit` field naming the limit) |
| 500 | `Something went wrong on the server` |

**Rate limits** count per IP address unless the table says "per account" or "per email". They are kept in memory, so they reset when the API restarts. Routes with "–" have no limit.

**Card fields:** `/plaques/search`, `/plaques/nearby` and `/users/me/favourites` add `photo_thumb` (full URL of the first photo's thumbnail, or `null`), `rating` (average of all ratings, 1 decimal, or `null`) and `review_count` (visits with ratings) to every plaque.

**Front-end pages** are named after the page titles in the Angular app: Home `/`, Browse plaques `/plaques`, Plaque `/plaques/:id`, Map `/nearby`, Insights `/insights`, Log in `/login`, Sign up `/signup`, Reset your password `/forgot-password`, My profile `/profile`, Account settings `/account`, and the admin pages Users `/admin/users`, Reports `/admin/reports` and Add/Edit plaque `/admin/plaques/...`. In parameter lists, a `*` marks a required field.

---

## Auth

| Method | URL | Access | Rate limit | Parameters | Success | Errors | Front-end page |
|---|---|---|---|---|---|---|---|
| POST | `/register` | Public | 30/hour; 5/hour per email (only counted when a code is sent) | form: `username`\*, `email`\*, `password`\*, `accept_terms`\* (`true`), `captcha_token`\* | 200 `{message}`; a 6-digit code is emailed | 400 `username must be 3-20 letters, numbers or _` · `A valid email is required` · `password must be 8-72 characters` · `You must accept the terms of use and privacy policy` · `Human check failed, please try again`<br>409 `Username already taken` · `Email already registered` | Sign up |
| POST | `/register/verify` | Public | 10/hour | form: `email`\*, `code`\* | 201 `{"message": "Account created, you can now log in"}` | 400 `code must be 6 digits` · `No code found - request a new one` · `Code has expired - request a new one` · `Too many wrong codes - request a new one` · `Wrong code, N tries left`<br>409 `Username or email already taken` | Sign up |
| POST | `/password/forgot` | Public | 3/hour; 3/hour per email | form: `email`\* | 200 `{message}`, the same whether or not the email is registered | – | Reset your password |
| POST | `/password/reset` | Public | 10/hour | form: `email`\*, `code`\*, `new_password`\* | 200 `{"message": "Password reset, you can now log in"}` | 400 `code must be 6 digits` · `new_password must be 8-72 characters` · `No code found - request a new one` · `Code has expired - request a new one` · `Too many wrong codes - request a new one` · `Wrong code, N tries left` | Reset your password |
| GET | `/login` | Basic auth | 10/minute | Basic auth: username or email\*, password\* | 200 `{token}` | 401 `Username and password required (Basic Auth)` · `Wrong email, username or password` | Log in |
| POST | `/login/google` | Public | 10/minute | form: `credential`\* (Google ID token), `accept_terms` (`true`, needed for a new account) | 200 `{token}`; creates an account on first use | 503 `Google sign-in is not set up on this server`<br>401 `Google sign-in failed, please try again`<br>403 `Your Google email address is not verified`<br>400 `You must accept the terms of use and privacy policy`<br>409 `Please try again` | Log in, Sign up |
| GET | `/logout` | User | – | – | 200 `{"message": "Logged out"}` | token errors | Navigation bar (every page) |

## Users

| Method | URL | Access | Rate limit | Parameters | Success | Errors | Front-end page |
|---|---|---|---|---|---|---|---|
| GET | `/users/me` | User | – | – | 200 your account without the password: `username`, `email`, `admin`, `created_at`, `terms_accepted_at`, `favourites` (plaque IDs); when set, also `password_changed_at`, `google_sub`, and `password_set: false` for Google accounts without a password | 404 `Account not found` | My profile, Account settings, Plaque |
| PUT | `/users/me/password` | User | 5 per 15 minutes per account | form: `old_password`\*, `new_password`\* | 200 `{"message": "Password changed, please log in again"}`; the token is logged out | 404 `Account not found`<br>401 `Old password is incorrect`<br>400 `new_password must be 8-72 characters` · `New password must be different from the old one` | Account settings |
| DELETE | `/users/me` | User | 5 per 15 minutes per account | form: `password`\* | 204; deletes the account, its visits and photos, and anonymises its reports | 404 `Account not found`<br>403 `Admin accounts cannot be deleted here`<br>401 `Password is incorrect` | Account settings |
| GET | `/users/me/stats` | User | – | – | 200 `{visits, avg_rating_given, boroughs, boroughs_visited}` | token errors | My profile |
| GET | `/users/me/progress` | User | – | – | 200 `[{borough, total, visited, percent}]`, highest percent first | token errors | My profile |
| GET | `/users/me/visits` | User | – | query: `pn`, `ps`, `reviewed` (`true` = only reviewed visits) | 200 paginated `visits: [{visit_id, plaque_id, title, borough, colour, date, ratings, note}]`, newest first | pagination errors | My profile |

## Plaques

| Method | URL | Access | Rate limit | Parameters | Success | Errors | Front-end page |
|---|---|---|---|---|---|---|---|
| GET | `/` (server root) | Public | – | – | 200 `{name, version, plaques, search, nearby}` (API information and example links) | – | not used |
| GET | `/plaques` | Public | – | query: `pn`, `ps` | 200 paginated `plaques`, full documents including visits and photos, by plaque number | pagination errors | not used |
| GET | `/plaques/<id>` | Public | – | query: `view` (`false` = don't count a view) | 200 one plaque without `visits` and `photos`; adds 1 to `views` | 400 `Invalid plaque ID`<br>404 `Plaque not found` | Plaque, Map (opening a shared link), Edit plaque (`view=false`) |
| GET | `/plaques/search` | Public | – | query: `q` (≤100 chars), `borough`, `colour`, `category` (each comma-separated), `from_year`, `to_year`, `alive_in`, `sort` (`ref`, `year`, `views`), `order` (`asc`, `desc`), `pn`, `ps` | 200 paginated `plaques` with card fields, without visits, photos and life events | pagination errors<br>400 `q must be 100 characters or fewer` · `Unknown borough: X (see /api/v1.0/boroughs)` · `Unknown colour(s): X` · `Unknown category: X` · `from_year and to_year must be whole numbers` · `from_year and to_year must be between 0 and 3000` · `from_year must not be after to_year` · `alive_in must be a whole number` · `alive_in must be between 0 and 3000` · `sort must be one of: ref, year, views` | Browse plaques, Home |
| GET | `/plaques/nearby` | Public | – | query: `lat`\*, `lng`\*, `radius` (metres, 1–50000, default 1000), `limit` (1–100, default 10) | 200 `[{_id, title, inscription, address, borough, category, colour, location, views, distance_m, walking_minutes, photo_thumb, rating, review_count}]`, nearest first | 400 `lat and lng are required numbers, e.g. ?lat=51.53&lng=-0.12` · `lat must be -90 to 90, lng must be -180 to 180` · `radius and limit must be whole numbers` · `radius must be between 1 and 50000 metres` · `limit must be between 1 and 100` | Map |
| GET | `/plaques/random` | Public | – | query: `borough` | 200 one random plaque without visits and photos | 400 `Unknown borough (see /api/v1.0/boroughs)`<br>404 `No plaques found` | Home ("Surprise me") |
| GET | `/plaques/most-viewed` | Public | – | query: `limit` (1–50, default 10) | 200 `[{_id, plaque_ref, title, inscription, borough, colour, location, views}]` | 400 `limit must be a whole number` · `limit must be between 1 and 50` | not used |
| GET | `/boroughs` | Public | – | – | 200 list of the 33 borough names (cached for 1 hour) | – | Home, Browse plaques, Add/Edit plaque |
| GET | `/colours` | Public | – | – | 200 list of the accepted colours (cached for 1 hour) | – | Browse plaques |

## Visits & reviews

| Method | URL | Access | Rate limit | Parameters | Success | Errors | Front-end page |
|---|---|---|---|---|---|---|---|
| GET | `/plaques/<id>/visits` | Public | – | query: `pn`, `ps`, `sort` (`date`, `rating`), `order` (`asc`, `desc`, default `desc`) | 200 paginated `visits: [{_id, username, date, note, ratings?, overall}]` | pagination errors<br>400 `Invalid plaque ID` · `sort must be one of: date, rating`<br>404 `Plaque not found` | Plaque |
| POST | `/plaques/<id>/visits` | User | – | form: `history`, `condition`, `accessibility` (1–5; all three or none), `note` (≤500 chars) | 201 `{url, _id}` | 400 `Invalid plaque ID` · `<rating> must be a whole number from 1 to 5` · `<rating> must be between 1 and 5` · `note must be 500 characters or fewer`<br>409 `You already checked in here today`<br>404 `Plaque not found` | Plaque ("I've visited") |
| GET | `/plaques/<id>/visits/<vid>` | Public | – | – | 200 one visit | 400 `Invalid plaque or visit ID`<br>404 `Plaque not found` · `Visit not found` | not used |
| PUT | `/plaques/<id>/visits/<vid>` | Owner | – | form: any of `history`, `condition`, `accessibility`, `note`. Adding a review to a plain visit needs all three ratings | 200 `{url}` | 400 `Invalid plaque or visit ID` · `<rating> must be a whole number from 1 to 5` · `<rating> must be between 1 and 5` · `note must be 500 characters or fewer` · `To review this visit, send all three ratings` · `Send at least one of: history, condition, accessibility, note`<br>403 `You can only change your own visits`<br>404 `Plaque not found` · `Visit not found` · `Plaque or visit not found` | Plaque (review form) |
| DELETE | `/plaques/<id>/visits/<vid>` | Owner or Admin | – | – | 204 | 400 `Invalid plaque or visit ID`<br>403 `You can only change your own visits`<br>404 `Plaque not found` · `Visit not found` · `Plaque or visit not found` | Plaque |

## Photos

| Method | URL | Access | Rate limit | Parameters | Success | Errors | Front-end page |
|---|---|---|---|---|---|---|---|
| POST | `/plaques/<id>/photos` | User | 10/minute; 30/day per account | form: `photo`\* (JPG, PNG or WEBP file, max 5 MB and 40 megapixels), `caption` (≤200 chars) | 201 `{_id, filename, thumb_filename, caption, username, uploaded, url, thumb_url}`; saved as WebP without location data, plus a 480 px thumbnail | 400 `Invalid plaque ID` · `Attach an image in the 'photo' field` · `Photo must be a JPG, PNG or WEBP image` · `caption must be 200 characters or fewer`<br>404 `Plaque not found`<br>409 `This plaque already has 10 photos` · `Plaque not found or already has 10 photos`<br>413 `File is too large, maximum 5 MB` | Plaque (photo gallery) |
| GET | `/plaques/<id>/photos` | Public | – | – | 200 `[{_id, filename, thumb_filename, caption, username, uploaded, url, thumb_url}]` | 400 `Invalid plaque ID`<br>404 `Plaque not found` | Plaque (photo gallery) |
| GET | `/photos/<filename>` | Public | – | – | 200 the image file, cached for 1 year | 404 `Photo not found` | Plaque (gallery and photo viewer), plaque cards on Home, Browse plaques and My profile |
| DELETE | `/plaques/<id>/photos/<pid>` | Owner or Admin | – | – | 204; deletes the photo and its thumbnail | 400 `Invalid plaque or photo ID`<br>403 `You can only delete your own photos`<br>404 `Plaque not found` · `Photo not found` | Plaque (photo gallery) |

## Favourites

| Method | URL | Access | Rate limit | Parameters | Success | Errors | Front-end page |
|---|---|---|---|---|---|---|---|
| POST | `/users/me/favourites/<id>` | User | – | – | 201 `{"message": "Added to favourites"}` | 400 `Invalid plaque ID`<br>404 `Plaque not found`<br>409 `Already in your favourites` | Plaque |
| GET | `/users/me/favourites` | User | – | – | 200 `[{_id, title, inscription, address, borough, category, colour, location, views, photo_thumb, rating, review_count}]` | token errors | My profile |
| DELETE | `/users/me/favourites/<id>` | User | – | – | 204 | 400 `Invalid plaque ID`<br>404 `Not in your favourites` | Plaque, My profile |

## Reports

| Method | URL | Access | Rate limit | Parameters | Success | Errors | Front-end page |
|---|---|---|---|---|---|---|---|
| POST | `/plaques/<id>/reports` | User | 5/hour per account | form: `type`\* (`missing`, `damaged`, `wrong_info`, `other`), `message`\* (5–500 chars) | 201 `{"message": "Thanks, an admin will check it", report_id}` | 400 `Invalid plaque ID` · `type must be one of: missing, damaged, wrong_info, other` · `message must be 5-500 characters`<br>404 `Plaque not found`<br>409 `You already reported this plaque, an admin is checking it` | Plaque ("Report a problem") |

## Analytics

All analytics routes need a login.

| Method | URL | Access | Rate limit | Parameters | Success | Errors | Front-end page |
|---|---|---|---|---|---|---|---|
| GET | `/analytics/boroughs` | User | – | – | 200 `[{borough, plaques, total_views, avg_views}]`, most plaques first | token errors | Insights |
| GET | `/analytics/ratings` | User | – | – | 200 `[{borough, visits, avg_history, avg_condition, avg_accessibility, avg_overall}]`, best first (reviewed visits only) | token errors | Insights |
| GET | `/analytics/decades` | User | – | – | 200 `[{decade, plaques}]`, oldest first | token errors | Insights |
| GET | `/analytics/top-rated` | User | – | query: `min_visits` (1–1000, default 3), `limit` (1–50, default 10) | 200 `[{plaque_id, title, inscription, borough, visits, avg_rating}]`, best first | 400 `min_visits and limit must be whole numbers` · `min_visits must be 1-1000, limit must be 1-50` | Insights |
| GET | `/analytics/professions` | User | – | – | 200 `[{role, people}]`, most first | token errors | Insights |
| GET | `/analytics/ages` | User | – | – | 200 `{people, avg_age, youngest, oldest}`, or `{"people": 0}` with no data | token errors | Insights |

## Admin

All admin routes also return 403 `Admin access required` for a non-admin token.

| Method | URL | Access | Rate limit | Parameters | Success | Errors | Front-end page |
|---|---|---|---|---|---|---|---|
| POST | `/plaques` | Admin | – | form: `inscription`\*, `colour`\*, `organisation`\*, `address`\*, `borough`\*, `erected_year`\*, `lat`\*, `lng`\*, `title`, `category` (default `other`) | 201 `{url}` of the new plaque; it gets the next plaque number | 400 `<field> must be N characters or fewer` · `Missing fields: ...` · `erected_year must be a whole number, lat and lng must be numbers` · `erected_year must be between 1800 and <this year>` · `borough must be a London borough, see /api/v1.0/boroughs` · `colour must be one of: ...` · `The location must be in Greater London: lat 51.2 to 51.8, lng -0.6 to 0.4` · `category must be one of: ...`<br>409 `Could not create the plaque, please try again` | Add plaque |
| PUT | `/plaques/<id>` | Admin | – | form: any of the fields above. An empty `title` or `category` resets it to the default. `lat` and `lng` go together | 200 `{url}` | 400 `Invalid plaque ID` · `<field> must be N characters or fewer` · `colour must be one of: ...` · `category must be one of: ...` · `erected_year must be a whole number` · `erected_year must be between 1800 and <this year>` · `Send both lat and lng as numbers` · `The location must be in Greater London: lat 51.2 to 51.8, lng -0.6 to 0.4` · `borough must be a London borough, see /api/v1.0/boroughs` · `No fields to update`<br>404 `Plaque not found` | Edit plaque |
| DELETE | `/plaques/<id>` | Admin | – | – | 204; also deletes its photo files and reports, and removes it from favourites | 400 `Invalid plaque ID`<br>404 `Plaque not found` | Plaque (admin actions) |
| GET | `/users` | Admin | – | query: `pn`, `ps` | 200 paginated `users`, without passwords and favourites, by username | pagination errors | Users |
| DELETE | `/users/<username>` | Admin | – | – | 204; deletes the account, its visits and photos, and anonymises its reports | 404 `User not found`<br>403 `Admin accounts cannot be deleted` | Users |
| GET | `/reports` | Admin | – | query: `pn`, `ps`, `status` (`open`, `in_progress`, `resolved`) | 200 paginated `reports: [{_id, plaque_id, username, type, message, status, created}]`, newest first | pagination errors<br>400 `status must be one of: open, in_progress, resolved` | Reports |
| PUT | `/reports/<rid>` | Admin | – | form: `status`\* (`open`, `in_progress`, `resolved`) | 200 `{"message": "Report status updated to <status>"}` | 400 `Invalid report ID` · `status must be one of: open, in_progress, resolved`<br>404 `Report not found` | Reports |

---

## Changes since the back-end submission (3 Nov 2026)

Taken from the Git history after commit `c5b2928` (2 Nov 2026).

**New endpoints**

- `GET /colours`: the accepted plaque colours, cached for 1 hour (also added to `/boroughs`).
- `POST /login/google`: sign in or sign up with a Google account.
- `GET /users/me/visits`: your visits and reviews, paginated, with `reviewed=true` to show only reviews.

**Changed endpoints**

- **Analytics need a login:** all six `/analytics/...` routes now return 401 without a token. `/analytics/ratings` and `/analytics/top-rated` only count visits that have ratings, and `/analytics/top-rated` now includes `title`.
- **Card fields:** `/plaques/search`, `/plaques/nearby` and `/users/me/favourites` now include `photo_thumb`, `rating` and `review_count`. Nearby and favourites also include `title`, `address` and `category`.
- **`GET /plaques/<id>`** no longer includes `visits` and `photos` (use their own routes), and `?view=false` reads a plaque without counting a view. `GET /plaques/random` also leaves out visits and photos.
- **`GET /login`** accepts an email address as well as a username, and the error is now `Wrong email, username or password`. It takes the same time whether or not the account exists.
- **`POST /register`** needs `accept_terms=true` and records when the terms were accepted. Email addresses over 254 characters are rejected.
- **Visits:** `POST /plaques/<id>/visits` works without ratings (a plain check-in, with an optional review) and returns the new `_id`. `PUT` can add a review to a plain visit when all three ratings are sent. Admins can still delete other people's visits but can no longer edit them.
- **Photos** are stored as WebP with a 480 px thumbnail. Photo objects now include `thumb_url`, and image files are cached for a year.
- **Plaque create and edit:** `category` is checked against the allowed list, and the location must be inside Greater London. On edit, an empty `title` or `category` resets it to the default.
- **Search:** `q` is limited to 100 characters, and unknown categories are rejected.
- **Reports:** `created` is returned as an ISO time with a UTC offset (`+00:00`).
- **Account deletion** (`DELETE /users/me`, `DELETE /users/<username>`) keeps the user's reports but replaces the name with `deleted account`.
- **Sign-up and reset codes:** the attempt counter is now updated in a single step, so parallel guesses cannot get more than 5 tries.

**Rate limits**

- `POST /register`: 30/hour per IP, plus 5/hour per email, counted only when a code is sent (before: 5/hour per IP).
- `POST /password/forgot`: 3/hour per email added (on top of 3/hour per IP).
- `PUT /users/me/password` and `DELETE /users/me`: 5 per 15 minutes per account.
- `POST /plaques/<id>/photos`: 30/day per account added (on top of 10/minute).

**Security**

- **CORS:** only the origins in `FRONTEND_ORIGINS` may call the API from a browser (before: any origin).
- **Security headers** on every response: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` and `Referrer-Policy: no-referrer`. Responses to logged-in requests and to `/login` also send `Cache-Control: no-store`.
- **Tokens** must contain `exp`, `iat` and `username`. A token issued before its account was created (an old, deleted account with the same name) is rejected. Logged-out tokens are removed from the blacklist automatically once they expire.
