"""
Identificar nombres antiguos de usuarios y insertar eventos faltantes.
"""
import os
import sys
import unicodedata
from datetime import datetime
from supabase import create_client

def _normalize(s):
    return unicodedata.normalize("NFKD", s).casefold().strip()

def get_sb():
    url = os.environ.get("SUPABASE_URL")
    key = os.environ.get("SUPABASE_KEY")
    if not url or not key:
        print("ERROR: SUPABASE_URL y SUPABASE_KEY requeridos")
        sys.exit(1)
    return create_client(url, key)

# Event IDs that are "EN BD" but had unmatched names
# From Nov 9: Celta de Virgo, Manoli, Conde Lucanor
# From Dec 7: @elxokas, Manoli, Gorritos Tinerfeños
UNMATCHED_IN_DB = [
    "6af187a2863d85c249511984",  # Celta de Virgo
    "6af187a2863d85c249511980",  # Manoli, nos ha tocao el Gordon
    "6af187a2863d85c24951197f",  # Conde Lucanor
    "6b17365c5bef4d0a21688ee4",  # @elxokas
    "6b17365c5bef4d0a21688ee1",  # Manoli Dec7
    "6b17365c5bef4d0a21688ede",  # Gorritos Tinerfeños
]

# Missing events to insert
MISSING_EVENTS = [
    {"id": "6af187a2863d85c249511983", "name": "Galilea Galilei 🔭",
     "date": "2026-11-09", "amount": 9000000},
    {"id": "6af187a2863d85c249511981", "name": "Juani, nos ha tocao el Requena",
     "date": "2026-11-09", "amount": 9000000},
    {"id": "6b17365c5bef4d0a21688ee0", "name": "Voto a S.UMAR 🗳️",
     "date": "2026-12-07", "amount": 9000000},
]

RAT_POV_ID = "5751f75a476eb299232a7a8f"
VA_POR_TI_PUNCH_ID = "5a60ebbc7f21925d0b1b70d6"

