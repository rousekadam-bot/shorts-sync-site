#!/usr/bin/env python3
"""Pošle videa z queue/ přes Buffer API na TikTok i s popiskem.

queue/NAZEV.mp4 + queue/NAZEV.txt (popisek). Video se Bufferu předá jako odkaz
na GitHub Pages tohoto repa. Po odeslání se zapíše do posted.json a soubory se
smažou z fronty až po 3 dnech (aby odkaz zůstal dostupný, než Buffer video stáhne).

Proměnné: BUFFER_API_KEY (secret), BUFFER_CHANNEL_ID (volitelné; jinak první TikTok kanál),
BUFFER_MODE (shareNow = hned, addToQueue = do fronty Bufferu podle jeho časů).
"""
import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

API = "https://api.buffer.com"
KEY = os.environ.get("BUFFER_API_KEY", "")
PAGES = "https://rousekadam-bot.github.io/shorts-sync-site/"
QUEUE = Path("queue")
POSTED = Path("posted.json")


def gql(query, variables=None):
    r = requests.post(API, json={"query": query, "variables": variables or {}},
                      headers={"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"},
                      timeout=120)
    try:
        data = r.json()
    except ValueError:
        raise RuntimeError(f"Buffer HTTP {r.status_code}: {r.text[:300]}")
    if data.get("errors"):
        raise RuntimeError(f"Buffer chyba: {json.dumps(data['errors'], ensure_ascii=False)[:2500]}")
    return data["data"]


def tiktok_channel():
    cid = os.environ.get("BUFFER_CHANNEL_ID")
    if cid:
        return cid
    orgs = gql("query { account { organizations { id } } }")["account"]["organizations"]
    for org in orgs:
        chans = gql("query($i: ChannelsInput!) { channels(input: $i) { id service name } }",
                    {"i": {"organizationId": org["id"]}})["channels"]
        for c in chans:
            if c["service"].lower() == "tiktok":
                print(f"TikTok kanál: {c['name']} ({c['id']})")
                return c["id"]
    sys.exit("V Bufferu není připojený TikTok.")


def wait_reachable(url, limit=600):
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            r = requests.head(url, timeout=30, allow_redirects=True)
            if r.status_code == 200:
                return True
        except requests.RequestException:
            pass
        time.sleep(15)
    return False


def main():
    if not KEY:
        sys.exit("Chybí secret BUFFER_API_KEY")
    posted = json.loads(POSTED.read_text()) if POSTED.exists() else []
    done = {p["file"] for p in posted}
    now = datetime.now(timezone.utc)

    # úklid: soubory odeslané před víc než 3 dny smazat z fronty
    for p in posted:
        if datetime.fromisoformat(p.get("due") or p["at"]) < now - timedelta(days=3):
            for f in (QUEUE / p["file"], (QUEUE / p["file"]).with_suffix(".txt"), (QUEUE / p["file"]).with_suffix(".when")):
                if f.exists():
                    f.unlink()
                    print(f"Úklid: {f}")

    videos = sorted(p for p in QUEUE.glob("*.mp4") if p.name not in done) if QUEUE.exists() else []
    if not videos:
        print("Nic nového ve frontě.")
        POSTED.write_text(json.dumps(posted, indent=2, ensure_ascii=False))
        return

    channel = tiktok_channel()
    mode = os.environ.get("BUFFER_MODE", "shareNow")
    failed = False
    for v in videos:
        cap = v.with_suffix(".txt")
        text = cap.read_text().strip() if cap.exists() else v.stem.replace("-", " ")
        url = PAGES + "queue/" + v.name
        if not wait_reachable(url):
            print(f"CHYBA {v.name}: odkaz {url} zatím nefunguje (GitHub Pages)", file=sys.stderr)
            failed = True
            continue
        when = v.with_suffix('.when')
        inp = {"text": text, "channelId": channel, "schedulingType": "automatic", "mode": mode, "assets": {"video": {"url": url}}}
        if when.exists():
            inp["mode"] = "customScheduled"
            inp["dueAt"] = when.read_text().strip()
        try:
            res = gql("""mutation($i: CreatePostInput!) {
                createPost(input: $i) {
                  ... on PostActionSuccess { post { id status } }
                  ... on MutationError { message }
                } }""", {"i": inp})["createPost"]
            if "post" not in res:
                raise RuntimeError(res.get("message", res))
            print(f"OK {v.name} -> Buffer post {res['post']['id']} ({res['post']['status']})")
            posted.append({"file": v.name, "at": now.isoformat(), "due": inp.get("dueAt"), "buffer_id": res["post"]["id"]})
            POSTED.write_text(json.dumps(posted, indent=2, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            failed = True
            print(f"CHYBA {v.name}: {e}", file=sys.stderr)
        time.sleep(60)  # ať jdou díly na TikTok popořadě
    POSTED.write_text(json.dumps(posted, indent=2, ensure_ascii=False))
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
