"""Rosemont Production Bot - runs on a lab PC (Windows).

Every few minutes it:
  1. SDS portal  - finds jobs we uploaded -> adds them to the Admin Checklist
                   "Job Tracking" table; finds new SDS messages -> alerts us
                   (with a Grok summary + draft reply).
  2. Scan portals (Medit, iTero, 3Shape, Dental X) - finds new scans ->
                   prints the Rx/order form in black & white and alerts us
                   which lab it is for.
Nothing is ever sent to a practice or to SDS by the bot.

usage:
  python bot.py login <portal>   open that portal's saved browser so you can log in once
  python bot.py once [--dry-run]  run one check now (dry-run: no printing, no checklist writes)
  python bot.py run               keep checking every N minutes (working hours only)
  python bot.py test-print FILE.pdf
"""
import csv, datetime as dt, json, os, re, subprocess, sys, time
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
CFG = yaml.safe_load(open(HERE / "config.yaml", encoding="utf-8"))
STATE_F = HERE / "state.json"
PROFILES = HERE / "browser_profiles"
DOWNLOADS = HERE / "downloads"
LOG = HERE / "bot.log"
DRY = "--dry-run" in sys.argv


def log(msg):
    line = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_state():
    return json.loads(STATE_F.read_text()) if STATE_F.exists() else {"seen": {}, "first_run_done": []}


def save_state(s):
    STATE_F.write_text(json.dumps(s, indent=1))


# ------------------------------------------------------------------ lab rules
def practice_map():
    p = HERE / CFG["lab_rules"].get("by_practice_file", "practice_labs.csv")
    m = {}
    if p.exists():
        for r in csv.DictReader(open(p, encoding="utf-8-sig")):
            m[norm(r.get("practice", ""))] = r.get("lab", "").strip().upper()
    return m


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()


def which_lab(portal, item, pmap):
    acc = CFG["lab_rules"].get("by_account", {})
    if portal.get("account") in acc:
        return acc[portal["account"]]
    pr = norm(item.get("practice"))
    if pr in pmap:
        return pmap[pr]
    for k, v in pmap.items():          # loose match: practice name contains / is contained
        if k and (k in pr or pr in k):
            return v
    return CFG["lab_rules"].get("default_lab", "CHECK")


# ------------------------------------------------------------------ alerts
def alert(title, body):
    log(f"ALERT: {title} | {body}")
    a = CFG.get("alerts", {})
    if a.get("desktop_popup"):
        try:
            from plyer import notification
            notification.notify(title=title[:60], message=body[:250], app_name="Production Bot", timeout=30)
            if os.name == "nt":
                import winsound
                winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        except Exception as e:
            log(f"popup failed: {e}")
    if a.get("teams_webhook_url"):
        try:
            import requests
            requests.post(a["teams_webhook_url"], json={"text": f"**{title}**\n\n{body}"}, timeout=15)
        except Exception as e:
            log(f"teams failed: {e}")
    if a.get("email_to") and CFG["microsoft"].get("enabled"):
        try:
            ms().send_mail(a["email_to"], f"[Production Bot] {title}", body)
        except Exception as e:
            log(f"email alert failed: {e}")


# ------------------------------------------------------------------ printing
def print_bw(pdf):
    p = CFG.get("print", {})
    if not p.get("enabled"):
        return log(f"printing disabled: {pdf}")
    if DRY:
        return log(f"[dry-run] would print {pdf}")
    exe = p.get("sumatra_path", "SumatraPDF.exe")
    settings = "monochrome" if p.get("black_and_white", True) else "color"
    cmd = [exe, "-silent", "-print-settings", settings]
    cmd += ["-print-to", p["printer"]] if p.get("printer") else ["-print-to-default"]
    subprocess.run(cmd + [str(pdf)], check=True, timeout=120)
    log(f"printed (B&W={p.get('black_and_white', True)}): {pdf}")


# ------------------------------------------------------------------ Microsoft 365
_ms = None
def ms():
    global _ms
    if _ms is None:
        from m365 import M365
        _ms = M365(CFG["microsoft"], HERE / "ms_token_cache.json")
    return _ms


def add_job_tracking_row(job):
    cols = CFG["microsoft"]["job_tracking_columns"]
    row = [str(job.get(c, "")) for c in cols]
    if DRY:
        return log(f"[dry-run] would add Job Tracking row: {row}")
    ms().append_table_row(row)
    log(f"Job Tracking row added: {row}")


