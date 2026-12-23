"""
Revertir la transacción deshecha de Julián Álvarez para Ivan Burkiewicz.
Añade una transacción de reversión (venta) para restaurar su balance.
"""
import os
import sys
from datetime import datetime, timezone
from supabase import create_client


def get_sb():
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")
    if not url or not key:
        print("ERROR: SUPABASE_URL y SUPABASE_KEY requeridos")
        sys.exit(1)
    return create_client(url, key)


IVAN_USER_ID = "684b04144e95775f1fce5faa"
ORIGINAL_TX_ID = "6b24c3a19f2da0070078bbe3"
REVERSAL_TX_ID = "manual_reversal_julian_ivan"
ORIGINAL_AMOUNT = 64700004.0


def run():
    sb = get_sb()

    # 1. Verify original transaction exists
    print("=== VERIFICANDO TRANSACCIÓN ORIGINAL ===")
    orig = sb.table("PressRoom").select("*").eq("IDTransaction", ORIGINAL_TX_ID).execute().data
    if not orig:
        print(f"  ERROR: Transacción {ORIGINAL_TX_ID} no encontrada")
        sys.exit(1)

    t = orig[0]
    print(f"  IDTransaction: {t['IDTransaction']}")
    print(f"  FootballPlayer: {t['FootballPlayer']}")
    print(f"  IDPurchaseUser: {t.get('IDPurchaseUser')}")
    print(f"  PurchaseAmount: {t.get('PurchaseAmount')}")
    print(f"  TransactionDate: {t.get('TransactionDate')}")

    assert t.get("IDPurchaseUser") == IVAN_USER_ID, "El comprador no es Ivan Burkiewicz"
    assert float(t.get("PurchaseAmount", 0)) == -ORIGINAL_AMOUNT, "El importe no coincide"
    print("  ✓ Transacción verificada correctamente")

    # 2. Check if reversal already exists
    print("\n=== COMPROBANDO SI YA EXISTE LA REVERSIÓN ===")
    existing = sb.table("PressRoom").select("*").eq("IDTransaction", REVERSAL_TX_ID).execute().data
    if existing:
        print(f"  Ya existe la reversión: {existing[0]}")
        print("  No se hace nada.")
        return

    # 3. Insert reversal transaction
    print("\n=== INSERTANDO TRANSACCIÓN DE REVERSIÓN ===")
    now = datetime.now(timezone.utc).isoformat()
    reversal = {
        "IDTransaction": REVERSAL_TX_ID,
        "TransactionDate": t.get("TransactionDate"),
        "FootballPlayer": "Julián Álvarez",
        "IDPurchaseUser": None,
        "IDSalesUser": IVAN_USER_ID,
        "PurchaseAmount": 0,
        "SalesAmount": ORIGINAL_AMOUNT,
        "TransactionType": "Venta",
        "UpdatedAt": now,
    }

    result = sb.table("PressRoom").upsert(reversal).execute()
    print(f"  Reversión insertada: {REVERSAL_TX_ID}")
    print(f"  Jugador: Julián Álvarez")
    print(f"  IDSalesUser: {IVAN_USER_ID} (Ivan Burkiewicz / El Terrorista de Arqueros)")
    print(f"  SalesAmount: +{ORIGINAL_AMOUNT:,.0f}")
    print(f"  Efecto neto en balance: Compra (-{ORIGINAL_AMOUNT:,.0f}) + Reversión (+{ORIGINAL_AMOUNT:,.0f}) = 0")

    # 4. Verify final state
    print("\n=== VERIFICACIÓN FINAL ===")
    all_julian = sb.table("PressRoom").select("*").ilike("FootballPlayer", "%Juli%lvarez%").eq("IDPurchaseUser", IVAN_USER_ID).execute().data or []
    all_julian += sb.table("PressRoom").select("*").ilike("FootballPlayer", "%Juli%lvarez%").eq("IDSalesUser", IVAN_USER_ID).execute().data or []

    total = 0
    for tx in all_julian:
        amt = float(tx.get("PurchaseAmount", 0)) + float(tx.get("SalesAmount", 0))
        total += amt
        print(f"  {tx['IDTransaction']}: {tx['TransactionType']} → {amt:+,.0f}")

    print(f"\n  Efecto neto de Julián Álvarez en balance de Ivan: {total:+,.0f}")
    if total == 0:
        print("  ✓ CORRECTO: Balance restaurado, el fichaje no tiene efecto")
    else:
        print(f"  ⚠ ATENCIÓN: Efecto neto no es 0, revisar manualmente")


if __name__ == "__main__":
    run()
