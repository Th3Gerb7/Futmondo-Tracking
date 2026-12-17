"""
Diagnóstico: Peores compras de la liga.
Cruza compras y ventas del mismo jugador por el mismo usuario
para encontrar las mayores pérdidas.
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

    # Build per-user buy and sell records for each player
    # buys[user][player] = [(date, abs_amount, tx_id), ...]
    # sells[user][player] = [(date, amount, tx_id), ...]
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

        # A buy: user is IDPurchaseUser, amount is PurchaseAmount (negative)
        if buy_user and buy_user in users and purchase_amt < 0:
            buys[buy_user][player].append((date, abs(purchase_amt), tx_id))

        # A sell: user is IDSalesUser, amount is SalesAmount (positive)
        if sell_user and sell_user in users and sales_amt > 0:
            sells[sell_user][player].append((date, sales_amt, tx_id))

    # Match buy-sell pairs chronologically
    pairs = []
    for user_id in set(list(buys.keys()) + list(sells.keys())):
        for player in buys[user_id]:
            if player not in sells[user_id]:
                continue
            # Sort by date
            user_buys = sorted(buys[user_id][player], key=lambda x: x[0])
            user_sells = sorted(sells[user_id][player], key=lambda x: x[0])

            # Match: each sell matches the earliest unmatched buy before it
            buy_idx = 0
            for sell_date, sell_amt, sell_tx in user_sells:
                # Find next buy that happened before this sell
                while buy_idx < len(user_buys) and user_buys[buy_idx][0] > sell_date:
                    buy_idx += 1
                if buy_idx < len(user_buys) and user_buys[buy_idx][0] <= sell_date:
                    buy_date, buy_amt, buy_tx = user_buys[buy_idx]
                    loss = buy_amt - sell_amt
                    pct = (loss / buy_amt * 100) if buy_amt > 0 else 0
                    user_name = users.get(user_id, {}).get("NameInGame", user_id)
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
                    })
                    buy_idx += 1

    # Sort by loss descending (biggest loss first)
    pairs.sort(key=lambda x: x["loss"], reverse=True)

    print(f"\nTotal pares compra-venta encontrados: {len(pairs)}")

    # Top 20 worst buys
    print("\n" + "=" * 80)
    print("TOP 20 PEORES COMPRAS (mayor pérdida absoluta)")
    print("=" * 80)
    for i, p in enumerate(pairs[:20], 1):
        print(f"\n#{i} {p['player']}")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']})")
        print(f"   Venta:  {p['sell_price']:,.0f} ({p['sell_date']})")
        print(f"   PERDIDA: -{p['loss']:,.0f} ({p['loss_pct']:.1f}%)")

    # Top 20 by percentage loss (min buy > 1M to avoid noise)
    pct_pairs = [p for p in pairs if p["buy_price"] >= 1_000_000 and p["loss"] > 0]
    pct_pairs.sort(key=lambda x: x["loss_pct"], reverse=True)

    print("\n" + "=" * 80)
    print("TOP 20 PEORES COMPRAS (mayor % de pérdida, compras > 1M)")
    print("=" * 80)
    for i, p in enumerate(pct_pairs[:20], 1):
        print(f"\n#{i} {p['player']}")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']})")
        print(f"   Venta:  {p['sell_price']:,.0f} ({p['sell_date']})")
        print(f"   PERDIDA: -{p['loss']:,.0f} ({p['loss_pct']:.1f}%)")

    # Top 10 best buys (biggest profit)
    profits = [p for p in pairs if p["loss"] < 0]
    profits.sort(key=lambda x: x["loss"])  # most negative = biggest profit
    print("\n" + "=" * 80)
    print("TOP 10 MEJORES COMPRAS (mayor ganancia)")
    print("=" * 80)
    for i, p in enumerate(profits[:10], 1):
        gain = abs(p["loss"])
        pct = (gain / p["buy_price"] * 100) if p["buy_price"] > 0 else 0
        print(f"\n#{i} {p['player']}")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']})")
        print(f"   Venta:  {p['sell_price']:,.0f} ({p['sell_date']})")
        print(f"   GANANCIA: +{gain:,.0f} (+{pct:.1f}%)")

    # Per-user summary
    print("\n" + "=" * 80)
    print("RESUMEN POR USUARIO")
    print("=" * 80)
    user_stats = defaultdict(lambda: {"total_loss": 0, "total_gain": 0, "ops": 0, "worst": None})
    for p in pairs:
        uid = p["user_id"]
        user_stats[uid]["ops"] += 1
        if p["loss"] > 0:
            user_stats[uid]["total_loss"] += p["loss"]
        else:
            user_stats[uid]["total_gain"] += abs(p["loss"])
        if user_stats[uid]["worst"] is None or p["loss"] > user_stats[uid]["worst"]["loss"]:
            user_stats[uid]["worst"] = p

    for uid, stats in sorted(user_stats.items(), key=lambda x: x[1]["total_loss"], reverse=True):
        name = users.get(uid, {}).get("NameInGame", uid)
        net = stats["total_gain"] - stats["total_loss"]
        net_str = f"+{net:,.0f}" if net >= 0 else f"{net:,.0f}"
        print(f"\n{name}: {stats['ops']} operaciones cerradas")
        print(f"   Pérdidas totales: -{stats['total_loss']:,.0f}")
        print(f"   Ganancias totales: +{stats['total_gain']:,.0f}")
        print(f"   Neto: {net_str}")
        if stats["worst"] and stats["worst"]["loss"] > 0:
            w = stats["worst"]
            print(f"   Peor compra: {w['player']} (-{w['loss']:,.0f})")


if __name__ == "__main__":
    run()
