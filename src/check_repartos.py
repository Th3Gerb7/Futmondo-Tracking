"""
Investigar repartos faltantes en la API de news.
Busca eventos customize de las fechas con repartos incompletos.
"""
import os
import sys
import unicodedata
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from supabase import create_client

BASE_URL = "https://api.futmondo.com"


def _normalize(s):
    return unicodedata.normalize("NFKD", s).casefold().strip()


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
    sb = get_sb()

    users = sb.table("LeagueUsers").select("*").execute().data or []
    user_map = {u["IDUser"]: u.get("NameInGame", "?") for u in users}
    name_to_id = {}
    for u in users:
        name = u.get("NameInGame", "")
        if name:
            name_to_id[_normalize(name)] = u["IDUser"]

    # Get existing MoneyEvent IDs
    existing = sb.table("MoneyEvents").select("IDEvent").execute().data or []
    existing_ids = {r["IDEvent"] for r in existing}

    print("=== LOGIN ===")
    sess, token, userid, champ = api_login()
    print("Login OK")

    print("\n=== FETCHING NEWS ===")
    all_news = fetch_all_news(sess, token, userid, champ)
    print(f"Total news: {len(all_news)}")

    # Problem dates: Nov 9, Dec 7, Oct 9
    problem_dates = ["2026-11-09", "2026-12-07", "2026-10-09"]

    for target_date in problem_dates:
        print(f"\n{'='*60}")
        print(f"=== EVENTOS CUSTOMIZE DEL {target_date} ===")

        events = [n for n in all_news
                  if n.get("styp") in ("customize", "bonus")
                  and n.get("created", "").startswith(target_date)]

        print(f"Eventos encontrados en API: {len(events)}")

        for item in events:
            data = item.get("data", {})
            styp = item.get("styp", "")

            if styp == "customize":
                team_name = data.get("name", "")
                amount = data.get("money", 0)
            elif styp == "bonus":
                team_name = data.get("to", "")
                amount = data.get("quantity", 0)
            else:
                continue

            event_id = item.get("_id", "")
            in_db = "EN BD" if event_id in existing_ids else "NO EN BD"
            norm = _normalize(team_name)
            matched_id = name_to_id.get(norm)

            # Try partial match
            if not matched_id:
                for db_key, uid in name_to_id.items():
                    if db_key.startswith(norm) or norm.startswith(db_key):
                        matched_id = uid
                        break

            if matched_id:
                current_name = user_map.get(matched_id, "?")
                match_status = f"→ {current_name}" if current_name != team_name else "✓ match"
            else:
                match_status = "✗ SIN MATCH"

            print(f"\n  ID: {event_id} [{in_db}]")
            print(f"  Nombre en evento: '{team_name}'")
            print(f"  Nombre normalizado: '{norm}'")
            print(f"  Importe: +{amount:,}")
            print(f"  Match: {match_status}")

    # Also search for ALL unmatched customize events across all dates
    print(f"\n{'='*60}")
    print("=== TODOS LOS CUSTOMIZE NO EN BD (posibles cambios de nombre) ===")

    from src.sync_money_events import HISTORICAL_NAMES

    unmatched_events = []
    for item in all_news:
        if item.get("styp") not in ("customize", "bonus"):
            continue
        event_id = item.get("_id", "")
        if event_id in existing_ids:
            continue

        data = item.get("data", {})
        styp = item.get("styp", "")
        if styp == "customize":
            team_name = data.get("name", "")
            amount = data.get("money", 0)
        elif styp == "bonus":
            team_name = data.get("to", "")
            amount = data.get("quantity", 0)
        else:
            continue

        if not team_name or not amount:
            continue

        norm = _normalize(team_name)
        matched = name_to_id.get(norm)
        if not matched:
            for db_key, uid in name_to_id.items():
                if db_key.startswith(norm) or norm.startswith(db_key):
                    matched = uid
                    break
        if not matched:
            matched = HISTORICAL_NAMES.get(norm)

        if not matched:
            unmatched_events.append({
                "id": event_id,
                "date": item.get("created", "")[:10],
                "name": team_name,
                "amount": amount,
            })

    if unmatched_events:
        print(f"\n{len(unmatched_events)} eventos sin match:")
        for e in sorted(unmatched_events, key=lambda x: x["date"]):
            print(f"  {e['date']} | '{e['name']}' | +{e['amount']:,}")
    else:
        print("\nNo hay eventos sin match pendientes")


if __name__ == "__main__":
    run()
