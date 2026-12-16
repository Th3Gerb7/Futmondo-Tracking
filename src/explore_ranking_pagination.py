"""Explore more endpoints and parameters to get ALL players."""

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
    return resp


def try_endpoint(token, userid, label, path, query):
    print(f"\n--- {label} ---")
    print(f"    Path: {path}")
    print(f"    Query: {json.dumps(query)}")
    try:
        resp = raw_post(path, token, userid, query)
        print(f"    Status: {resp.status_code}")
        if resp.status_code != 200:
            print(f"    Body: {resp.text[:300]}")
            return None
        data = resp.json()
        answer = data.get("answer", {})
        if isinstance(answer, list):
            print(f"    Answer is list: {len(answer)} items")
            if answer:
                first = answer[0]
                print(f"    First item keys: {list(first.keys())[:15]}")
                if "name" in first:
                    print(f"    First: {first.get('name')} (id={str(first.get('id',''))[:12]})")
                if len(answer) > 1:
                    last = answer[-1]
                    if "name" in last:
                        print(f"    Last: {last.get('name')} (id={str(last.get('id',''))[:12]})")
            return answer
        elif isinstance(answer, dict):
            print(f"    Answer keys: {list(answer.keys())[:15]}")
            for k, v in answer.items():
                if isinstance(v, list):
                    print(f"      {k}: list[{len(v)}]")
                    if v and isinstance(v[0], dict):
                        print(f"        First item keys: {list(v[0].keys())[:15]}")
                        if "name" in v[0]:
                            print(f"        First: {v[0].get('name')}")
                elif isinstance(v, dict):
                    print(f"      {k}: dict keys={list(v.keys())[:10]}")
                else:
                    print(f"      {k}: {repr(v)[:100]}")
            return answer
        else:
            print(f"    Answer type: {type(answer)}, value: {repr(answer)[:200]}")
            return answer
    except Exception as e:
        print(f"    ERROR: {e}")
        return None


def run():
    print("=" * 80)
    print("EXPLORING MORE ENDPOINTS FOR ALL PLAYERS")
    print("=" * 80)

    token, userid = login()
    print(f"Logged in. Championship: {CHAMPIONSHIP_ID}")

    base_q = {"championshipId": CHAMPIONSHIP_ID}

    # 1. Try different ps (personalization?) values
    for ps_val in ["all", "general", "global", "laliga", "none", ""]:
        try_endpoint(token, userid, f"ranking ps={ps_val}",
                     "/1/player/ranking", {**base_q, "ps": ps_val})
        time.sleep(0.5)

    # 2. Try version 2 of player/ranking
    try_endpoint(token, userid, "v2 player/ranking",
                 "/2/player/ranking", base_q)
    time.sleep(0.5)

    # 3. Try player/list
    for v in ["/1/player/list", "/2/player/list", "/1/player/all"]:
        try_endpoint(token, userid, f"GET {v}", v, base_q)
        time.sleep(0.5)

    # 4. Try market endpoints
    for path in ["/1/market/list", "/1/market/free", "/1/market/players",
                 "/2/market/list", "/2/market/free", "/1/market/search",
                 "/1/freemarket/list", "/1/freemarket/players"]:
        try_endpoint(token, userid, f"Market: {path}", path, base_q)
        time.sleep(0.5)

    # 5. Try championship player endpoints
    for path in ["/1/championship/players", "/2/championship/players",
                 "/1/championship/roster", "/2/championship/roster"]:
        try_endpoint(token, userid, f"Championship: {path}", path, base_q)
        time.sleep(0.5)

    # 6. Try team-related for getting all players
    for path in ["/1/team/players", "/2/team/players"]:
        try_endpoint(token, userid, f"Team: {path}", path, base_q)
        time.sleep(0.5)

    # 7. Try player/search
    for path in ["/1/player/search", "/2/player/search"]:
        try_endpoint(token, userid, f"Search: {path}", path,
                     {**base_q, "text": ""})
        time.sleep(0.5)
        try_endpoint(token, userid, f"Search with 'a': {path}", path,
                     {**base_q, "text": "a"})
        time.sleep(0.5)

    # 8. Try player/filter
    for path in ["/1/player/filter", "/2/player/filter"]:
        try_endpoint(token, userid, f"Filter: {path}", path, base_q)
        time.sleep(0.5)

    # 9. Try locker/ranking (since pressroom is under locker)
    try_endpoint(token, userid, "locker/ranking",
                 "/1/locker/ranking", base_q)
    time.sleep(0.5)

    # 10. Try different ranking query param combos
    try_endpoint(token, userid, "ranking type=value",
                 "/1/player/ranking", {**base_q, "type": "value", "ps": "all"})
    time.sleep(0.5)

    # 11. Try team endpoints to get all LaLiga players by real team
    laliga_teams = ["Barcelona", "Real Madrid", "Atlético de Madrid"]
    for team_name in laliga_teams:
        try_endpoint(token, userid, f"ranking team={team_name}",
                     "/1/player/ranking", {**base_q, "team": team_name})
        time.sleep(0.5)

    # 12. Try teamId filter with ranking
    try_endpoint(token, userid, "ranking teamId test",
                 "/1/player/ranking", {**base_q, "teamId": "barcelona"})
    time.sleep(0.5)

    # 13. Try /1/player with no sub-path
    try_endpoint(token, userid, "player base", "/1/player", base_q)
    time.sleep(0.5)

    # 14. Try transfer/market
    for path in ["/1/transfer/list", "/1/transfer/market",
                 "/2/transfer/list", "/1/transfers"]:
        try_endpoint(token, userid, f"Transfer: {path}", path, base_q)
        time.sleep(0.5)

    # 15. Try getting all players via championship/freemarket
    for path in ["/1/championship/freemarket", "/2/championship/freemarket",
                 "/1/championship/market", "/2/championship/market"]:
        try_endpoint(token, userid, f"Champ market: {path}", path, base_q)
        time.sleep(0.5)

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
