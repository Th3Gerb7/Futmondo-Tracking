"""
Buscar eventos revert en la API de news y compras de Azón/Vivian en PressRoom (sin límite).
"""
import os
import sys
import unicodedata
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from supabase import create_client

BASE_URL = "https://api.futmondo.com"
LUIS_USER_ID = "55d8cfdc2b3187a102655381"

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

    # 1. Check PressRoom with pagination to get ALL transactions
    print("=== BUSCANDO AZÓN/VIVIAN EN PRESSROOM (PAGINADO) ===")
    all_press = []
    offset = 0
    while True:
        batch = sb.table("PressRoom").select("*").range(offset, offset + 999).execute().data or []
        all_press.extend(batch)
        if len(batch) < 1000:
            break
        offset += 1000

    print(f"Total transacciones en PressRoom: {len(all_press)}")

    azon_found = False
    vivian_found = False
    for t in all_press:
        player = _normalize(t.get("FootballPlayer", ""))
        is_luis = t.get("IDPurchaseUser") == LUIS_USER_ID or t.get("IDSalesUser") == LUIS_USER_ID
        if is_luis and ("azon" in player and "palaz" not in player and "sazon" not in player):
            azon_found = True
            print(f"  AZÓN: {t['IDTransaction']} | {t.get('FootballPlayer')} | "
                  f"Buy: {t.get('PurchaseAmount')} | Sell: {t.get('SalesAmount')} | "
                  f"Fecha: {t.get('TransactionDate', '')[:10]}")
        if is_luis and "vivian" in player:
            vivian_found = True
            print(f"  VIVIAN: {t['IDTransaction']} | {t.get('FootballPlayer')} | "
                  f"Buy: {t.get('PurchaseAmount')} | Sell: {t.get('SalesAmount')} | "
                  f"Fecha: {t.get('TransactionDate', '')[:10]}")

    if not azon_found:
        print("  Azón para Luis Romance: NO ENCONTRADO")
    if not vivian_found:
        print("  Vivian para Luis Romance: NO ENCONTRADO")

    # 2. Check API news for revert events
    print("\n=== LOGIN API ===")
    sess, token, userid, champ = api_login()
    print("Login OK")

    print("\n=== BUSCANDO EVENTOS REVERT EN LA API ===")
    all_news = fetch_all_news(sess, token, userid, champ)
    print(f"Total news: {len(all_news)}")

    reverts = [n for n in all_news if n.get("styp") == "revert"]
    print(f"Eventos revert: {len(reverts)}")
    for r in reverts:
        import json
        print(f"\n  ID: {r.get('_id')}")
        print(f"  Fecha: {r.get('created', '')}")
        print(f"  styp: {r.get('styp')}")
        print(f"  txt: {r.get('txt', '')[:200]}")
        print(f"  data: {json.dumps(r.get('data', {}), ensure_ascii=False)[:500]}")

    # 3. Check API pressroom for Azón/Vivian
    print("\n=== BUSCANDO AZÓN/VIVIAN EN API PRESSROOM ===")
    all_pressroom = []
    seen = set()
    cursor = ""
    for _pass in range(3):
        cursor = ""
        while True:
            body = {
                "header": {"token": token, "userid": userid},
                "query": {"championshipId": champ, "from": cursor},
                "answer": {},
            }
            resp = sess.post(f"{BASE_URL}/1/locker/pressroom", json=body, timeout=30)
            resp.raise_for_status()
            news = resp.json().get("answer", {}).get("news", [])
            if not news:
                break
            for item in news:
                nid = item.get("_id", "")
                if nid and nid not in seen:
                    seen.add(nid)
                    all_pressroom.append(item)
            last_id = news[-1].get("_id", "")
            if not last_id or last_id == cursor:
                break
            cursor = last_id
        import time
        time.sleep(2)

    print(f"Total en API pressroom: {len(all_pressroom)}")

    for item in all_pressroom:
        player_name = item.get("_player", {}).get("name", "")
        pn = _normalize(player_name)
        if ("azon" in pn and "palaz" not in pn and "sazon" not in pn) or "vivian" in pn:
            buyer = item.get("_buyer", {})
            seller = item.get("_seller", {})
            print(f"\n  ID: {item.get('_id')}")
            print(f"  Jugador: {player_name}")
            print(f"  Comprador: {buyer.get('name', '')} (ID: {buyer.get('_id', '')})")
            print(f"  Vendedor: {seller.get('name', '')} (ID: {seller.get('_id', '')})")
            print(f"  Precio: {item.get('price')}")
            print(f"  Fecha: {item.get('created', '')[:10]}")


if __name__ == "__main__":
    run()
