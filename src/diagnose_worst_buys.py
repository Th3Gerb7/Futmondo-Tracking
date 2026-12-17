"""
Diagnóstico: Peores compras de la liga.
Cruza compras y ventas del mismo jugador por el mismo usuario
para encontrar las mayores pérdidas.
Excluye cesiones (ventas a Futmondo) — solo cuenta ventas reales entre usuarios.
"""
import sys
from src.supabase_client import get_client
from collections import defaultdict


def run():
    sb = get_client()

    # Fetch all PressRoom transactions
    print("=== FETCHING PRESSROOM ===")
    all_tx = []
    page = 0
    while True:
        resp = sb.table("PressRoom").select("*").range(page * 1000, (page + 1) * 1000 - 1).execute()
        if not resp.data:
            break
        all_tx.extend(resp.data)
        if len(resp.data) < 1000:
            break
        page += 1
    print(f"Total transacciones: {len(all_tx)}")

    # Fetch LeagueUsers for names
    users_resp = sb.table("LeagueUsers").select("*").execute()
    users = {u["IDUser"]: u for u in users_resp.data}
    print(f"Total usuarios: {len(users)}")

    # Classify transactions
    tx_by_type = defaultdict(int)
    for tx in all_tx:
        tx_by_type[tx.get("TransactionType", "?")] += 1
    print(f"\nTransacciones por tipo:")
    for t, c in sorted(tx_by_type.items()):
        print(f"  {t}: {c}")

    # Build per-user buy and sell records for each player
    # Include tx_type to distinguish real sales vs cesiones
    buys = defaultdict(lambda: defaultdict(list))
    sells = defaultdict(lambda: defaultdict(list))

    for tx in all_tx:
        player = tx.get("FootballPlayer", "")
        if not player:
            continue

        buy_user = tx.get("IDPurchaseUser")
        sell_user = tx.get("IDSalesUser")
        purchase_amt = float(tx.get("PurchaseAmount") or 0)
        sales_amt = float(tx.get("SalesAmount") or 0)
        date = tx.get("TransactionDate", "")
        tx_id = tx.get("IDTransaction", "")
        tx_type = tx.get("TransactionType", "")

        # A buy: user is IDPurchaseUser, amount is PurchaseAmount (negative)
        if buy_user and buy_user in users and purchase_amt < 0:
            buys[buy_user][player].append((date, abs(purchase_amt), tx_id, tx_type))

        # A sell: user is IDSalesUser, amount is SalesAmount (positive)
        if sell_user and sell_user in users and sales_amt > 0:
            sells[sell_user][player].append((date, sales_amt, tx_id, tx_type))

    # Match buy-sell pairs chronologically
    pairs = []
    for user_id in set(list(buys.keys()) + list(sells.keys())):
        for player in buys[user_id]:
            if player not in sells[user_id]:
                continue
            user_buys = sorted(buys[user_id][player], key=lambda x: x[0])
            user_sells = sorted(sells[user_id][player], key=lambda x: x[0])

            buy_idx = 0
            for sell_date, sell_amt, sell_tx, sell_type in user_sells:
                while buy_idx < len(user_buys) and user_buys[buy_idx][0] > sell_date:
                    buy_idx += 1
                if buy_idx < len(user_buys) and user_buys[buy_idx][0] <= sell_date:
                    buy_date, buy_amt, buy_tx, buy_type = user_buys[buy_idx]
                    loss = buy_amt - sell_amt
                    pct = (loss / buy_amt * 100) if buy_amt > 0 else 0
                    user_name = users.get(user_id, {}).get("NameInGame", user_id)
                    # Classify: cesión = sell type is "Venta" (to Futmondo, no buyer)
                    is_cesion = sell_type == "Venta"
                    pairs.append({
                        "user": user_name,
                        "user_id": user_id,
                        "player": player,
                        "buy_price": buy_amt,
                        "sell_price": sell_amt,
                        "loss": loss,
                        "loss_pct": pct,
                        "buy_date": buy_date[:10] if buy_date else "?",
                        "sell_date": sell_date[:10] if sell_date else "?",
                        "buy_type": buy_type,
                        "sell_type": sell_type,
                        "is_cesion": is_cesion,
                    })
                    buy_idx += 1

    pairs.sort(key=lambda x: x["loss"], reverse=True)

    total = len(pairs)
    real_pairs = [p for p in pairs if not p["is_cesion"]]
    cesion_pairs = [p for p in pairs if p["is_cesion"]]
    print(f"\nTotal pares compra-venta: {total}")
    print(f"  Ventas reales (a otro usuario): {len(real_pairs)}")
    print(f"  Cesiones (a Futmondo): {len(cesion_pairs)}")

    # === REAL SALES ONLY (excluding cesiones) ===
    real_losses = [p for p in real_pairs if p["loss"] > 0]
    real_losses.sort(key=lambda x: x["loss"], reverse=True)

    print("\n" + "=" * 80)
    print("TOP 20 PEORES COMPRAS — VENTAS REALES (excluyendo cesiones)")
    print("=" * 80)
    for i, p in enumerate(real_losses[:20], 1):
        print(f"\n#{i} {p['player']}")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']}) [{p['buy_type']}]")
        print(f"   Venta:  {p['sell_price']:,.0f} ({p['sell_date']}) [{p['sell_type']}]")
        print(f"   PERDIDA: -{p['loss']:,.0f} ({p['loss_pct']:.1f}%)")

    # Top 20 by % loss, real sales only, min buy > 1M
    pct_real = [p for p in real_pairs if p["buy_price"] >= 1_000_000 and p["loss"] > 0]
    pct_real.sort(key=lambda x: x["loss_pct"], reverse=True)

    print("\n" + "=" * 80)
    print("TOP 20 PEORES COMPRAS POR % — VENTAS REALES (compras > 1M)")
    print("=" * 80)
    for i, p in enumerate(pct_real[:20], 1):
        print(f"\n#{i} {p['player']}")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']}) [{p['buy_type']}]")
        print(f"   Venta:  {p['sell_price']:,.0f} ({p['sell_date']}) [{p['sell_type']}]")
        print(f"   PERDIDA: -{p['loss']:,.0f} ({p['loss_pct']:.1f}%)")

    # === CESIONES SECTION (for reference) ===
    cesion_losses = [p for p in cesion_pairs if p["loss"] > 0]
    cesion_losses.sort(key=lambda x: x["loss"], reverse=True)

    print("\n" + "=" * 80)
    print("TOP 10 PEORES CESIONES (ventas a Futmondo — solo referencia)")
    print("=" * 80)
    for i, p in enumerate(cesion_losses[:10], 1):
        print(f"\n#{i} {p['player']}")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']})")
        print(f"   Cedido: {p['sell_price']:,.0f} ({p['sell_date']})")
        print(f"   PERDIDA: -{p['loss']:,.0f} ({p['loss_pct']:.1f}%)")

    # === BEST BUYS (real sales, biggest profit) ===
    real_profits = [p for p in real_pairs if p["loss"] < 0]
    real_profits.sort(key=lambda x: x["loss"])

    print("\n" + "=" * 80)
    print("TOP 10 MEJORES COMPRAS — VENTAS REALES (mayor ganancia)")
    print("=" * 80)
    for i, p in enumerate(real_profits[:10], 1):
        gain = abs(p["loss"])
        pct = (gain / p["buy_price"] * 100) if p["buy_price"] > 0 else 0
        print(f"\n#{i} {p['player']}")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']}) [{p['buy_type']}]")
        print(f"   Venta:  {p['sell_price']:,.0f} ({p['sell_date']}) [{p['sell_type']}]")
        print(f"   GANANCIA: +{gain:,.0f} (+{pct:.1f}%)")

    # === PER-USER SUMMARY (real sales only) ===
    print("\n" + "=" * 80)
    print("RESUMEN POR USUARIO — VENTAS REALES (sin cesiones)")
    print("=" * 80)
    user_stats = defaultdict(lambda: {"total_loss": 0, "total_gain": 0, "ops": 0, "cesiones": 0, "cesion_loss": 0, "worst": None})
    for p in pairs:
        uid = p["user_id"]
        if p["is_cesion"]:
            user_stats[uid]["cesiones"] += 1
            if p["loss"] > 0:
                user_stats[uid]["cesion_loss"] += p["loss"]
        else:
            user_stats[uid]["ops"] += 1
            if p["loss"] > 0:
                user_stats[uid]["total_loss"] += p["loss"]
            else:
                user_stats[uid]["total_gain"] += abs(p["loss"])
            if not p["is_cesion"] and (user_stats[uid]["worst"] is None or p["loss"] > user_stats[uid]["worst"]["loss"]):
                user_stats[uid]["worst"] = p

    for uid, stats in sorted(user_stats.items(), key=lambda x: x[1]["total_loss"], reverse=True):
        name = users.get(uid, {}).get("NameInGame", uid)
        net = stats["total_gain"] - stats["total_loss"]
        net_str = f"+{net:,.0f}" if net >= 0 else f"{net:,.0f}"
        print(f"\n{name}:")
        print(f"   Operaciones reales: {stats['ops']} | Cesiones: {stats['cesiones']}")
        print(f"   Pérdidas (ventas reales): -{stats['total_loss']:,.0f}")
        print(f"   Ganancias (ventas reales): +{stats['total_gain']:,.0f}")
        print(f"   Neto operaciones: {net_str}")
        if stats["cesion_loss"] > 0:
            print(f"   Pérdida por cesiones: -{stats['cesion_loss']:,.0f}")
        if stats["worst"] and stats["worst"]["loss"] > 0:
            w = stats["worst"]
            print(f"   Peor compra real: {w['player']} (-{w['loss']:,.0f})")


if __name__ == "__main__":
    run()
