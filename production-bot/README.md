# Rosemont Production Bot

Runs on a lab PC (Windows). Every few minutes, during working hours, it:

| Watches | When something new appears it... |
|---|---|
| **SDS portal - job list** | adds the job to the Admin Checklist **Job Tracking** table and tells you |
| **SDS portal - messages** | alerts you to reply (with a Grok summary + a draft reply) |
| **Medit / iTero / 3Shape / Dental X** | downloads the Rx / order form, **prints it in black & white**, and alerts you which lab (ADG / Griffen / BCB) it's for |
| **Reception inboxes** (optional) | catches portal notification emails as a backup alert |

It never replies to SDS or a practice, never deletes anything, and on its first run it only *remembers*
what's already there (no flood of prints).

## Setup (one time, ~30 min)

1. **Install** on the lab PC: Python 3.12 (python.org, tick "Add to PATH") and
   [SumatraPDF](https://www.sumatrapdfreader.org) (used for silent black & white printing).
2. In this folder:
   ```
   pip install -r requirements.txt
   python -m playwright install chromium
   copy config.example.yaml config.yaml
   ```
3. **Portals:** put each portal's case-list address in `config.yaml` (`start_url`), then log in once:
   ```
   python bot.py login sds
   python bot.py login medit        (and itero, 3shape, dentalx)
   ```
   A browser opens - log in normally (2FA too), press Enter. **No passwords are stored in any file**;
   the bot reuses that saved browser login. If a portal logs you out, you get an alert to do this again.
4. **Microsoft 365** (Admin Checklist + inboxes): your IT admin registers an app in Azure
   (Entra ID > App registrations > New, "Accounts in this organisation", mobile & desktop redirect
   `https://login.microsoftonline.com/common/oauth2/nativeclient`, *Allow public client flows* = Yes,
   delegated permissions Files.ReadWrite.All, Mail.Read, Mail.Read.Shared, Mail.Send).
   Put its Application (client) ID in `config.yaml` -> `microsoft.client_id`.
   In the Admin Checklist, on the **Job Tracking** sheet, select the job columns and
   *Insert > Table*, name it `JobTracking` (Table Design > Table Name). The bot adds rows to that table.
   First run prints a code: open microsoft.com/devicelogin and sign in with the reception account.
5. **Which lab:** `practice_labs.csv` with two columns `practice,lab` (export from the client list),
   and/or `lab_rules.by_account` if each lab has its own portal account (most reliable for scans).
6. **Selectors** (the only fiddly part): for each portal, the bot needs to know which part of the page
   is one case row, and where the case number / practice / patient are. Open the case list, right-click
   a row > Inspect, or send screenshots of the page (patient names blurred) to Claude to fill them in.
   Then test without printing or writing anything:
   ```
   python bot.py once --dry-run
   ```
7. **Grok** (optional): create an API key at console.x.ai and set it as a Windows environment variable
   `XAI_API_KEY` (never in the config file). Patient names are masked before anything is sent to xAI
   unless you set `grok.send_patient_names: true`.
8. **Test the printer:** `python bot.py test-print some.pdf`
9. **Start it:** `python bot.py run` - or add it to Windows Task Scheduler "At log on" so it starts
   with the PC.

## Notes
- Check each portal's terms of use allow automated access with your own login; most scan portals
  also email new-case notifications, which the inbox watch uses as a backup.
- Everything private stays on the PC (`config.yaml`, login sessions, downloaded Rx PDFs, logs) and is
  excluded from git. Downloaded Rx files contain patient data: keep the PC locked and clear
  `downloads/` regularly.
- Logs: `bot.log`. What's been seen: `state.json` (delete a portal's entry to re-scan it).
