#!/usr/bin/env python3
"""
Daily Job Bot for Dominique Owens-Moore
---------------------------------------
Pulls adjacent marketing operations, CRM implementation, RevOps, Sales Ops,
GTM operations and analytics jobs; scores them against your resume; and feeds
the GitHub Pages dashboard. Run it once a day with GitHub Actions.

Uses only the Python standard library (Python 3.8+). No pip installs needed.

Sources:
  - Remotive        (no key)  remote jobs
  - Greenhouse      (no key)  company boards you list below
  - Lever           (no key)  company boards you list below
  - Adzuna          (free key) broad US / Canada / UK coverage + salary
                    Get a free key at https://developer.adzuna.com/
                    then set env vars ADZUNA_APP_ID and ADZUNA_APP_KEY.
"""
import csv
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

# ----------------------------------------------------------------------------
# CONFIG - edit this section
# ----------------------------------------------------------------------------
OUTPUT_DIR = Path(os.environ.get("JOBBOT_DIR", Path.home() / "job_bot_output"))
TOP_N = 40                    # jobs shown in the HTML report
MIN_SCORE = 35                # hide anything scoring below this
MAX_AGE_DAYS = 14             # ignore postings older than this
SALARY_FLOOR = int(os.environ.get("SALARY_FLOOR", "65000"))  # disclosed max salary floor

SEARCH_TERMS = [
    "HubSpot implementation", "HubSpot specialist", "CRM implementation specialist",
    "CRM administrator", "revenue operations analyst", "revenue operations specialist",
    "sales operations analyst", "sales operations specialist", "GTM operations analyst",
    "marketing operations", "marketing automation", "campaign operations",
    "email marketing operations", "marketing technology", "MarTech",
    "lifecycle operations", "salesforce operations", "sales systems analyst",
    "business operations analyst", "customer success operations",
    "onboarding specialist", "commercial operations analyst",
]

ADZUNA_LOCATIONS = ["Los Angeles, CA", "Irvine, CA", "Orange County, CA"]
ADZUNA_SEARCH_TERMS = [
    "HubSpot CRM implementation",
    "revenue operations",
    "sales operations",
    "marketing operations",
    "GTM operations",
    "business operations analyst",
]

# Company boards. Slugs are the name in the careers URL, e.g.
# boards.greenhouse.io/<slug>  or  jobs.lever.co/<slug>
# Bad slugs are skipped with a warning, so just add/remove freely.
GREENHOUSE_BOARDS = ["airbnb", "stripe", "twilio", "figma", "discord", "databricks"]
LEVER_BOARDS = ["palantir", "plaid"]

# Title scoring (checked against lowercase title)
STRONG_TITLES = [
    "hubspot implementation", "hubspot specialist", "crm implementation",
    "crm administrator", "revenue operations", "revops", "sales operations",
    "sales ops", "gtm operations", "go-to-market operations",
    "marketing operations", "marketing ops", "marketing automation",
    "campaign operations", "email operations", "martech", "marketing technology",
    "marketing systems", "sales systems", "salesforce administrator",
    "lifecycle operations", "demand generation operations",
    "customer success operations",
]
MEDIUM_TITLES = [
    "implementation specialist", "implementation consultant",
    "onboarding specialist", "crm specialist", "business systems analyst",
    "revenue analyst", "sales analyst", "operations analyst", "business analyst",
    "commercial analyst", "partner operations", "customer operations",
    "client operations", "sales enablement operations", "marketing program",
    "marketing project", "content operations", "web production",
    "digital operations", "email marketing", "marketing analyst", "campaign",
    "ad operations", "ad ops", "workflow", "salesforce analyst",
]
LEVEL_OK = ["specialist", "analyst", "manager", "coordinator", "associate", "senior"]
LEVEL_TOO_HIGH = ["director", "vp ", "vice president", "head of", "principal",
                  "chief", "svp", "evp"]
EXCLUDE_TITLES = ["intern", "internship", "sales representative", "account executive",
                  "sdr", "bdr", "software engineer", "recruiter", "nurse"]

# Skills from your resume. Each one found in the description adds points.
SKILLS = [
    "hubspot", "hubspot workflows", "hubspot crm", "salesforce",
    "salesforce marketing cloud", "sfmc", "marketo", "eloqua", "pardot",
    "sql", "mixpanel", "jira", "asana", "zoom", "cvent", "google analytics",
    "html", "aem", "adobe experience manager", "sharepoint", "campaign",
    "lead routing", "segmentation", "sla", "workflow", "intake", "onboarding",
    "implementation", "crm", "revenue operations", "sales operations",
    "marketing operations", "pipeline reporting", "pipeline management",
    "forecasting", "data hygiene", "data analysis", "dashboard", "reporting",
    "process improvement", "process documentation", "automation",
    "lifecycle marketing", "lead management", "salesforce reports",
]

