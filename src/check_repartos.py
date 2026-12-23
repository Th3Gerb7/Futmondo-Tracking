"""
Buscar transacciones de Azón y Vivian para Luis Romance de forma exhaustiva.
"""
import os
import sys
import unicodedata
from supabase import create_client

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

def run():
    sb = get_sb()

    all_press = sb.table("PressRoom").select("*").execute().data or []
    print(f"Total transacciones: {len(all_press)}")

    # Search for Azón specifically
    print("\n=== BUSQUEDA: 'azón' (exacto) ===")
    for t in all_press:
        player = _normalize(t.get("FootballPlayer", ""))
        if "azon" in player and "palaz" not in player and "sazon" not in player:
            print(f"  {t['IDTransaction']} | {t.get('FootballPlayer')} | "
                  f"Buyer: {t.get('IDPurchaseUser')} | Seller: {t.get('IDSalesUser')} | "
                  f"Buy: {t.get('PurchaseAmount')} | Sell: {t.get('SalesAmount')} | "
                  f"Fecha: {t.get('TransactionDate', '')[:10]} | Tipo: {t.get('TransactionType')}")

    # Search for Vivian
    print("\n=== BUSQUEDA: 'vivian' ===")
    for t in all_press:
        player = _normalize(t.get("FootballPlayer", ""))
        if "vivian" in player:
            print(f"  {t['IDTransaction']} | {t.get('FootballPlayer')} | "
                  f"Buyer: {t.get('IDPurchaseUser')} | Seller: {t.get('IDSalesUser')} | "
                  f"Buy: {t.get('PurchaseAmount')} | Sell: {t.get('SalesAmount')} | "
                  f"Fecha: {t.get('TransactionDate', '')[:10]} | Tipo: {t.get('TransactionType')}")

    # Search for auto_ prefixed transactions for Luis Romance
    print("\n=== TRANSACCIONES AUTO-RECOVER PARA LUIS ROMANCE ===")
    for t in all_press:
        if t["IDTransaction"].startswith("auto_") and (
            t.get("IDPurchaseUser") == LUIS_USER_ID or t.get("IDSalesUser") == LUIS_USER_ID):
            print(f"  {t['IDTransaction']} | {t.get('FootballPlayer')} | "
                  f"Buy: {t.get('PurchaseAmount')} | Sell: {t.get('SalesAmount')} | "
                  f"Fecha: {t.get('TransactionDate', '')[:10]}")

    # Search for all manual_ prefixed transactions
    print("\n=== TRANSACCIONES MANUALES (manual_) ===")
    for t in all_press:
        if t["IDTransaction"].startswith("manual_"):
            print(f"  {t['IDTransaction']} | {t.get('FootballPlayer')} | "
                  f"Buyer: {t.get('IDPurchaseUser')} | Seller: {t.get('IDSalesUser')} | "
                  f"Buy: {t.get('PurchaseAmount')} | Sell: {t.get('SalesAmount')} | "
                  f"Fecha: {t.get('TransactionDate', '')[:10]}")

    # Check SquadPlayers for Luis - is Azón or Vivian in his squad?
    print("\n=== PLANTILLA ACTUAL DE LUIS ROMANCE ===")
    squad = sb.table("SquadPlayers").select("*").eq("IDUser", LUIS_USER_ID).execute().data or []
    for p in sorted(squad, key=lambda x: x.get("PlayerName", "")):
        name = p.get("PlayerName", "")
        pname = _normalize(name)
        marker = ""
        if "azon" in pname or "vivian" in pname:
            marker = " <<<< ENCONTRADO"
        print(f"  {name} | Valor: {p.get('CurrentValue')} | BuyPrice: {p.get('BuyPrice')}{marker}")


if __name__ == "__main__":
    run()
