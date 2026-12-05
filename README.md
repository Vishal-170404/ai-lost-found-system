# AI Lost and Found Verification System

A Django + MySQL web application that helps people report lost and found belongings,
ranks possible matches with text and image similarity, and requires a human-reviewed
ownership verification before anything is handed over.

> **Honesty note.** The code was written and statically checked (syntax, URL/template
> consistency) and the AI matching module was executed on sample data. The Django
> views, templates, MySQL migrations and the test-suite are **meant to be run on your
> machine**. Run `python manage.py test` yourself and report the result. Do not state
> in your report that tests passed or that the site is deployed unless you actually did so.

---

## 1. Abstract
Lost-and-found services rely on manual searching and trust. This project builds a web
platform where users report lost/found items with photographs; scikit-learn TF-IDF
cosine similarity and OpenCV image features produce a text, image and overall match
score; and a private, human-reviewed ownership verification workflow protects owners
and finders. Administrators moderate reports, users, verification requests and complaints.

## 2. Introduction
The system is a classic Django MTV application (Model, Template, View) backed by MySQL
through the Django ORM, with a Bootstrap 5 front end and JavaScript form validation.

## 3. Problem Statement
Recovering lost belongings is slow and unreliable: descriptions are inconsistent, owners
and finders never meet, and handing an item to the wrong person is a real risk.

## 4. Objectives
1. Let users report lost and found items with photos.
2. Compare reports automatically and rank possible matches with real, explainable scores.
3. Require private ownership verification, reviewed by a person, never by the AI alone.
4. Give administrators tools to moderate and monitor the system.

## 5. Technologies Used
| Layer | Technology |
|---|---|
| Front end | HTML5, CSS3, JavaScript, Bootstrap 5 and Bootstrap Icons (CDN) |
| Back end | Python, Django 5.2 LTS |
| Database | MySQL 8.0+ via Django ORM (`mysqlclient`) |
| AI | scikit-learn (TF-IDF, cosine similarity), OpenCV (image features), NumPy |
| Images | Pillow |
| Config | python-dotenv |
| Deployment | gunicorn, WhiteNoise |
| Tools | VS Code, Git, GitHub |

## 6. System Requirements
Windows 10/11 (macOS/Linux also work), Python 3.10 to 3.13 (3.11 or 3.12 recommended),
MySQL Server 8.0.16+ and MySQL Workbench, VS Code with the Python extension, Git,
and an internet connection for the Bootstrap CDN files.

## 7. Architecture
```
Browser -> urls.py -> views.py -> forms.py (validation)
                         |-> services.py -> ai_matching.py (TF-IDF + OpenCV)
                         |-> models.py (ORM) -> MySQL lost_found_db
                         '-> templates/*.html (DTL) -> HTML
```

## 8. Database Design (MySQL `lost_found_db`)
Tables are created by Django migrations.

| Model | Key points |
|---|---|
| `auth_user` (built-in) | username, email, hashed password, `is_staff` |
| UserProfile | **one-to-one** with User; phone, address, profile_image |
| LostItem / FoundItem | FK to User (**one-to-many**); name, category, description, colour, brand, location, date, image, `status`, `review_status`; indexes on (status, review_status), category, created_at |
| MatchResult | FK to LostItem and FoundItem; text/image/overall score; **UNIQUE(lost, found)**; CHECK 0-100 |
| VerificationRequest | FK to MatchResult and requester; `private_answers`; status; reviewer; **UNIQUE(match, requester)** |
| Notification | FK to User; message, type, link, `is_read` |
| Complaint | FK to User; subject, message, status, admin response |

`MatchResult` is an addition to the seven required entities: it stores computed scores so
notifications and verification requests can point at a specific match.

## 9. Modules
**User:** register, log in, dashboard, report lost/found, upload photos, my reports
(edit, delete, change status), search, AI match results, verification requests,
notifications, profile and photo, complaints.
**Administrator:** dashboard statistics, manage users (enable/disable/delete), view and
approve/reject reports, review verification requests, resolve complaints.