# Location preferences
LOCAL_KEYWORDS = ["los angeles", "irvine", "orange county", "santa monica",
                  "culver city", "pasadena", "long beach", "costa mesa",
                  "newport beach", "burbank", "glendale", "anaheim", "el segundo",
                  "california", "ca,", ", ca"]
REMOTE_KEYWORDS = ["remote", "anywhere", "work from home", "united states", "usa", "us-"]

HEADERS = {"User-Agent": "Mozilla/5.0 (personal job search script)"}
TIMEOUT = 25

# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
def get_json(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))


def strip_html(text):
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def parse_date(value):
    """Return an aware datetime from ISO string or epoch ms, else None."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000, tz=timezone.utc)
        v = str(value).replace("Z", "+00:00")
        dt = datetime.fromisoformat(v)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def make_job(source, title, company, location, url, posted, desc, smin=None, smax=None):
    return {
        "source": source,
        "title": (title or "").strip(),
        "company": (company or "").strip(),
        "location": (location or "").strip(),
        "url": url or "",
        "posted": posted,
        "desc": strip_html(desc)[:6000],
        "salary_min": smin,
        "salary_max": smax,
    }


# ----------------------------------------------------------------------------
# Sources
# ----------------------------------------------------------------------------
def fetch_remotive():
    jobs = []
    for term in SEARCH_TERMS:
        url = "https://remotive.com/api/remote-jobs?" + urllib.parse.urlencode(
            {"search": term, "limit": 50})
        try:
            for j in get_json(url).get("jobs", []):
                jobs.append(make_job(
                    "Remotive", j.get("title"), j.get("company_name"),
                    "Remote - " + (j.get("candidate_required_location") or ""),
                    j.get("url"), parse_date(j.get("publication_date")),
                    j.get("description")))
        except Exception as e:
            print(f"[warn] Remotive '{term}': {e}")
    return jobs


def fetch_greenhouse():
    jobs = []
    for slug in GREENHOUSE_BOARDS:
        url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
        try:
            for j in get_json(url).get("jobs", []):
                title = j.get("title", "")
                if not looks_relevant(title):
                    continue
                jobs.append(make_job(
                    f"Greenhouse:{slug}", title, slug.title(),
                    (j.get("location") or {}).get("name"),
                    j.get("absolute_url"), parse_date(j.get("updated_at")),
                    j.get("content")))
        except Exception as e:
            print(f"[warn] Greenhouse '{slug}' skipped: {e}")
    return jobs


def fetch_lever():
    jobs = []
    for slug in LEVER_BOARDS:
        url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
        try:
            for j in get_json(url):
                title = j.get("text", "")
                if not looks_relevant(title):
                    continue
                jobs.append(make_job(
                    f"Lever:{slug}", title, slug.title(),
                    (j.get("categories") or {}).get("location"),
                    j.get("hostedUrl"), parse_date(j.get("createdAt")),
                    j.get("descriptionPlain") or j.get("description")))
        except Exception as e:
            print(f"[warn] Lever '{slug}' skipped: {e}")
    return jobs


def fetch_adzuna():
    app_id = os.environ.get("ADZUNA_APP_ID", "")
    app_key = os.environ.get("ADZUNA_APP_KEY", "")
    if not (app_id and app_key):
        print("[info] Adzuna skipped (set ADZUNA_APP_ID / ADZUNA_APP_KEY to enable)")
        return []
    jobs = []
    combos = [(t, loc) for t in ADZUNA_SEARCH_TERMS for loc in ADZUNA_LOCATIONS]
    combos += [(t, None) for t in ADZUNA_SEARCH_TERMS]  # nationwide; remote hits scored later
    for term, loc in combos:
        params = {"app_id": app_id, "app_key": app_key, "what": term,
                  "results_per_page": 50, "sort_by": "date",
                  "max_days_old": MAX_AGE_DAYS, "content-type": "application/json"}
        if loc:
            params["where"] = loc
            params["distance"] = 40
        url = "https://api.adzuna.com/v1/api/jobs/us/search/1?" + urllib.parse.urlencode(params)
        try:
            for j in get_json(url).get("results", []):
                jobs.append(make_job(
                    "Adzuna", j.get("title"), (j.get("company") or {}).get("display_name"),
                    (j.get("location") or {}).get("display_name"),
                    j.get("redirect_url"), parse_date(j.get("created")),
                    j.get("description"), j.get("salary_min"), j.get("salary_max")))
        except Exception as e:
            print(f"[warn] Adzuna '{term}' / {loc}: {e}")
    return jobs


def looks_relevant(title):
    t = (title or "").lower()
    return any(k in t for k in STRONG_TITLES + MEDIUM_TITLES) or (
        any(k in t for k in ("hubspot", "salesforce", "crm", "revenue", "sales"))
        and any(k in t for k in LEVEL_OK)
    )


# ----------------------------------------------------------------------------
# Scoring: 0-100. Higher = better odds for YOUR background.
#   title fit 40 + skill overlap 25 + freshness 15 + location 10 + pay/level 10
# ----------------------------------------------------------------------------
def score_job(job, now):
    title = (job.get("title") or "").lower()
    desc = (job.get("desc") or "").lower()
    loc = (job.get("location") or "").lower()
    reasons = []

    if any(x in title for x in EXCLUDE_TITLES):
        return None, ["excluded title"]
    if any(x in (title + " ") for x in LEVEL_TOO_HIGH):
        return None, ["too senior"]
    if job.get("salary_max") and job["salary_max"] < SALARY_FLOOR:
        return None, ["pay below floor"]

    score = 0
    if any(k in title for k in STRONG_TITLES):
        score += 40
        reasons.append("strong adjacent-role title match")
    elif any(k in title for k in MEDIUM_TITLES):
        score += 28
        reasons.append("related operations / implementation title")
    elif any(k in title for k in ("specialist", "analyst", "coordinator")):
        score += 12
        reasons.append("transferable role level")

    hits = sorted({s for s in SKILLS if s in desc or s in title})
    score += min(25, 4 * len(hits))
    if hits:
        reasons.append("resume skills: " + ", ".join(hits[:6]))

    if job.get("posted"):
        age = (now - job["posted"]).total_seconds() / 86400
        if age > MAX_AGE_DAYS:
            return None, ["too old"]
        if age <= 1:
            score += 15
            reasons.append("posted within 24h")
        elif age <= 3:
            score += 10
            reasons.append("posted within 3 days")
        elif age <= 7:
            score += 5
    else:
        score += 3

    if any(k in loc for k in REMOTE_KEYWORDS) or "remote" in desc[:500]:
        score += 10
        reasons.append("remote")
    elif any(k in loc for k in LOCAL_KEYWORDS):
        score += 10
        reasons.append("preferred Southern California location")
    else:
        score -= 5

    if any(x in title for x in LEVEL_OK):
        score += 5
    if job.get("salary_min") and job["salary_min"] >= SALARY_FLOOR:
        score += 5
        reasons.append("salary meets target floor")

    return max(0, min(100, score)), reasons


def fetch_adzuna_intl():
    """Fetch Canada and UK listings when Adzuna credentials are configured."""
    app_id = os.environ.get("ADZUNA_APP_ID", "")
    app_key = os.environ.get("ADZUNA_APP_KEY", "")
    if not (app_id and app_key):
        return []
    jobs = []
    for country in ("ca", "gb"):
        for term in ADZUNA_SEARCH_TERMS[:4]:
            params = {
                "app_id": app_id, "app_key": app_key, "what": term,
                "results_per_page": 30, "sort_by": "date",
                "max_days_old": MAX_AGE_DAYS, "content-type": "application/json",
            }
            url = f"https://api.adzuna.com/v1/api/jobs/{country}/search/1?" + urllib.parse.urlencode(params)
            try:
                for j in get_json(url).get("results", []):
                    job = make_job(
                        f"Adzuna:{country.upper()}", j.get("title"),
                        (j.get("company") or {}).get("display_name"),
                        (j.get("location") or {}).get("display_name"),
                        j.get("redirect_url"), parse_date(j.get("created")),
                        j.get("description"), j.get("salary_min"), j.get("salary_max"))
                    job["intl"] = True
                    job["country"] = country.upper()
                    jobs.append(job)
            except Exception as e:
                print(f"[warn] Adzuna {country.upper()} '{term}': {e}")
    return jobs


def finalize_links(jobs):
    """Add fields expected by the GitHub Pages dashboard."""
    for job in jobs:
        source = (job.get("source") or "").lower()
        job["direct"] = source.startswith("greenhouse:") or source.startswith("lever:")
        company = urllib.parse.quote_plus(job.get("company") or "")
        title = urllib.parse.quote_plus(job.get("title") or "")
        job["search_url"] = f"https://www.google.com/search?q={company}+{title}+careers"
        job.setdefault("intl", False)
        job.setdefault("country", "US")
        job.setdefault("salary_min", None)
        job.setdefault("salary_max", None)


# ----------------------------------------------------------------------------
# Pipeline
# ----------------------------------------------------------------------------
def job_key(job):
    base = (job["title"] + "|" + job["company"]).lower()
    return re.sub(r"[^a-z0-9|]", "", base)


def run():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    seen_path = OUTPUT_DIR / "seen.json"
    seen = set(json.loads(seen_path.read_text())) if seen_path.exists() else set()

    print("Fetching jobs...")
    raw = fetch_remotive() + fetch_greenhouse() + fetch_lever() + fetch_adzuna() + fetch_adzuna_intl()
    print(f"Pulled {len(raw)} postings")

    scored, batch_keys = [], set()
    for job in raw:
        k = job_key(job)
        if k in seen or k in batch_keys:
            continue
        s, reasons = score_job(job, now)
        if s is None or s < MIN_SCORE:
            continue
        batch_keys.add(k)
        job["score"], job["why"], job["key"] = s, "; ".join(reasons), k
        scored.append(job)

    scored.sort(key=lambda j: j["score"], reverse=True)
    top = scored[:TOP_N]
    print(f"{len(scored)} new matches; writing top {len(top)}")

    stamp = now.astimezone().strftime("%Y-%m-%d")
    write_html(top, OUTPUT_DIR / f"jobs_{stamp}.html", stamp)
    append_csv(scored, OUTPUT_DIR / "jobs_master.csv", stamp)

    seen.update(j["key"] for j in scored)
    seen_path.write_text(json.dumps(sorted(seen)))
    print(f"Done. Open: {OUTPUT_DIR / f'jobs_{stamp}.html'}")


def write_html(jobs, path, stamp):
    rows = []
    for j in jobs:
        posted = j["posted"].strftime("%b %d") if j["posted"] else "?"
        pay = ""
        if j["salary_min"] or j["salary_max"]:
            pay = f"${int(j['salary_min'] or 0):,} - ${int(j['salary_max'] or 0):,}"
        rows.append(
            f"<tr><td class='s'>{j['score']}</td>"
            f"<td><a href='{html.escape(j['url'])}' target='_blank'>{html.escape(j['title'])}</a>"
            f"<br><small>{html.escape(j['why'])}</small></td>"
            f"<td>{html.escape(j['company'])}</td><td>{html.escape(j['location'])}</td>"
            f"<td>{posted}</td><td>{pay}</td><td>{html.escape(j['source'])}</td></tr>")
    page = f"""<!doctype html><meta charset=utf-8><title>Jobs {stamp}</title>
