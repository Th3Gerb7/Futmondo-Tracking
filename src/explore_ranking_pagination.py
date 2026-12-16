"""Explore player data to find 'propietario' field and free market players."""

import sys
import json
import time
from src.futmondo_api import login, get_teams, get_roster, _get_session, BASE_URL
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
    try:
        resp = raw_post(path, token, userid, query)
        if resp.status_code != 200:
            print(f"    Status: {resp.status_code} - {resp.text[:200]}")
            return None
        data = resp.json()
        answer = data.get("answer", {})
        if isinstance(answer, list):
            print(f"    Answer is list: {len(answer)} items")
            if answer and isinstance(answer[0], dict):
                print(f"    Keys: {sorted(answer[0].keys())}")
            return answer
        elif isinstance(answer, dict):
            for k, v in answer.items():
                if isinstance(v, list):
                    print(f"    {k}: list[{len(v)}]")
                    if v and isinstance(v[0], dict):
                        print(f"      Keys: {sorted(v[0].keys())}")
                elif isinstance(v, dict):
                    print(f"    {k}: dict keys={sorted(v.keys())[:15]}")
                else:
                    print(f"    {k}: {repr(v)[:100]}")
            return answer
    except Exception as e:
        print(f"    ERROR: {e}")
    return None


def run():
    print("=" * 80)
    print("FINDING 'PROPIETARIO' FIELD IN PLAYER DATA")
    print("=" * 80)

    token, userid = login()
    base_q = {"championshipId": CHAMPIONSHIP_ID}

    # 1. DUMP ALL FIELDS from ranking endpoint (first player)
    print("\n=== STEP 1: Full player dump from /1/player/ranking ===")
    resp = raw_post("/1/player/ranking", token, userid, base_q)
    ranking_data = resp.json()
    players = ranking_data.get("answer", {}).get("players", [])
    if players:
        print(f"\nFull first player dump:")
        print(json.dumps(players[0], indent=2, ensure_ascii=False))
        print(f"\nAll keys: {sorted(players[0].keys())}")
    time.sleep(1)

    # 2. DUMP ALL FIELDS from /2/player/matches (detailed player)
    print("\n=== STEP 2: Full player dump from /2/player/matches ===")
    if players:
        pid = players[0].get("id", "")
        resp2 = raw_post("/2/player/matches", token, userid,
                         {**base_q, "playerId": pid})
        if resp2.status_code == 200:
            match_data = resp2.json().get("answer", {})
            for k, v in sorted(match_data.items()):
                if k == "matches":
                    print(f"  matches: list[{len(v)}]")
                elif isinstance(v, dict):
                    print(f"  {k}: {json.dumps(v, ensure_ascii=False)[:300]}")
                elif isinstance(v, list):
                    print(f"  {k}: list[{len(v)}] first={v[0] if v else 'empty'}")
                else:
                    print(f"  {k}: {v}")
    time.sleep(1)

    # 3. DUMP roster player to check for owner field
    print("\n=== STEP 3: Full roster player dump ===")
    teams = get_teams(token, userid)
    if teams:
        team = teams[0]
        team_id = team.get("teamid") or team.get("_id")
        roster = get_roster(token, userid, team_id)
        if roster:
            print(f"\nFirst roster player (team {team.get('teamname', '?')}):")
            print(json.dumps(roster[0], indent=2, ensure_ascii=False))
            print(f"\nAll keys: {sorted(roster[0].keys())}")
    time.sleep(1)

    # 4. Try endpoints that might list all players with ownership
    print("\n=== STEP 4: Search for endpoints with ownership data ===")

    endpoints_to_try = [
        ("/1/player/search", {**base_q, "text": ""}),
        ("/1/player/search", {**base_q, "text": "a"}),
        ("/2/player/search", {**base_q, "text": ""}),
        ("/1/player/filter", base_q),
        ("/1/player/filter", {**base_q, "role": "portero"}),
        ("/1/championship/players", base_q),
        ("/2/championship/players", base_q),
        ("/1/freemarket/list", base_q),
        ("/1/freemarket/players", base_q),
        ("/1/market/list", base_q),
        ("/1/market/free", base_q),
        ("/1/market/players", base_q),
        ("/1/championship/freemarket", base_q),
        ("/2/championship/freemarket", base_q),
        ("/1/championship/market", base_q),
        ("/2/championship/market", base_q),
        ("/1/transfer/list", base_q),
        ("/2/transfer/list", base_q),
        ("/2/player/ranking", base_q),
        ("/1/locker/ranking", base_q),
    ]

    for path, query in endpoints_to_try:
        result = try_endpoint(token, userid, path, path, query)
        time.sleep(0.5)
        if result:
            items = result if isinstance(result, list) else None
            if not items:
                for k, v in (result.items() if isinstance(result, dict) else []):
                    if isinstance(v, list) and v and isinstance(v[0], dict):
                        items = v
                        break
            if items and isinstance(items[0], dict):
                keys = sorted(items[0].keys())
                owner_keys = [k for k in keys if any(w in k.lower()
                              for w in ["owner", "propietario", "prop", "dueño",
                                        "buyer", "user", "manager"])]
                if owner_keys:
                    print(f"    *** OWNER FIELDS FOUND: {owner_keys} ***")
                    print(f"    Sample: {json.dumps({k: items[0][k] for k in owner_keys}, ensure_ascii=False)}")

    # 5. Try the roster endpoint with Futmondo's own team ID or no team
    print("\n=== STEP 5: Try roster without team / with special IDs ===")
    for label, query in [
        ("roster no teamId", {**base_q}),
        ("roster teamId=futmondo", {**base_q, "teamId": "futmondo"}),
        ("roster teamId=free", {**base_q, "teamId": "free"}),
    ]:
        try_endpoint(token, userid, label, "/1/userteam/roster", query)
        time.sleep(0.5)

    # 6. Get all ranking players by role (4 x 10 = 40)
    print("\n=== STEP 6: Get all ranking players by role ===")
    all_role_players = {}
    for role in ["portero", "defensa", "centrocampista", "delantero"]:
        resp = raw_post("/1/player/ranking", token, userid, {**base_q, "role": role})
        if resp.status_code == 200:
            role_players = resp.json().get("answer", {}).get("players", [])
            for p in role_players:
                all_role_players[p.get("id", "")] = p
            print(f"    {role}: {len(role_players)} players")
        time.sleep(0.5)
    print(f"    Total unique from roles: {len(all_role_players)}")

    # 7. For each of the 40 players, check /2/player/matches for owner info
    print("\n=== STEP 7: Check player/matches for ownership (sample 3) ===")
    sampled = list(all_role_players.values())[:3]
    for p in sampled:
        pid = p.get("id", "")
        pname = p.get("name", "?")
        resp = raw_post("/2/player/matches", token, userid,
                        {**base_q, "playerId": pid})
        if resp.status_code == 200:
            answer = resp.json().get("answer", {})
            flat_keys = sorted(answer.keys())
            print(f"\n    {pname}: keys = {flat_keys}")
            for k in flat_keys:
                v = answer[k]
                if k == "matches":
                    print(f"      matches: list[{len(v)}]")
                elif isinstance(v, dict):
                    print(f"      {k}: {json.dumps(v, ensure_ascii=False)[:200]}")
                elif isinstance(v, list) and len(v) <= 5:
                    print(f"      {k}: {json.dumps(v, ensure_ascii=False)[:200]}")
                elif isinstance(v, list):
                    print(f"      {k}: list[{len(v)}]")
                else:
                    print(f"      {k}: {repr(v)[:150]}")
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
