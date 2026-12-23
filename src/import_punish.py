"""
Importar eventos punish (sanciones) a MoneyEvents.
Busca en la API de news todos los eventos styp=punish que no estén en la BD.
"""
import os
import sys
import unicodedata
from datetime import datetime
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


HISTORICAL_NAMES = {
    _normalize("\U0001f468\U0001f3fb\u200d\u2708\ufe0fIL CONSTRUTORE WL"): "5a60ebbc7f21925d0b1b70d6",
    _normalize("Ivan burkiewicz"): "684b04144e95775f1fce5faa",
    _normalize("palanquitas"): "55d8de28bd8ef59f02dc5c9f",
    _normalize("palanquitas \U0001f579\ufe0f\u2b50"): "55d8de28bd8ef59f02dc5c9f",
    _normalize("Albert"): "693fe892f495ac343647406e",
    _normalize("Bilardismo"): "693fe892f495ac343647406e",
    _normalize("Mister Sextas Pujas\u2b50\u2b50\u2b50\u2b50"): "55d76b39ec12c67f08267d38",
    _normalize("Mister Segundas Pujas"): "55d76b39ec12c67f08267d38",
    _normalize("Perd\u00f3name Boy\u00e9"): "55d8dd73f18b49970234f6e7",
    _normalize("Luis Romance \u2b50\ufe0f\u2b50\ufe0f"): "55d8cfdc2b3187a102655381",
    _normalize("Pescador Luis: Adelante Wartortle!"): "55d8cfdc2b3187a102655381",
}


def run():
    sb = get_sb()

    print("=== LOGIN ===")
    sess, token, userid, champ = api_login()
    print("Login OK")

    print("\n=== FETCHING NEWS ===")
    all_news = fetch_all_news(sess, token, userid, champ)
    print(f"Total news: {len(all_news)}")

    # Build user lookup
    users = sb.table("LeagueUsers").select("IDUser, NameInGame").execute().data or []
    name_to_id = {}
    for u in users:
        name = u.get("NameInGame", "")
        if name:
            name_to_id[_normalize(name)] = u["IDUser"]

    # Get existing event IDs
    existing = sb.table("MoneyEvents").select("IDEvent").execute().data or []
    existing_ids = {r["IDEvent"] for r in existing}
    print(f"Eventos existentes en BD: {len(existing_ids)}")

    # Find punish events
    punish_events = [n for n in all_news if n.get("styp") == "punish"]
    print(f"\nEventos punish encontrados en API: {len(punish_events)}")

    rows = []
    for item in punish_events:
        event_id = item.get("_id")
        if not event_id or event_id in existing_ids:
            print(f"  SKIP {event_id} (ya existe)")
            continue

        data = item.get("data", {})
        team_name = data.get("to", "")
        amount = data.get("quantity", 0)
        if not team_name or not amount:
            continue

        norm = _normalize(team_name)
        user_id = name_to_id.get(norm)
        if not user_id:
            for db_key, uid in name_to_id.items():
                if db_key.startswith(norm) or norm.startswith(db_key):
                    user_id = uid
                    break
        if not user_id:
            user_id = HISTORICAL_NAMES.get(norm)
        if not user_id:
            print(f"  WARNING: sin match para '{team_name}'")
            continue

        user_name = next((u.get("NameInGame") for u in users if u["IDUser"] == user_id), "?")

        rows.append({
            "IDEvent": event_id,
            "EventDate": item.get("created"),
            "IDUser": user_id,
            "Amount": -amount,
            "EventType": "punish",
            "Description": item.get("txt", ""),
            "UpdatedAt": datetime.utcnow().isoformat(),
        })
        print(f"  INSERT: {user_name} → -{amount:,.0f}")

    if rows:
        sb.table("MoneyEvents").insert(rows).execute()
        print(f"\n✓ {len(rows)} sanciones insertadas en MoneyEvents")
    else:
        print("\nNo hay sanciones nuevas para insertar")

    # Summary
    print("\n=== RESUMEN DE SANCIONES ===")
    from collections import defaultdict
    totals = defaultdict(int)
    for r in rows:
        name = next((u.get("NameInGame") for u in users if u["IDUser"] == r["IDUser"]), "?")
        totals[name] += abs(r["Amount"])
    for name, total in sorted(totals.items(), key=lambda x: -x[1]):
        print(f"  {name}: -{total:,.0f}")


if __name__ == "__main__":
    run()