def run():
    sb = get_sb()

    users = sb.table("LeagueUsers").select("*").execute().data or []
    user_map = {u["IDUser"]: u.get("NameInGame", "?") for u in users}

    # 1. Check what user IDs the existing unmatched events have
    print("=== VERIFICANDO EVENTOS EXISTENTES CON NOMBRES ANTIGUOS ===")
    name_to_userid = {}
    for eid in UNMATCHED_IN_DB:
        result = sb.table("MoneyEvents").select("IDEvent, IDUser, Amount, EventDate").eq("IDEvent", eid).execute().data
        if result:
            r = result[0]
            uid = r["IDUser"]
            current_name = user_map.get(uid, "DESCONOCIDO")
            print(f"  {eid} → IDUser: {uid} ({current_name}), Amount: {r['Amount']}, Date: {r['EventDate'][:10]}")

    # 2. Query which user IDs already have events on Nov 9
    print("\n=== USUARIOS CON REPARTO EL 9/11 ===")
    nov9_events = sb.table("MoneyEvents").select("IDUser, Amount") \
        .gte("EventDate", "2026-11-09T00:00:00") \
        .lt("EventDate", "2026-11-10T00:00:00") \
        .gt("Amount", 0).execute().data or []

    nov9_users = {e["IDUser"] for e in nov9_events}
    all_users = {u["IDUser"] for u in users}
    missing_nov9 = all_users - nov9_users

    print(f"  Tienen reparto: {len(nov9_users)}")
    for uid in sorted(nov9_users):
        print(f"    {uid} ({user_map.get(uid, '?')})")
    print(f"  Faltan: {len(missing_nov9)}")
    for uid in sorted(missing_nov9):
        print(f"    {uid} ({user_map.get(uid, '?')})")

    # 3. Same for Dec 7
    print("\n=== USUARIOS CON REPARTO EL 7/12 ===")
    dec7_events = sb.table("MoneyEvents").select("IDUser, Amount") \
        .gte("EventDate", "2026-12-07T00:00:00") \
        .lt("EventDate", "2026-12-08T00:00:00") \
        .gt("Amount", 0).execute().data or []

    dec7_users = {e["IDUser"] for e in dec7_events}
    missing_dec7 = all_users - dec7_users

    print(f"  Tienen reparto: {len(dec7_users)}")
    for uid in sorted(dec7_users):
        print(f"    {uid} ({user_map.get(uid, '?')})")
    print(f"  Faltan: {len(missing_dec7)}")
    for uid in sorted(missing_dec7):
        print(f"    {uid} ({user_map.get(uid, '?')})")

    # 4. Insert missing events
    # "Voto a S.UMAR" = rat pov (confirmed by user)
    # Nov 9 missing: rat pov + VA POR TI PUNCH
    # Need to assign "Galilea Galilei" and "Juani" to these two

    print("\n=== INSERTANDO EVENTOS FALTANTES ===")
    now = datetime.utcnow().isoformat()

    # Check which are already in DB
    existing = sb.table("MoneyEvents").select("IDEvent").execute().data or []
    existing_ids = {r["IDEvent"] for r in existing}

    rows = []

    # Dec 7: "Voto a S.UMAR" = rat pov
    voto = MISSING_EVENTS[2]
    if voto["id"] not in existing_ids:
        rows.append({
            "IDEvent": voto["id"],
            "EventDate": "2026-12-07T09:00:00Z",
            "IDUser": RAT_POV_ID,
            "Amount": voto["amount"],
            "EventType": "customize",
            "Description": f"Reparto recuperado - nombre antiguo: {voto['name']}",
            "UpdatedAt": now,
        })
        print(f"  ✓ Voto a S.UMAR → rat pov: +{voto['amount']:,}")

    # Nov 9: assign based on who's missing
    # Both rat pov and VA POR TI PUNCH are missing on Nov 9
    nov9_missing_list = sorted(missing_nov9)
    nov9_names = [MISSING_EVENTS[0], MISSING_EVENTS[1]]

    for me in nov9_names:
        if me["id"] in existing_ids:
            print(f"  SKIP {me['name']} (ya existe)")
            continue

        # Determine user ID based on which are missing
        if RAT_POV_ID in missing_nov9:
            uid = RAT_POV_ID
            missing_nov9.discard(RAT_POV_ID)
        elif VA_POR_TI_PUNCH_ID in missing_nov9:
            uid = VA_POR_TI_PUNCH_ID
            missing_nov9.discard(VA_POR_TI_PUNCH_ID)
        else:
            print(f"  ERROR: no hay usuario faltante para {me['name']}")
            continue

        rows.append({
            "IDEvent": me["id"],
            "EventDate": "2026-11-09T09:00:00Z",
            "IDUser": uid,
            "Amount": me["amount"],
            "EventType": "customize",
            "Description": f"Reparto recuperado - nombre antiguo: {me['name']}",
            "UpdatedAt": now,
        })
        print(f"  ✓ {me['name']} → {user_map.get(uid, uid)}: +{me['amount']:,}")

    if rows:
        sb.table("MoneyEvents").insert(rows).execute()
        print(f"\n✓ {len(rows)} eventos insertados")
    else:
        print("\nNo hay eventos nuevos para insertar")

    # 5. Summary of all names that need HISTORICAL_NAMES
    print("\n=== NOMBRES ANTIGUOS DETECTADOS ===")
    print("Estos nombres deben añadirse a HISTORICAL_NAMES en sync_money_events.py:")
    print(f"  'Voto a S.UMAR 🗳️' → rat pov ({RAT_POV_ID})")
    print(f"  'Galilea Galilei 🔭' → rat pov o VA POR TI PUNCH")
    print(f"  'Juani, nos ha tocao el Requena' → rat pov o VA POR TI PUNCH")
    print(f"  '@elxokas' → ?")
    print(f"  'Gorritos Tinerfeños 🪖' → ?")
    print(f"  'Celta de Virgo 🫦 🍆🤪' → ?")
    print(f"  'Manoli, nos ha tocao el Gordon' → ?")
    print(f"  'Conde Lucanor⭐⭐⭐⭐' → ?")


if __name__ == "__main__":
    run()
