"""Microsoft 365 helper: Admin Checklist (Excel table) + Outlook, via Microsoft Graph.
Sign-in is a one-time device code ("go to microsoft.com/devicelogin and type this code");
the token is cached in ms_token_cache.json on this PC.
"""
import json
from pathlib import Path
from urllib.parse import quote

import msal
import requests

GRAPH = "https://graph.microsoft.com/v1.0"
SCOPES = ["Files.ReadWrite.All", "Mail.Read", "Mail.Read.Shared", "Mail.Send"]


class M365:
    def __init__(self, cfg, cache_path: Path):
        self.cfg = cfg
        self.cache_path = cache_path
        self.cache = msal.SerializableTokenCache()
        if cache_path.exists():
            self.cache.deserialize(cache_path.read_text())
        self.app = msal.PublicClientApplication(
            cfg["client_id"], authority=f"https://login.microsoftonline.com/{cfg.get('tenant', 'organizations')}",
            token_cache=self.cache)

    def _token(self):
        accts = self.app.get_accounts()
        res = self.app.acquire_token_silent(SCOPES, account=accts[0]) if accts else None
        if not res:
            flow = self.app.initiate_device_flow(scopes=SCOPES)
            print(flow["message"])                    # tells you the code + website to sign in
            res = self.app.acquire_token_by_device_flow(flow)
        if self.cache.has_state_changed:
            self.cache_path.write_text(self.cache.serialize())
        if "access_token" not in res:
            raise RuntimeError(f"Microsoft sign-in failed: {res.get('error_description')}")
        return res["access_token"]

    def _req(self, method, url, **kw):
        r = requests.request(method, url if url.startswith("http") else GRAPH + url,
                             headers={"Authorization": f"Bearer {self._token()}"}, timeout=60, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"Graph {method} {url} -> {r.status_code}: {r.text[:300]}")
        return r.json() if r.text else {}

    # ---- Admin Checklist ----
    def _workbook(self):
        path = quote(self.cfg["checklist_drive_item_path"])
        site = self.cfg.get("checklist_sharepoint_site")
        return f"/sites/{site}/drive/root:{path}:/workbook" if site else f"/me/drive/root:{path}:/workbook"

    def append_table_row(self, values):
        t = quote(self.cfg["job_tracking_table"])
        self._req("POST", f"{self._workbook()}/tables/{t}/rows", json={"values": [values]})

    # ---- Outlook ----
    def messages_since(self, since_iso):
        boxes = self.cfg.get("mailboxes") or ["me"]
        out = []
        for b in boxes:
            base = "/me" if b == "me" else f"/users/{quote(b)}"
            url = (f"{base}/mailFolders/inbox/messages?$filter=receivedDateTime ge {since_iso}"
                   "&$select=id,subject,from,receivedDateTime&$orderby=receivedDateTime&$top=50")
            out += self._req("GET", url).get("value", [])
        return out

    def send_mail(self, to, subject, body):
        self._req("POST", "/me/sendMail", json={"message": {
            "subject": subject, "body": {"contentType": "Text", "content": body},
            "toRecipients": [{"emailAddress": {"address": a}} for a in to]}, "saveToSentItems": False})
