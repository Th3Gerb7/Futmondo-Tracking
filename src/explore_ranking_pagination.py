"""Explore /1/market/players with teamId and check computer/direct/market fields."""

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
    return _get_session().post(f"{BASE_URL}{path}", json=body, timeout=60)


def run():
    print("=" * 80)
    print("EXPLORING MARKET/PLAYERS AND COMPUTER/DIRECT/MARKET FIELDS")
    print("=" * 80)

    token, userid = login()
    base_q = {"championshipId": CHAMPIONSHIP_ID}

    # 1. Get league teams and check computer/direct/market in rosters
    print("\n=== STEP 1: Check computer/direct/market fields in rosters ===")
    teams = get_teams(token, userid)
    all_real_teams = {}

    for team in teams[:2]:
        team_id = team.get("teamid") or team.get("_id")
        team_name = team.get("teamname", "???")
        roster = get_roster(token, userid, team_id)
        print(f"\n  Team: {team_name} ({len(roster)} players)")
        for p in roster[:5]:
            print(f"    {p['name']:25s} computer={p.get('computer')!r:8s} "
                  f"direct={p.get('direct')!r:8s} market={p.get('market')!r:8s} "
                  f"buyPrice={p.get('buyPrice')}")
        for p in roster:
            tid = p.get("teamId", "")
            tname = p.get("team", "")
            if tid and tname:
                all_real_teams[tid] = tname
        time.sleep(0.3)

    # Get ALL real teams from ALL rosters
    for team in teams[2:]:
        team_id = team.get("teamid") or team.get("_id")
        roster = get_roster(token, userid, team_id)
        for p in roster:
            tid = p.get("teamId", "")
            tname = p.get("team", "")
            if tid and tname:
                all_real_teams[tid] = tname
        time.sleep(0.3)

    print(f"\n  Found {len(all_real_teams)} unique real teams")

    # 2. Try /1/market/players with a real team ID
    print("\n=== STEP 2: /1/market/players with real teamIds ===")
    first_tid = list(all_real_teams.keys())[0]
    first_tname = all_real_teams[first_tid]

    resp = raw_post("/1/market/players", token, userid,
                    {**base_q, "teamId": first_tid})
    print(f"  Status: {resp.status_code}")
    if resp.status_code == 200:
        data = resp.json()
        answer = data.get("answer", {})
        # Figure out where players are
        if isinstance(answer, list):
            players = answer
            print(f"  Answer is list: {len(players)} items")
        elif isinstance(answer, dict):
            print(f"  Answer keys: {sorted(answer.keys())}")
            players = []
            for k, v in answer.items():
                if isinstance(v, list) and v and isinstance(v[0], dict):
                    players = v
                    print(f"  Using '{k}' as players list: {len(v)} items")
                    break
            if not players:
                for k, v in answer.items():
                    if isinstance(v, dict):
                        print(f"    {k}: {json.dumps(v, ensure_ascii=False)[:200]}")
                    elif isinstance(v, list):
                        print(f"    {k}: list[{len(v)}]")
                    else:
                        print(f"    {k}: {repr(v)[:100]}")
        else:
            players = []

        if players:
            print(f"\n  Keys: {sorted(players[0].keys())}")
            # Dump first 5 players fully
            for p in players[:5]:
                print(f"\n  --- {p.get('name', '?')} ---")
                for k, v in sorted(p.items()):
                    if isinstance(v, dict):
                        print(f"    {k}: {json.dumps(v, ensure_ascii=False)[:200]}")
                    elif isinstance(v, list):
                        print(f"    {k}: list[{len(v)}]")
                    else:
                        print(f"    {k}: {repr(v)}")
    else:
        print(f"  Response: {resp.text[:500]}")
    time.sleep(1)

    # 3. Try ALL real teams and count players
    print("\n=== STEP 3: market/players for ALL real teams ===")
    grand_total = 0
    computer_counts = {"true": 0, "false": 0, "none": 0, "other": 0}

    for tid, tname in sorted(all_real_teams.items(), key=lambda x: x[1]):
        resp = raw_post("/1/market/players", token, userid,
                        {**base_q, "teamId": tid})
        if resp.status_code == 200:
            data = resp.json()
            answer = data.get("answer", {})
            if isinstance(answer, list):
                players = answer
            elif isinstance(answer, dict):
                players = []
                for k, v in answer.items():
                    if isinstance(v, list) and v and isinstance(v[0], dict):
                        players = v
                        break
            else:
                players = []

            count = len(players)
            grand_total += count

            # Count computer values
            comp_true = 0
            comp_false = 0
            for p in players:
                cv = p.get("computer")
                if cv is True or cv == "true":
                    comp_true += 1
                    computer_counts["true"] += 1
                elif cv is False or cv == "false":
                    comp_false += 1
                    computer_counts["false"] += 1
                elif cv is None:
                    computer_counts["none"] += 1
                else:
                    computer_counts["other"] += 1

            print(f"    {tname:25s}: {count:3d} players "
                  f"(computer=true: {comp_true}, false: {comp_false})")
        else:
            print(f"    {tname:25s}: ERROR {resp.status_code}")
        time.sleep(0.3)

    print(f"\n  GRAND TOTAL: {grand_total} players")
    print(f"  Computer counts: {computer_counts}")

    # 4. Show some computer=true (Futmondo owned) vs computer=false (user owned) examples
    print("\n=== STEP 4: Examples of computer=true vs false ===")
    resp = raw_post("/1/market/players", token, userid,
                    {**base_q, "teamId": first_tid})
    if resp.status_code == 200:
        data = resp.json()
        answer = data.get("answer", {})
        if isinstance(answer, list):
            players = answer
        elif isinstance(answer, dict):
            players = []
            for k, v in answer.items():
                if isinstance(v, list):
                    players = v
                    break
        else:
            players = []

        comp_true_players = [p for p in players if p.get("computer") is True]
        comp_false_players = [p for p in players if p.get("computer") is not True]

        print(f"\n  computer=true (Futmondo/free) [{len(comp_true_players)} total]:")
        for p in comp_true_players[:5]:
            print(f"    {p.get('name', '?'):25s} value={p.get('value')} "
                  f"market={p.get('market')!r} direct={p.get('direct')!r}")

        print(f"\n  computer=false/other (owned) [{len(comp_false_players)} total]:")
        for p in comp_false_players[:5]:
            print(f"    {p.get('name', '?'):25s} value={p.get('value')} "
                  f"market={p.get('market')!r} direct={p.get('direct')!r}")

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
