"""
Verificar repartos de dinero semanales en MoneyEvents.
"""
import os
import sys
from collections import defaultdict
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

    users = sb.table("LeagueUsers").select("*").execute().data or []
    user_map = {u["IDUser"]: u.get("NameInGame", "?") for u in users}

    # Get ALL MoneyEvents, ordered by date
    events = sb.table("MoneyEvents").select("*").order("EventDate").execute().data or []
    print(f"Total MoneyEvents en BD: {len(events)}\n")

    # Group by date (day) and show summary
    by_date = defaultdict(list)
    for e in events:
        date = (e.get("EventDate") or "")[:10]
        by_date[date].append(e)

    print("=== REPARTOS POR FECHA ===")
    for date in sorted(by_date.keys()):
        evts = by_date[date]
        # Separate positive (repartos) from negative (sanciones)
        positives = [e for e in evts if float(e.get("Amount", 0)) > 0]
        negatives = [e for e in evts if float(e.get("Amount", 0)) < 0]

        if positives:
            amounts = [float(e["Amount"]) for e in positives]
            users_list = [user_map.get(e.get("IDUser"), "?") for e in positives]
            print(f"\n  {date}: {len(positives)} repartos positivos")
            if len(set(amounts)) == 1:
                print(f"    Importe uniforme: +{amounts[0]:,.0f} × {len(positives)} equipos")
                print(f"    Total: +{sum(amounts):,.0f}")
            else:
                for e in positives:
                    name = user_map.get(e.get("IDUser"), "?")
                    print(f"    {name}: +{float(e['Amount']):,.0f}")

            # Check which teams received
            received = set(e.get("IDUser") for e in positives)
            all_users = set(u["IDUser"] for u in users)
            missing = all_users - received
            if missing:
                print(f"    ⚠ FALTA reparto para: {', '.join(user_map.get(uid, uid) for uid in missing)}")
            else:
                print(f"    ✓ Todos los {len(all_users)} equipos recibieron")

        if negatives:
            total_neg = sum(float(e["Amount"]) for e in negatives)
            print(f"\n  {date}: {len(negatives)} sanciones")
            print(f"    Total sanciones: {total_neg:,.0f}")
            for e in negatives:
                name = user_map.get(e.get("IDUser"), "?")
                print(f"    {name}: {float(e['Amount']):,.0f}")

    # Summary: last 4 weeks of positive repartos
    print("\n\n=== RESUMEN REPARTOS RECIENTES (últimas semanas) ===")
    recent_positives = defaultdict(list)
    for e in events:
        if float(e.get("Amount", 0)) > 0:
            date = (e.get("EventDate") or "")[:10]
            if date >= "2026-11-01":
                recent_positives[date].append(e)

    for date in sorted(recent_positives.keys()):
        evts = recent_positives[date]
        amounts = [float(e["Amount"]) for e in evts]
        if len(set(amounts)) == 1:
            print(f"  {date}: +{amounts[0]:,.0f} × {len(evts)} equipos = {sum(amounts):,.0f}")
        else:
            print(f"  {date}: {len(evts)} eventos, total +{sum(amounts):,.0f}")


if __name__ == "__main__":
    run()
