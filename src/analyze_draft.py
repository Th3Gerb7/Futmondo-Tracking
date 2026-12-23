"""
Analizar transacciones del draft del 19/12 en la pressroom.
"""
import os
import sys
from supabase import create_client


def get_sb():
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")
    if not url or not key:
        print("ERROR: SUPABASE_URL y SUPABASE_KEY requeridos")
        sys.exit(1)
    return create_client(url, key)


def run():
    sb = get_sb()

    # Load users
    users = sb.table("LeagueUsers").select("*").execute().data or []
    user_map = {u["IDUser"]: u.get("NameInGame", u.get("UserName", "?")) for u in users}

    # Get all transactions from Dec 18-22 to cover the draft period
    print("=== TRANSACCIONES 18-22 DICIEMBRE 2026 ===")
    tx = sb.table("PressRoom").select("*") \
        .gte("TransactionDate", "2026-12-18T00:00:00") \
        .lte("TransactionDate", "2026-12-22T23:59:59") \
        .order("TransactionDate") \
        .execute().data or []

    print(f"Total transacciones encontradas: {len(tx)}\n")

    for t in tx:
        buyer = user_map.get(t.get("IDPurchaseUser"), t.get("IDPurchaseUser") or "Futmondo")
        seller = user_map.get(t.get("IDSalesUser"), t.get("IDSalesUser") or "Futmondo")
        purchase = float(t.get("PurchaseAmount", 0))
        sales = float(t.get("SalesAmount", 0))
        print(f"  Fecha: {t.get('TransactionDate', '?')}")
        print(f"  ID: {t['IDTransaction']}")
        print(f"  Jugador: {t['FootballPlayer']}")
        print(f"  Tipo: {t.get('TransactionType', '?')}")
        print(f"  Comprador: {buyer}")
        print(f"  Vendedor: {seller}")
        if purchase: print(f"  PurchaseAmount: {purchase:,.0f}")
        if sales: print(f"  SalesAmount: {sales:,.0f}")
        print()

    # Also check MoneyEvents in that range
    print("\n=== MONEY EVENTS 18-22 DICIEMBRE 2026 ===")
    me = sb.table("MoneyEvents").select("*") \
        .gte("EventDate", "2026-12-18T00:00:00") \
        .lte("EventDate", "2026-12-22T23:59:59") \
        .order("EventDate") \
        .execute().data or []

    print(f"Total eventos encontrados: {len(me)}\n")
    for e in me:
        user = user_map.get(e.get("IDUser"), e.get("IDUser") or "?")
        print(f"  Fecha: {e.get('EventDate', '?')}")
        print(f"  ID: {e['IDEvent']}")
        print(f"  Usuario: {user}")
        print(f"  Amount: {float(e.get('Amount', 0)):,.0f}")
        print(f"  Descripción: {e.get('Description', '?')}")
        print()

    # Now get ALL transactions period to see Dec 19-20 specifically
    print("\n=== RESUMEN POR FECHA (solo Compras de Futmondo, posible draft) ===")
    all_tx = sb.table("PressRoom").select("*") \
        .gte("TransactionDate", "2026-12-19T00:00:00") \
        .lte("TransactionDate", "2026-12-20T23:59:59") \
        .order("TransactionDate") \
        .execute().data or []

    print(f"Transacciones 19-20 dic: {len(all_tx)}\n")
    for t in all_tx:
        buyer = user_map.get(t.get("IDPurchaseUser"), t.get("IDPurchaseUser") or "Futmondo")
        seller = user_map.get(t.get("IDSalesUser"), t.get("IDSalesUser") or "Futmondo")
        purchase = float(t.get("PurchaseAmount", 0))
        sales = float(t.get("SalesAmount", 0))
        print(f"  {t.get('TransactionDate','?')[:16]} | {t['FootballPlayer']:25s} | {buyer:30s} → {t.get('TransactionType','?'):15s} | {purchase:>+15,.0f} / {sales:>+15,.0f}")


if __name__ == "__main__":
    run()
