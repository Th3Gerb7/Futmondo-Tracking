"""Explore pagination parameters for /1/player/ranking endpoint."""

import sys
import json
import time
from src.futmondo_api import login, _get_session, BASE_URL
from src.config import CHAMPIONSHIP_ID


def raw_post(path, token, userid, query):
    body = {
        "header": {"token": token, "userid": userid},
        "query": query,
        "answer": {},
    }
    resp = _get_session().post(f"{BASE_URL}{path}", json=body, timeout=60)
    resp.raise_for_status()
    return resp.json()


def try_ranking(token, userid, label, extra_query):
    query = {"championshipId": CHAMPIONSHIP_ID, **extra_query}
    print(f"\n--- {label} ---")
    print(f"    Query: {json.dumps(extra_query)}")
    try:
        full = raw_post("/1/player/ranking", token, userid, query)
        answer = full.get("answer", {})
        players = answer.get("players", [])
        print(f"    Players returned: {len(players)}")
        # Show answer keys
        answer_keys = [k for k in answer.keys() if k != "players"]
        if answer_keys:
            print(f"    Answer keys (non-players): {answer_keys}")
            for k in answer_keys:
                v = answer[k]
                if isinstance(v, (str, int, float, bool)):
                    print(f"      {k}: {v}")
                elif isinstance(v, list) and len(v) <= 3:
                    print(f"      {k}: {v}")
                elif isinstance(v, list):
                    print(f"      {k}: list[{len(v)}]")
                elif isinstance(v, dict):
                    print(f"      {k}: dict keys={list(v.keys())[:10]}")
        if players:
            first = players[0]
            last = players[-1]
            print(f"    First: {first.get('name', '?')} (pts={first.get('points', 0)}, id={first.get('id', '?')[:12]})")
            print(f"    Last:  {last.get('name', '?')} (pts={last.get('points', 0)}, id={last.get('id', '?')[:12]})")
        return players
    except Exception as e:
        print(f"    ERROR: {e}")
        return []


def run():
    print("=" * 80)
    print("EXPLORING /1/player/ranking PAGINATION")
    print("=" * 80)

    token, userid = login()
    print(f"Logged in. Championship: {CHAMPIONSHIP_ID}")

    # 1. Baseline - no extra params
    p1 = try_ranking(token, userid, "BASELINE (no extra params)", {})
    time.sleep(1)

    # 2. Try limit parameter
    for limit in [50, 100, 500]:
        try_ranking(token, userid, f"limit={limit}", {"limit": limit})
        time.sleep(1)

    # 3. Try count parameter
    try_ranking(token, userid, "count=100", {"count": 100})
    time.sleep(1)

    # 4. Try page parameter
    try_ranking(token, userid, "page=1", {"page": 1})
    time.sleep(0.5)
    try_ranking(token, userid, "page=2", {"page": 2})
    time.sleep(1)

    # 5. Try from cursor (like pressroom)
    if p1:
        last_id = p1[-1].get("id", "")
        try_ranking(token, userid, f"from={last_id[:12]}...", {"from": last_id})
        time.sleep(1)

    # 6. Try offset
    try_ranking(token, userid, "offset=0, limit=100", {"offset": 0, "limit": 100})
    time.sleep(1)

    # 7. Try different type values
    for t in ["points", "value", "average", "all"]:
        try_ranking(token, userid, f"type={t}", {"type": t})
        time.sleep(1)

    # 8. Try role filter
    for role in ["portero", "defensa", "centrocampista", "delantero"]:
        try_ranking(token, userid, f"role={role}", {"role": role})
        time.sleep(1)

    # 9. Try role2 filter
    for role in ["por", "def", "cen", "del"]:
        try_ranking(token, userid, f"role2={role}", {"role2": role})
        time.sleep(0.5)

    # 10. Try size parameter
    try_ranking(token, userid, "size=100", {"size": 100})
    time.sleep(0.5)

    # 11. Try per_page
    try_ranking(token, userid, "per_page=100", {"per_page": 100})
    time.sleep(0.5)

    # 12. Try pageSize
    try_ranking(token, userid, "pageSize=100", {"pageSize": 100})
    time.sleep(0.5)

    # 13. Try total / all flag
    try_ranking(token, userid, "all=true", {"all": True})
    time.sleep(0.5)

    # 14. Try different sort
    try_ranking(token, userid, "sort=value", {"sort": "value"})
    time.sleep(0.5)

    # 15. Try skip + limit
    try_ranking(token, userid, "skip=0, limit=100", {"skip": 0, "limit": 100})
    time.sleep(0.5)

    # 16. Try position + limit combos to see if limit works with filter
    try_ranking(token, userid, "role=portero, limit=100", {"role": "portero", "limit": 100})
    time.sleep(0.5)

    # 17. Full response dump for baseline
    print("\n--- FULL RAW RESPONSE (baseline, top-level keys) ---")
    full = raw_post("/1/player/ranking", token, userid, {"championshipId": CHAMPIONSHIP_ID})
    for k, v in full.items():
        if k == "answer":
            print(f"  answer keys: {list(v.keys())}")
        elif isinstance(v, dict):
            print(f"  {k}: dict keys={list(v.keys())[:10]}")
        else:
            print(f"  {k}: {repr(v)[:100]}")

    print("\n=== EXPLORATION COMPLETE ===")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Exception as e:
        print(f"\nERROR: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
