"""
Explorar los eventos del draft del 20/12 en la API de news.
Busca eventos customize del administrador que asignan jugadores.
"""
import os
import sys
import json
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from supabase import create_client

BASE_URL = "https://api.futmondo.com"


def get_sb():
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")
    if not url or not key:
        print("ERROR: SUPABASE_URL y SUPABASE_KEY requeridos")
        sys.exit(1)
    return create_client(url, key)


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
    token = mobile.get("token")
    userid = mobile.get("userid")
    return sess, token, userid, champ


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
    print(f"Login OK: userid={userid}")

    print("\n=== FETCHING ALL NEWS ===")
    all_news = fetch_all_news(sess, token, userid, champ)
    print(f"Total news items: {len(all_news)}")

    # Filter customize events from Dec 19-21
    print("\n=== CUSTOMIZE EVENTS 19-21 DIC 2026 ===")
    draft_events = []
    for item in all_news:
        styp = item.get("styp", "")
        created = item.get("created", "")
        if styp == "customize" and "2026-12-" in created:
            day = created[8:10] if len(created) > 10 else ""
            if day in ("19", "20", "21"):
                draft_events.append(item)

    print(f"Customize events encontrados: {len(draft_events)}\n")

    for item in draft_events:
        print(f"--- Event ID: {item.get('_id')} ---")
        print(f"  Created: {item.get('created')}")
        print(f"  styp: {item.get('styp')}")

        # Dump key fields
        data = item.get("data", {})
        if data:
            print(f"  data.name: {data.get('name', '?')}")
            print(f"  data.money: {data.get('money', '?')}")
            print(f"  data.points: {data.get('points', '?')}")

        # Look for player-related fields
        for key in sorted(item.keys()):
            if key in ("_id", "created", "styp", "data"):
                continue
            val = item[key]
            if isinstance(val, (dict, list)):
                print(f"  {key}: {json.dumps(val, ensure_ascii=False, default=str)[:300]}")
            else:
                print(f"  {key}: {val}")

        # Deep dump data object
        if data:
            print(f"  --- full data keys: {sorted(data.keys())}")
            for dk in sorted(data.keys()):
                dv = data[dk]
                if isinstance(dv, (dict, list)):
                    print(f"  data.{dk}: {json.dumps(dv, ensure_ascii=False, default=str)[:500]}")
                else:
                    print(f"  data.{dk}: {dv}")

        print()

    # Also get current squad players to find draft picks' values
    print("\n=== JUGADORES POSIBLEMENTE DEL DRAFT (en plantillas actuales) ===")
    sb = get_sb()
    draft_names = set()
    for item in draft_events:
        data = item.get("data", {})
        players = data.get("players", [])
        if isinstance(players, list):
            for p in players:
                if isinstance(p, dict):
                    draft_names.add(p.get("name", ""))
                elif isinstance(p, str):
                    draft_names.add(p)

    if draft_names:
        print(f"Nombres de jugadores del draft encontrados: {draft_names}")
        for name in sorted(draft_names):
            if not name:
                continue
            sq = sb.table("SquadPlayers").select("*").ilike("PlayerName", f"%{name}%").execute().data or []
            for s in sq:
                print(f"  {s['PlayerName']} | IDUser: {s.get('IDUser')} | Value: {s.get('CurrentValue')} | BuyPrice: {s.get('BuyPrice')}")
    else:
        print("No se encontraron campos 'players' en los eventos. Ver dump arriba para identificar la estructura.")


if __name__ == "__main__":
    run()