## 10. Lab Experiment Mapping and Viva Notes
| Lab | Where it is in the project | How to explain it |
|---|---|---|
| 1 HTML/CSS page | `templates/home.html`, `static/css/style.css` | Hero, About, How It Works, Features, footer, responsive grid, dark blue/purple theme |
| 2 JS validation | `static/js/validation.js`, `lostfound/forms.py` | JS checks name, email, password strength, confirm-password, phone, dates, image type/size before submit; Django repeats every check on the server |
| 3 Django project | `lostfound_project/`, `lostfound/` | settings (MySQL, static, media), `urls.py`, models, forms, views, migrations |
| 4 Templates | `templates/` | `{% extends %}`, `{% block %}`, `{% include %}` (`includes/`), `{{ }}`, `{% for %}`, `{% if %}` |
| 5 CRUD with ORM | `models.py`, `views.py` | `create()`, `all()/filter()/get_object_or_404`, `update()`, `delete()`; users change only their own rows, admin all |
| 6 Authentication | `views.py` (`signup_view`, `login_view`, `logout_view`), `@login_required`, `staff_required` | Django User, `UserCreationForm`, `AuthenticationForm`, `login()`, `logout()`, PBKDF2 password hashing, separate user and admin dashboards |
| 7 Image upload | `UserProfile.profile_image`, `profile` view, `utils.py` validators | `ImageField`, `MEDIA_ROOT`/`MEDIA_URL`, extension and 5 MB checks, replace/remove deletes the old file |
| 8 Pagination | `utils.paginate`, `includes/pagination.html` | `Paginator`, 10 per page, Previous/Next/page numbers, keeps search filters |
| 9 Deployment | `settings.py`, `requirements.txt`, section 16 | Environment variables, `DEBUG=False` hardening, `ALLOWED_HOSTS`, `collectstatic`, WhiteNoise, gunicorn |
| 10 Final project + Git | whole project, section 17 | All labs integrated; Git history and `.gitignore` |

**Development vs production settings.** The single `settings.py` reads `DJANGO_DEBUG`.
`True` (development): detailed error pages, HTTP allowed, Django serves media files.
`False` (production): no debug pages, secure cookies, HTTPS redirect, HSTS, hashed static
files via WhiteNoise, and `ALLOWED_HOSTS` must list your real domain.

## 11. Installation and Running in VS Code (Windows)
1. **Install** Python (tick "Add Python to PATH"), MySQL Server 8.x, MySQL Workbench, VS Code, Git.
2. **Open the folder:** unzip the project, then VS Code > File > Open Folder > `lost_found_project`.
3. **Create the virtual environment** (Terminal > New Terminal):
   ```
   python -m venv venv
   ```
4. **Activate it (Windows):**
   ```
   venv\Scripts\activate
   ```
   If PowerShell blocks it: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then retry.
   In VS Code choose the interpreter: Ctrl+Shift+P > "Python: Select Interpreter" > `venv`.
5. **Install packages:**
   ```
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   ```
6. **Create the database:** open `database/database_setup.sql` in MySQL Workbench (connected as root),
   change the password inside it, and click Execute (lightning icon).
7. **Configure `.env`:** copy `.env.example` to `.env`, set `DJANGO_SECRET_KEY` (generate one with
   `python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"`)
   and set `DB_PASSWORD` to the same password you used in step 6.
8. **Migrations:**
   ```
   python manage.py makemigrations lostfound
   python manage.py migrate
   ```
9. **Superuser (your administrator):**
   ```
   python manage.py createsuperuser
   ```
10. **Sample data (optional but recommended):**
    ```
    python manage.py load_sample_data
    ```
    Creates users `alice` and `bob` (password `Demo@12345`), 15 lost and 15 found items, and runs the AI matching.
11. **Start the server:**
    ```
    python manage.py runserver
    ```
12. **Open** http://127.0.0.1:8000/ . Log in with your superuser to see the administrator dashboard.

### Quick check that MySQL is really used
```
python manage.py shell -c "from django.db import connection; connection.ensure_connection(); print(connection.vendor, connection.settings_dict['NAME'])"
```
Expected output: `mysql lost_found_db`.

## 12. Pages
Home, About, Signup, Login, User Dashboard, Report Lost, Report Found, Item Listings
(lost/found), Item Details, Edit Item, AI Match Results, Verification Request,
Verification Requests list, Notifications, Profile, My Reports, Complaints,
Admin Dashboard, Manage Users, Manage Reports, Manage Verification Requests, Manage Complaints.

## 13. AI Matching Algorithm
`lostfound/ai_matching.py` (scoring) and `lostfound/services.py` (workflow, notifications).

**Text similarity (0-100).** Weighted average of: item name (character n-gram TF-IDF cosine, 25%),
description (word TF-IDF cosine, 30%), category (exact, 15%), colour (exact/fuzzy, 10%),
brand (exact/fuzzy, 10%), location (word TF-IDF cosine, 10%). A field that is empty on either side
is skipped and the remaining weights are re-normalised.

**Image similarity (0-100).** OpenCV: 50% HSV colour-histogram correlation, 20% difference-hash
similarity, 30% ORB keypoint matches (Lowe ratio test). If either item has no readable photo the
image score is empty and not used.

**Overall** = 0.6 x text + 0.4 x image (text only without an image score).
**Levels:** High 85-100, Medium 60-84, Low below 60. Pairs below 30 are not stored.
**Order:** results are shown from highest to lowest overall score.

**Limitations (say this in your viva).** The image features are classical colour/shape/keypoint
cues, not object recognition: two different black wallets can look alike, and the same wallet
photographed in different light can score low. A pretrained CNN embedding would be a better
upgrade. Scores are computed only from stored data and uploaded files, never randomly.

**Similarity is not proof of ownership.** The system never approves ownership automatically.
The owner submits private details; the finder or an administrator decides.

