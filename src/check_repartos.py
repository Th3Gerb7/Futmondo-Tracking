"""
Buscar transacciones de Azón y Vivian para Luis Romance y revertirlas.
"""
import os
import sys
from datetime import datetime
from supabase import create_client

LUIS_USER_ID = "55d8cfdc2b3187a102655381"

def get_sb():
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")
    if not url or not key:
        print("ERROR: SUPABASE_URL y SUPABASE_KEY requeridos")
        sys.exit(1)
    return create_client(url, key)

def run():
    sb = get_sb()

    # 1. Find Azón and Vivian transactions for Luis Romance
    print("=== BUSCANDO TRANSACCIONES DE AZÓN Y VIVIAN PARA LUIS ROMANCE ===\n")

    all_tx = sb.table("PressRoom").select("*").eq("IDPurchaseUser", LUIS_USER_ID).execute().data or []

    azon_txs = [t for t in all_tx if "az" in t.get("FootballPlayer", "").lower() and "n" in t.get("FootballPlayer", "").lower()[-2:]]
    vivian_txs = [t for t in all_tx if "vivian" in t.get("FootballPlayer", "").lower()]

    # Also search by name more broadly
    all_press = sb.table("PressRoom").select("*").execute().data or []

    print(f"Total transacciones en PressRoom: {len(all_press)}")
    print(f"\n--- Transacciones con 'Azón' ---")
    for t in all_press:
        player = t.get("FootballPlayer", "")
        if "az" in player.lower():
            buyer = t.get("IDPurchaseUser", "")
            seller = t.get("IDSalesUser", "")
            print(f"  ID: {t['IDTransaction']}")
            print(f"  Jugador: {player}")
            print(f"  Comprador: {buyer}")
            print(f"  Vendedor: {seller}")
            print(f"  Compra: {t.get('PurchaseAmount')}")
            print(f"  Venta: {t.get('SalesAmount')}")
            print(f"  Tipo: {t.get('TransactionType')}")
            print(f"  Fecha: {t.get('TransactionDate', '')[:10]}")
            print()

    print(f"--- Transacciones con 'Vivian' ---")
    for t in all_press:
        player = t.get("FootballPlayer", "")
        if "vivian" in player.lower():
            buyer = t.get("IDPurchaseUser", "")
            seller = t.get("IDSalesUser", "")
            print(f"  ID: {t['IDTransaction']}")
            print(f"  Jugador: {player}")
            print(f"  Comprador: {buyer}")
            print(f"  Vendedor: {seller}")
            print(f"  Compra: {t.get('PurchaseAmount')}")
            print(f"  Venta: {t.get('SalesAmount')}")
            print(f"  Tipo: {t.get('TransactionType')}")
            print(f"  Fecha: {t.get('TransactionDate', '')[:10]}")
            print()

    # 2. Check all transactions for Luis Romance
    print(f"--- Todas las transacciones de Luis Romance (últimas 10) ---")
    luis_txs = [t for t in all_press
                if t.get("IDPurchaseUser") == LUIS_USER_ID or t.get("IDSalesUser") == LUIS_USER_ID]
    luis_txs.sort(key=lambda x: x.get("TransactionDate", ""), reverse=True)

    for t in luis_txs[:10]:
        player = t.get("FootballPlayer", "")
        is_buy = t.get("IDPurchaseUser") == LUIS_USER_ID
        is_sell = t.get("IDSalesUser") == LUIS_USER_ID
        role = "COMPRA" if is_buy and not is_sell else "VENTA" if is_sell and not is_buy else "COMPRA-VENTA"
        amount = t.get("PurchaseAmount") if is_buy else t.get("SalesAmount")
        print(f"  {t.get('TransactionDate', '')[:10]} | {role} | {player} | {amount} | ID: {t['IDTransaction']}")

    # 3. Check if reversals already exist
    print(f"\n--- Verificando si ya existen reversiones ---")
    rev_azon = sb.table("PressRoom").select("*").eq("IDTransaction", "manual_reversal_azon_luis").execute().data
    rev_vivian = sb.table("PressRoom").select("*").eq("IDTransaction", "manual_reversal_vivian_luis").execute().data
    print(f"  Reversal Azón: {'EXISTE' if rev_azon else 'NO EXISTE'}")
    print(f"  Reversal Vivian: {'EXISTE' if rev_vivian else 'NO EXISTE'}")


if __name__ == "__main__":
    run()
