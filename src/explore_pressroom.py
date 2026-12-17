"""
Explorar los campos raw de la API de pressroom para encontrar
cómo se distinguen cesiones de compra-ventas normales.
"""
import json
from src.futmondo_api import login, _post
from src.config import CHAMPIONSHIP_ID


def run():
    token, userid = login()
    print("Login OK\n")

    # Fetch first page of pressroom
    answer = _post("/1/locker/pressroom", token, userid, {
        "championshipId": CHAMPIONSHIP_ID,
        "from": "",
    })
    news = answer.get("news", [])
    print(f"Transacciones en primera página: {len(news)}\n")

    if not news:
        print("No hay transacciones")
        return

    # Collect all unique keys across all transactions
    all_keys = set()
    for item in news:
        all_keys.update(item.keys())
        # Also check nested objects
        for k, v in item.items():
            if isinstance(v, dict):
                for subk in v.keys():
                    all_keys.add(f"{k}.{subk}")

    print("=" * 60)
    print("TODAS LAS CLAVES ENCONTRADAS EN TRANSACCIONES:")
    print("=" * 60)
    for k in sorted(all_keys):
        print(f"  {k}")

    # Dump first 30 transactions with ALL fields
    print("\n" + "=" * 60)
    print("PRIMERAS 30 TRANSACCIONES (todos los campos)")
    print("=" * 60)
    for i, item in enumerate(news[:30], 1):
        print(f"\n--- TX #{i} ---")
        # Print key fields first
        player = item.get("_player", {}).get("name", "?")
        buyer = item.get("_buyer", {}).get("name", "?")
        seller = item.get("_seller", {}).get("name", "?")
        price = item.get("price", 0)
        print(f"  Jugador: {player}")
        print(f"  Comprador: {buyer}")
        print(f"  Vendedor: {seller}")
        print(f"  Precio: {price:,}")
        # Print ALL other fields
        for k, v in sorted(item.items()):
            if k in ("_player", "_buyer", "_seller", "price"):
                continue
            if isinstance(v, dict):
                print(f"  {k}: {json.dumps(v, ensure_ascii=False)}")
            else:
                print(f"  {k}: {v}")

    # Now look for any field that might indicate cesión
    # Group by unique values of non-standard fields
    print("\n" + "=" * 60)
    print("ANÁLISIS DE CAMPOS ÚNICOS (buscando indicador de cesión)")
    print("=" * 60)

    # Check all string/boolean/number fields for unique values
    field_values = {}
    for item in news:
        for k, v in item.items():
            if k in ("_id", "created", "price", "_player", "_buyer", "_seller", "updatedAt", "__v"):
                continue
            if isinstance(v, (str, bool, int, float)):
                if k not in field_values:
                    field_values[k] = set()
                field_values[k].add(str(v))

    for k, vals in sorted(field_values.items()):
        if len(vals) <= 20:
            print(f"\n  {k}: {sorted(vals)}")
        else:
            print(f"\n  {k}: {len(vals)} valores únicos (primeros 10: {sorted(list(vals))[:10]})")

    # Now try to find cesiones by looking at transactions with very low prices
    # between users - maybe there's a "type" or "loan" field
    print("\n" + "=" * 60)
    print("TRANSACCIONES BARATAS (< 500K) ENTRE USUARIOS")
    print("=" * 60)
    for item in news:
        price = item.get("price", 0)
        buyer = item.get("_buyer", {})
        seller = item.get("_seller", {})
        if price < 500000 and buyer.get("name") and seller.get("name"):
            player = item.get("_player", {}).get("name", "?")
            print(f"\n  {player}: {price:,}")
            print(f"    Comprador: {buyer.get('name')} (id: {buyer.get('_id')})")
            print(f"    Vendedor: {seller.get('name')} (id: {seller.get('_id')})")
            for k, v in sorted(item.items()):
                if k not in ("_player", "_buyer", "_seller", "price", "_id", "created", "updatedAt", "__v"):
                    print(f"    {k}: {v}")


if __name__ == "__main__":
    run()