## 14. Ownership Verification Workflow
1. A lost or found report triggers matching. 2. The lost-item reporter is notified of Medium/High matches.
3. The reporter submits private identifying details (`/verify/<match_id>/`).
4. The finder is notified and sees the private answers (finder and admins only; hidden from everyone else).
5. The finder or an administrator approves or rejects. 6. The requester is notified; on approval both items become "claimed".

## 15. Testing
```
python manage.py test
```
Covers registration, login/logout, lost/found creation, viewing, editing, deleting (and ownership rules),
profile image upload/replace/remove, AI matching, ownership verification and privacy, pagination,
admin operations and MySQL connectivity. The test runner creates `test_lost_found_db`
(the SQL script grants the rights). Keep `DJANGO_DEBUG=True` while testing.

## 16. Deployment (guide only; this project is not deployed by the author of this code)
Production checklist: set `DJANGO_DEBUG=False`, a new long `DJANGO_SECRET_KEY`, your domain in
`DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`, real MySQL credentials; run
`python manage.py collectstatic --noinput` and `python manage.py migrate`.

**Suggested beginner host: PythonAnywhere** (supports Django and MySQL):
1. Create an account, open a Bash console, `git clone` your GitHub repository.
2. `mkvirtualenv --python=python3.12 venv` then `pip install -r requirements.txt`
   (use the Python version PythonAnywhere offers; if `opencv` or `mysqlclient` fail, check its package notes).
3. Databases tab: create a MySQL database; put its host, name, user and password in a `.env` file.
4. Web tab: add a web app (manual configuration), point WSGI to `lostfound_project.wsgi`, set the virtualenv path.
5. Static files mapping: `/static/` to `<project>/staticfiles`, `/media/` to `<project>/media`.
6. Reload the web app. Uploaded media is served by that mapping (in production Django does not serve it).

Other hosts need the start command `gunicorn lostfound_project.wsgi` and a MySQL service.
Verify the details against the host's current documentation before relying on them.

## 17. Git and GitHub
```
git init                          # create a repository in this folder
git status                        # see changed/untracked files
git add .                         # stage everything (.gitignore keeps secrets out)
git commit -m "Initial project setup"
git branch -M main                # name the main branch
git log --oneline                 # history
git branch feature-ai-matching    # create a branch (git switch feature-ai-matching)
```
Create a GitHub repository: github.com > New repository > name it, leave it empty (no README), Create. Then:
```
git remote add origin https://github.com/<your-username>/<repo-name>.git
git push -u origin main
```
`.gitignore` already excludes `venv/`, `.env`, `__pycache__/`, `staticfiles/` and uploaded media.
Never commit `.env`; commit `.env.example`.

**Suggested commit sequence**
1. `Initial project setup` (structure, .gitignore, requirements)
2. `Add MySQL settings and environment configuration`
3. `Add database models and admin registration`
4. `Add base template, home page and CSS theme`
5. `Add JavaScript form validation`
6. `Add authentication: signup, login, logout`
7. `Add lost and found reporting with CRUD`
8. `Add profile and image upload`
9. `Add pagination and search`
10. `Add AI matching engine`
11. `Add ownership verification and notifications`
12. `Add administrator module`
13. `Add tests and sample data command`
14. `Prepare production settings and documentation`

## 18. Troubleshooting
| Problem | Fix |
|---|---|
| `pip install mysqlclient` fails | `python -m pip install --upgrade pip`, use Python 3.11/3.12 (64-bit). If it still fails, send the full error; the alternative is PyMySQL (needs a small settings change) |
| `Access denied for user` | `DB_USER`/`DB_PASSWORD` in `.env` must match `database_setup.sql` |
| `Unknown database 'lost_found_db'` | Step 6 was not run on this MySQL server |
| `Can't connect to MySQL server` | Start the MySQL service (Windows Services), check `DB_HOST`/`DB_PORT` |
| `Missing environment variable` | `.env` must be next to `manage.py` and filled in |
| `No module named ...` | Activate the venv, then `pip install -r requirements.txt` |
| Migration errors after changing models | Run `makemigrations` then `migrate`. For a clean restart in development: drop and recreate `lost_found_db`, delete everything in `lostfound/migrations/` except `__init__.py`, repeat step 8 |
| Images not showing | `DJANGO_DEBUG=True` locally; check `media/` exists; file must be JPG/PNG/WEBP under 5 MB |
| Upload rejected | Only `.jpg .jpeg .png .webp`, max 5 MB |
| Styles missing | Bootstrap loads from a CDN, so you need internet access |
| Tests fail to create database | Re-run the SQL script so the user can access `test_lost_found_db` |

## 19. Future Enhancements
Pretrained CNN image embeddings; email/SMS notifications; in-app chat after approval;
map-based location matching; QR-tagged items; REST API and mobile app; audit log of reviews.

## 20. Conclusion
The project integrates all ten lab experiments into one Django/MySQL application and adds
transparent AI-assisted matching with a privacy-preserving, human-reviewed verification process.
