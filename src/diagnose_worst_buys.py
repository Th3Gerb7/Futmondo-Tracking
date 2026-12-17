"""
Diagnóstico: Peores compras de la liga.
Cruza compras y ventas del mismo jugador por el mismo usuario.
Usa loanType de la API para distinguir cesiones de compra-ventas reales.
"""
from src.supabase_client import get_client
from src.futmondo_api import login, get_pressroom, get_teams
from src.config import CHAMPIONSHIP_ID
from collections import defaultdict


def run():
    sb = get_client()

    # Login and fetch raw API data (has loanType field)
    print("=== LOGIN ===")
    token, userid = login()
    print("Login OK")

    print("\n=== FETCHING TEAMS ===")
    teams = get_teams(token, userid)
    # Build teamid -> userid mapping
    teamid_to_userid = {t["_id"]: t["userid"] for t in teams if t.get("_id") and t.get("userid")}
    print(f"Equipos: {len(teams)}")

    print("\n=== FETCHING PRESSROOM (API raw, 5 pasadas) ===")
    raw_news = get_pressroom(token, userid, passes=5)
    print(f"Total transacciones raw: {len(raw_news)}")

    # Fetch LeagueUsers for names
    users_resp = sb.table("LeagueUsers").select("IDUser, NameInGame").execute()
    users = {u["IDUser"]: u for u in users_resp.data}
    print(f"Total usuarios: {len(users)}")

    # Classify raw transactions
    cesiones = 0
    normales = 0
    loan_types = defaultdict(int)
    for item in raw_news:
        lt = item.get("loanType")
        if lt:
            loan_types[lt] += 1
            cesiones += 1
        else:
            normales += 1

    print(f"\nClasificación por loanType:")
    print(f"  Sin loanType (normales): {normales}")
    for lt, c in loan_types.items():
        print(f"  loanType={lt}: {c}")

    # Build cesión IDs set
    cesion_ids = {item["_id"] for item in raw_news if item.get("loanType")}

    # Build user lookup from name (fallback)
    import unicodedata
    def normalize(name):
        if not name: return ""
        nfkd = unicodedata.normalize("NFKD", name)
        return "".join(c for c in nfkd if not unicodedata.combining(c)).lower().strip()

    name_lookup = {normalize(u["NameInGame"]): u["IDUser"] for u in users.values() if u.get("NameInGame")}

    # Build buy/sell records from raw API data
    buys = defaultdict(lambda: defaultdict(list))
    sells = defaultdict(lambda: defaultdict(list))

    for item in raw_news:
        tx_id = item.get("_id", "")
        player = item.get("_player", {}).get("name", "")
        if not player or not tx_id:
            continue

        buyer_obj = item.get("_buyer", {})
        seller_obj = item.get("_seller", {})
        price = item.get("price", 0)
        date = item.get("created", "")
        is_cesion = tx_id in cesion_ids

        # Resolve buyer userid
        buyer_id = teamid_to_userid.get(buyer_obj.get("_id", ""))
        if not buyer_id:
            buyer_id = name_lookup.get(normalize(buyer_obj.get("name")))

        # Resolve seller userid
        seller_id = teamid_to_userid.get(seller_obj.get("_id", ""))
        if not seller_id:
            seller_id = name_lookup.get(normalize(seller_obj.get("name")))

        if buyer_id and buyer_id in users:
            buys[buyer_id][player].append((date, price, tx_id, is_cesion))

        if seller_id and seller_id in users:
            sells[seller_id][player].append((date, price, tx_id, is_cesion))

    # Match buy-sell pairs chronologically
    pairs = []
    for user_id in set(list(buys.keys()) + list(sells.keys())):
        for player in buys[user_id]:
            if player not in sells[user_id]:
                continue
            user_buys = sorted(buys[user_id][player], key=lambda x: x[0])
            user_sells = sorted(sells[user_id][player], key=lambda x: x[0])

            buy_idx = 0
            for sell_date, sell_price, sell_tx, sell_cesion in user_sells:
                while buy_idx < len(user_buys) and user_buys[buy_idx][0] > sell_date:
                    buy_idx += 1
                if buy_idx < len(user_buys) and user_buys[buy_idx][0] <= sell_date:
                    buy_date, buy_price, buy_tx, buy_cesion = user_buys[buy_idx]
                    loss = buy_price - sell_price
                    pct = (loss / buy_price * 100) if buy_price > 0 else 0
                    user_name = users.get(user_id, {}).get("NameInGame", user_id)
                    pairs.append({
                        "user": user_name,
                        "user_id": user_id,
                        "player": player,
                        "buy_price": buy_price,
                        "sell_price": sell_price,
                        "loss": loss,
                        "loss_pct": pct,
                        "buy_date": buy_date[:10] if buy_date else "?",
                        "sell_date": sell_date[:10] if sell_date else "?",
                        "buy_cesion": buy_cesion,
                        "sell_cesion": sell_cesion,
                        "is_cesion": buy_cesion or sell_cesion,
                    })
                    buy_idx += 1

    pairs.sort(key=lambda x: x["loss"], reverse=True)

    real = [p for p in pairs if not p["is_cesion"]]
    cesion_list = [p for p in pairs if p["is_cesion"]]
    print(f"\nTotal pares compra-venta: {len(pairs)}")
    print(f"  Operaciones normales: {len(real)}")
    print(f"  Con cesión involucrada: {len(cesion_list)}")

    # === TOP WORST REAL BUYS ===
    real_losses = [p for p in real if p["loss"] > 0]
    real_losses.sort(key=lambda x: x["loss"], reverse=True)

    print("\n" + "=" * 80)
    print("TOP 20 PEORES COMPRAS (sin cesiones, loanType)")
    print("=" * 80)
    for i, p in enumerate(real_losses[:20], 1):
        print(f"\n#{i} {p['player']}")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']})")
        print(f"   Venta:  {p['sell_price']:,.0f} ({p['sell_date']})")
        print(f"   PERDIDA: -{p['loss']:,.0f} ({p['loss_pct']:.1f}%)")

    # === TOP WORST BY PERCENTAGE ===
    pct_real = [p for p in real if p["buy_price"] >= 5_000_000 and p["loss"] > 0]
    pct_real.sort(key=lambda x: x["loss_pct"], reverse=True)

    print("\n" + "=" * 80)
    print("TOP 20 PEORES COMPRAS POR % (sin cesiones, compras > 5M)")
    print("=" * 80)
    for i, p in enumerate(pct_real[:20], 1):
        print(f"\n#{i} {p['player']}")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']})")
        print(f"   Venta:  {p['sell_price']:,.0f} ({p['sell_date']})")
        print(f"   PERDIDA: -{p['loss']:,.0f} ({p['loss_pct']:.1f}%)")

    # === CESIONES (reference) ===
    ces_losses = [p for p in cesion_list if p["loss"] > 0]
    ces_losses.sort(key=lambda x: x["loss"], reverse=True)

    print("\n" + "=" * 80)
    print("TOP 10 PEORES CESIONES (loanType=start)")
    print("=" * 80)
    for i, p in enumerate(ces_losses[:10], 1):
        label = "Cesion-compra" if p["buy_cesion"] else "Cesion-venta"
        print(f"\n#{i} {p['player']} [{label}]")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']})")
        print(f"   Venta:  {p['sell_price']:,.0f} ({p['sell_date']})")
        print(f"   PERDIDA: -{p['loss']:,.0f} ({p['loss_pct']:.1f}%)")

    # === BEST BUYS ===
    real_profits = [p for p in real if p["loss"] < 0]
    real_profits.sort(key=lambda x: x["loss"])

    print("\n" + "=" * 80)
    print("TOP 10 MEJORES COMPRAS (sin cesiones)")
    print("=" * 80)
    for i, p in enumerate(real_profits[:10], 1):
        gain = abs(p["loss"])
        pct = (gain / p["buy_price"] * 100) if p["buy_price"] > 0 else 0
        print(f"\n#{i} {p['player']}")
        print(f"   Usuario: {p['user']}")
        print(f"   Compra: {p['buy_price']:,.0f} ({p['buy_date']})")
        print(f"   Venta:  {p['sell_price']:,.0f} ({p['sell_date']})")
        print(f"   GANANCIA: +{gain:,.0f} (+{pct:.1f}%)")

    # === PER-USER SUMMARY ===
    print("\n" + "=" * 80)
    print("RESUMEN POR USUARIO (sin cesiones)")
    print("=" * 80)
    user_stats = defaultdict(lambda: {"loss": 0, "gain": 0, "ops": 0, "ces": 0, "ces_loss": 0, "worst": None})
    for p in pairs:
        uid = p["user_id"]
        if p["is_cesion"]:
            user_stats[uid]["ces"] += 1
            if p["loss"] > 0:
                user_stats[uid]["ces_loss"] += p["loss"]
        else:
            user_stats[uid]["ops"] += 1
            if p["loss"] > 0:
                user_stats[uid]["loss"] += p["loss"]
            else:
                user_stats[uid]["gain"] += abs(p["loss"])
            if not p["is_cesion"] and (user_stats[uid]["worst"] is None or p["loss"] > user_stats[uid]["worst"]["loss"]):
                user_stats[uid]["worst"] = p

    for uid, s in sorted(user_stats.items(), key=lambda x: x[1]["loss"], reverse=True):
        name = users.get(uid, {}).get("NameInGame", uid)
        net = s["gain"] - s["loss"]
        net_str = f"+{net:,.0f}" if net >= 0 else f"{net:,.0f}"
        print(f"\n{name}:")
        print(f"   Ops reales: {s['ops']} | Cesiones: {s['ces']}")
        print(f"   Pérdidas reales: -{s['loss']:,.0f}")
        print(f"   Ganancias reales: +{s['gain']:,.0f}")
        print(f"   Neto: {net_str}")
        if s["ces_loss"] > 0:
            print(f"   Pérdida cesiones: -{s['ces_loss']:,.0f}")
        if s["worst"] and s["worst"]["loss"] > 0:
            w = s["worst"]
            print(f"   Peor compra real: {w['player']} (-{w['loss']:,.0f})")


if __name__ == "__main__":
    run()