# ------------------------------------------------------------------ Grok
def grok_summary(message_text, job):
    g = CFG.get("grok", {})
    key = os.environ.get(g.get("api_key_env", "XAI_API_KEY"), "")
    if not g.get("enabled") or not key:
        return ""
    text = message_text
    if not g.get("send_patient_names", False) and job.get("patient"):
        for part in re.split(r"\s+", job["patient"]):
            if len(part) > 1:
                text = re.sub(re.escape(part), "[patient]", text, flags=re.I)
    import requests
    prompt = ("You help a UK dental laboratory's production team. Our outsourcing lab SDS sent this "
              "message about a job. In 2 short lines: what they need from us, and how urgent. Then a "
              "short, polite draft reply in British English that we can edit. Never invent case details.\n\n"
              f"Job: {job.get('job_id','?')}  Work: {job.get('work','?')}\nMessage:\n{text}")
    try:
        r = requests.post("https://api.x.ai/v1/chat/completions", timeout=60,
                          headers={"Authorization": f"Bearer {key}"},
                          json={"model": g.get("model", "grok-4"), "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        log(f"grok failed: {e}")
        return ""


# ------------------------------------------------------------------ portals (browser)
def browser_for(pw, portal, headless=True):
    PROFILES.mkdir(exist_ok=True); DOWNLOADS.mkdir(exist_ok=True)
    return pw.chromium.launch_persistent_context(
        str(PROFILES / portal["name"]), headless=headless, accept_downloads=True, viewport={"width": 1400, "height": 900},
        **({"executable_path": CFG["chromium_path"]} if CFG.get("chromium_path") else {}))


def read_rows(page, row_sel, fields):
    out = []
    for row in page.query_selector_all(row_sel):
        item = {}
        for k, sel in fields.items():
            if sel.startswith("@"):                 # attribute of the row itself
                item[k] = (row.get_attribute(sel[1:]) or "").strip()
            else:
                el = row.query_selector(sel)
                item[k] = (el.inner_text().strip() if el else "")
        item["_row"] = row
        out.append(item)
    return out


def logged_out(page):
    return bool(page.query_selector("input[type=password]"))


def check_portal(pw, portal, state, pmap):
    name = portal["name"]
    seen = state["seen"].setdefault(name, [])
    first = name not in state["first_run_done"]
    ctx = browser_for(pw, portal)
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    try:
        page.goto(portal["start_url"], wait_until="networkidle", timeout=60000)
        if logged_out(page):
            alert(f"{name}: please log in again", f"Run:  python bot.py login {name}")
            return
        items = read_rows(page, portal["row"], portal["fields"])
        log(f"{name}: {len(items)} rows on the list page")
        for it in items:
            key = it.get("job_id") or "|".join(str(it.get(k, "")) for k in ("practice", "patient", "date"))
            if not key or key in seen:
                continue
            seen.append(key)
            if first:            # first run: just remember what's already there, don't flood alerts/prints
                continue
            lab = which_lab(portal, it, pmap)
            job = {k: v for k, v in it.items() if not k.startswith("_")}
            job.update(lab=lab, portal=name, date=f"{dt.date.today():%d/%m/%Y}")
            if portal["kind"] == "scans":
                handle_new_scan(page, portal, it, job)
            elif portal["kind"] == "outsourcing":
                add_job_tracking_row(job)
                alert(f"SDS: job {job.get('job_id')} logged", f"{lab} - {job.get('practice')} - {job.get('work')} (due {job.get('due')}) added to Job Tracking")
        if portal.get("messages_url"):
            check_messages(page, portal, state)
    finally:
        if first:
            state["first_run_done"].append(name)
            log(f"{name}: first run - remembered {len(seen)} existing items, no alerts sent")
        save_state(state)
        ctx.close()


def handle_new_scan(page, portal, it, job):
    pdf = None
    try:
        if portal.get("open_case"):
            link = it["_row"].query_selector(portal["open_case"])
            if link:
                link.click(); page.wait_for_load_state("networkidle")
        if portal.get("rx_pdf_button"):
            with page.expect_download(timeout=60000) as d:
                page.click(portal["rx_pdf_button"])
            safe = re.sub(r"[^A-Za-z0-9_-]+", "_", f"{portal['name']}_{job.get('job_id','case')}")
            pdf = DOWNLOADS / f"{safe}.pdf"
            d.value.save_as(pdf)
    except Exception as e:
        log(f"{portal['name']}: could not download the Rx for {job.get('job_id')}: {e}")
    printed = ""
    if pdf:
        try:
            print_bw(pdf); printed = " - Rx printed (B&W)"
        except Exception as e:
            printed = f" - PRINT FAILED ({e})"
    else:
        printed = " - Rx NOT printed, please open the case"
    alert(f"New scan for {job['lab']} ({portal['name']})",
          f"{job.get('practice','?')} - {job.get('patient','?')} - case {job.get('job_id','?')}{printed}")


def check_messages(page, portal, state):
    seen = state["seen"].setdefault(portal["name"] + ":messages", [])
    page.goto(portal["messages_url"], wait_until="networkidle", timeout=60000)
    msgs = read_rows(page, portal["message_row"], portal["message_fields"])
    for m in msgs:
        key = m.get("msg_id") or (m.get("job_id", "") + m.get("text", "")[:40])
        if key in seen:
            continue
        seen.append(key)
        job = {"job_id": m.get("job_id", ""), "patient": ""}
        summary = grok_summary(m.get("text", ""), job)
        alert(f"SDS message - job {m.get('job_id','?')} - please reply",
              (summary or m.get("text", ""))[:900])


# ------------------------------------------------------------------ email watch (backup)
def check_email(state, pmap):
    ew = CFG.get("email_watch", {})
    if not ew.get("enabled") or not CFG["microsoft"].get("enabled"):
        return
    seen = state["seen"].setdefault("email", [])
    since = state.get("email_since") or (dt.datetime.utcnow() - dt.timedelta(hours=1)).isoformat() + "Z"
    for m in ms().messages_since(since):
        if m["id"] in seen:
            continue
        frm = (m.get("from", {}).get("emailAddress", {}).get("address", "") + " " +
               m.get("from", {}).get("emailAddress", {}).get("name", "")).lower()
        subj = (m.get("subject") or "").lower()
        for r in ew.get("rules", []):
            if r["from_contains"].lower() in frm and r.get("subject_contains", "").lower() in subj:
                seen.append(m["id"])
                if r.get("is_message"):
                    alert(f"{r['portal'].upper()} message (email) - please reply", m.get("subject", ""))
                else:
                    alert(f"New scan notification ({r['portal']})",
                          f"{m.get('subject','')} - the bot will print it when it appears in the portal")
                break
    state["email_since"] = dt.datetime.utcnow().isoformat() + "Z"


# ------------------------------------------------------------------ main
def in_hours():
    w = CFG.get("working_hours")
    if not w:
        return True
    now = dt.datetime.now()
    day = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"][now.weekday()]
    return day in w["days"] and w["start"] <= now.strftime("%H:%M") <= w["end"]


def run_once():
    from playwright.sync_api import sync_playwright
    state, pmap = load_state(), practice_map()
    with sync_playwright() as pw:
        for portal in CFG.get("portals", []):
            if "<" in portal.get("start_url", "<"):
                log(f"{portal['name']}: not set up yet (start_url/selectors) - skipped"); continue
            try:
                check_portal(pw, portal, state, pmap)
            except Exception as e:
                log(f"{portal['name']}: check failed: {e}")
                alert(f"{portal['name']} check failed", str(e)[:200])
    try:
        check_email(state, pmap)
    except Exception as e:
        log(f"email check failed: {e}")
    save_state(state)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "once"
    if cmd == "login":
        from playwright.sync_api import sync_playwright
        portal = next(p for p in CFG["portals"] if p["name"] == sys.argv[2])
        with sync_playwright() as pw:
            ctx = browser_for(pw, portal, headless=False)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(portal["start_url"])
            input(f"Log in to {portal['name']} in the browser window, then press Enter here... ")
            ctx.close()
    elif cmd == "once":
        run_once()
    elif cmd == "run":
        mins = CFG.get("check_every_minutes", 5)
        log(f"running - checking every {mins} min in working hours")
        while True:
            if in_hours():
                run_once()
            time.sleep(mins * 60)
    elif cmd == "test-print":
        print_bw(Path(sys.argv[2]))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
