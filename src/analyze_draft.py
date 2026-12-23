"""
Explorar TODOS los eventos de news del 19-21/12 para encontrar
las sanciones económicas del draft.
"""
import os
import sys
import json
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://api.futmondo.com"


def api_login():
    email = os.environ.get("FUTMONDO_EMAIL")
    pwd = os.environ.get("FUTMONDO_PASSWORD")
    champ = os.environ.get("CHAMPIONSHIP_ID")
    if not all([email, pwd, champ]):
        print("ERROR: FUTMONDO_EMAIL, FUTMONDO_PASSWORD, CHAMPIONSHIP_ID requeridos")
        sys.exit(1)

    sess = requests.Session()
    sess.headers.update({
        "Content-Type": "application/json",
        "Origin": "https://app.futmondo.com",
        "Referer": "https://app.futmondo.com/",
        "User-Agent": "Mozilla/5.0",
    })
    retry = Retry(total=3, backoff_factor=1, status_forcelist=[502, 503, 504],
                  allowed_methods=frozenset(["POST"]))
    sess.mount("https://", HTTPAdapter(max_retries=retry))

    body = {
        "header": {"token": "null", "userid": ""},
        "query": {"mail": email, "pwd": pwd},
        "answer": {},
    }
    resp = sess.post(f"{BASE_URL}/5/login/with_mail", json=body, timeout=30)
    resp.raise_for_status()
    mobile = resp.json().get("answer", {}).get("mobile", {})
    return sess, mobile.get("token"), mobile.get("userid"), champ


def fetch_all_news(sess, token, userid, champ):
    all_news = []
    seen = set()
    cursor = ""

    while True:
        body = {
            "header": {"token": token, "userid": userid},
            "query": {"championshipId": champ, "from": cursor},
            "answer": {},
        }
        resp = sess.post(f"{BASE_URL}/2/locker/news", json=body, timeout=30)
        resp.raise_for_status()
        news = resp.json().get("answer", {}).get("news", [])
        if not news:
            break

        new_count = 0
        for item in news:
            nid = item.get("_id", "")
            if nid and nid not in seen:
                seen.add(nid)
                all_news.append(item)
                new_count += 1

        last_id = news[-1].get("_id", "")
        if new_count == 0 or not last_id or last_id == cursor:
            break
        cursor = last_id

    return all_news


def run():
    print("=== LOGIN ===")
    sess, token, userid, champ = api_login()
    print(f"Login OK")

    print("\n=== FETCHING ALL NEWS ===")
    all_news = fetch_all_news(sess, token, userid, champ)
    print(f"Total news items: {len(all_news)}")

    # Show ALL events from Dec 19-21, not just customize
    print("\n=== TODOS LOS EVENTOS 19-21 DIC 2026 (cronológico) ===")
    target_events = []
    for item in all_news:
        created = item.get("created", "")
        if "2026-12-19" in created or "2026-12-20" in created or "2026-12-21" in created:
            target_events.append(item)

    # Sort by created date
    target_events.sort(key=lambda x: x.get("created", ""))

    print(f"Total eventos encontrados: {len(target_events)}\n")

    for item in target_events:
        created = item.get("created", "")
        styp = item.get("styp", "")
        txt = item.get("txt", "")
        data = item.get("data", {})

        print(f"--- [{created[:19]}] styp={styp} ID={item.get('_id')} ---")
        print(f"  txt: {txt[:300]}")

        # Show data fields
        if data:
            print(f"  data keys: {sorted(data.keys())}")
            for dk in sorted(data.keys()):
                dv = data[dk]
                if isinstance(dv, (dict, list)):
                    print(f"  data.{dk}: {json.dumps(dv, ensure_ascii=False, default=str)[:200]}")
                else:
                    print(f"  data.{dk}: {dv}")

        # Show any other non-standard fields
        for key in sorted(item.keys()):
            if key in ("_id", "created", "styp", "data", "txt", "t", "typ", "u"):
                continue
            val = item[key]
            if isinstance(val, (dict, list)):
                print(f"  {key}: {json.dumps(val, ensure_ascii=False, default=str)[:200]}")
            else:
                print(f"  {key}: {val}")

        print()


if __name__ == "__main__":
    run()
