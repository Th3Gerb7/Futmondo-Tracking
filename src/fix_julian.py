"""
Investigar y corregir la transacción deshecha de Julián Álvarez.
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

    # 1. Find Ivan Burkiewicz in LeagueUsers
    print("=== BUSCANDO USUARIOS ===")
    users = sb.table("LeagueUsers").select("*").execute().data or []
    for u in users:
        print(f"  IDUser: {u['IDUser']}")
        print(f"  UserName: {u.get('UserName', '?')}")
        print(f"  NameInGame: {u.get('NameInGame', '?')}")
        print(f"  ActualValueTeam: {u.get('ActualValueTeam', '?')}")
        print()

    # 2. Find all transactions involving Julián Álvarez
    print("=== TRANSACCIONES DE JULIÁN ÁLVAREZ ===")
    tx = sb.table("PressRoom").select("*").ilike("FootballPlayer", "%Juli%lvarez%").execute().data or []
    if not tx:
        tx = sb.table("PressRoom").select("*").ilike("FootballPlayer", "%Julian%").execute().data or []
    if not tx:
        tx = sb.table("PressRoom").select("*").ilike("FootballPlayer", "%Julián%").execute().data or []

    print(f"Transacciones encontradas: {len(tx)}")
    for t in tx:
        print(f"\n  IDTransaction: {t['IDTransaction']}")
        print(f"  FootballPlayer: {t['FootballPlayer']}")
        print(f"  TransactionDate: {t.get('TransactionDate', '?')}")
        print(f"  IDPurchaseUser: {t.get('IDPurchaseUser', 'NULL')}")
        print(f"  IDSalesUser: {t.get('IDSalesUser', 'NULL')}")
        print(f"  PurchaseAmount: {t.get('PurchaseAmount', 0)}")
        print(f"  SalesAmount: {t.get('SalesAmount', 0)}")
        print(f"  TransactionType: {t.get('TransactionType', '?')}")

    # 3. Also check SquadPlayers for Julián Álvarez
    print("\n=== JULIÁN ÁLVAREZ EN PLANTILLAS ===")
    sq = sb.table("SquadPlayers").select("*").ilike("PlayerName", "%Juli%lvarez%").execute().data or []
    if not sq:
        sq = sb.table("SquadPlayers").select("*").ilike("PlayerName", "%Julian%").execute().data or []
    if not sq:
        sq = sb.table("SquadPlayers").select("*").ilike("PlayerName", "%Julián%").execute().data or []

    print(f"Registros encontrados: {len(sq)}")
    for s in sq:
        owner = next((u.get("NameInGame", "?") for u in users if u["IDUser"] == s.get("IDUser")), s.get("IDUser"))
        print(f"\n  Jugador: {s['PlayerName']}")
        print(f"  IDUser (dueño): {s.get('IDUser')} ({owner})")
        print(f"  CurrentValue: {s.get('CurrentValue', '?')}")
        print(f"  BuyPrice: {s.get('BuyPrice', '?')}")


if __name__ == "__main__":
    run()