<style>body{{font-family:system-ui,sans-serif;margin:24px;max-width:1200px}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #ddd;padding:8px;text-align:left;vertical-align:top}}
th{{background:#f4f4f4}}.s{{font-weight:700;font-size:1.2em}}small{{color:#666}}</style>
<h2>Top job matches - {stamp}</h2>
<p>Score = title fit + skill overlap + freshness + location + level/pay. Apply to the top ones first, especially anything posted under 24 hours ago.</p>
<table><tr><th>Score</th><th>Role</th><th>Company</th><th>Location</th><th>Posted</th><th>Pay</th><th>Source</th></tr>
{''.join(rows) or '<tr><td colspan=7>No new matches today.</td></tr>'}</table>"""
    path.write_text(page, encoding="utf-8")


def append_csv(jobs, path, stamp):
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date_found", "score", "title", "company", "location",
                        "posted", "salary_min", "salary_max", "url", "source",
                        "why", "status"])
        for j in jobs:
            w.writerow([stamp, j["score"], j["title"], j["company"], j["location"],
                        j["posted"].date() if j["posted"] else "", j["salary_min"] or "",
                        j["salary_max"] or "", j["url"], j["source"], j["why"], "to apply"])


if __name__ == "__main__":
    run()

# ----------------------------------------------------------------------------
# SCHEDULING (run once a day, e.g. 7:00 AM)
#   Mac/Linux:  crontab -e   then add:
#       0 7 * * * /usr/bin/python3 /path/to/job_bot.py
#   Windows:    Task Scheduler > Create Basic Task > Daily > Start a program
#       Program: python    Arguments: C:\path\to\job_bot.py
#   Free cloud option: a GitHub Actions workflow with a daily cron trigger.
# ----------------------------------------------------------------------------
