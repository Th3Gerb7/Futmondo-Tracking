"""Try different teamId formats for /1/market/players."""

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


def try_market(token, userid, label, query):
    print(f"\n--- {label} ---")
    resp = raw_post("/1/market/players", token, userid, query)
    data = resp.json()
    answer = data.get("answer", {})
    if isinstance(answer, dict) and "code" in answer:
        print(f"    Code: {answer['code']}")
        return
    if isinstance(answer, list):
        print(f"    List: {len(answer)} players")
        if answer:
            print(f"    Keys: {sorted(answer[0].keys())}")
            for p in answer[:3]:
                print(f"      {p.get('name','?'):25s} computer={p.get('computer')!r} "
                      f"value={p.get('value')} direct={p.get('direct')!r}")
        return answer
    elif isinstance(answer, dict):
        print(f"    Dict keys: {sorted(answer.keys())}")
        for k, v in answer.items():
            if isinstance(v, list):
                print(f"      {k}: list[{len(v)}]")
                if v and isinstance(v[0], dict):
                    print(f"        Keys: {sorted(v[0].keys())}")
                    for p in v[:3]:
                        print(f"          {p.get('name','?'):25s} computer={p.get('computer')!r}")
                return v
            elif isinstance(v, dict):
                print(f"      {k}: {json.dumps(v, ensure_ascii=False)[:200]}")
            else:
                print(f"      {k}: {repr(v)[:100]}")
    return None


def run():
    print("=" * 80)
    print("TRYING DIFFERENT teamId FORMATS FOR /1/market/players")
    print("=" * 80)

    token, userid = login()
    base_q = {"championshipId": CHAMPIONSHIP_ID}

    # Get league teams (fantasy teams)
    teams = get_teams(token, userid)
    print(f"League teams: {len(teams)}")
    for t in teams[:3]:
        print(f"  userid={t.get('userid')} teamid/id={t.get('teamid') or t.get('_id')} "
              f"name={t.get('teamname')}")

    # Get real team IDs from roster
    team_id_fantasy = teams[0].get("teamid") or teams[0].get("_id")
    team_userid = teams[0].get("userid", "")
    roster = get_roster(token, userid, team_id_fantasy)
    real_team_id = roster[0].get("teamId", "") if roster else ""
    real_team_name = roster[0].get("team", "") if roster else ""
    print(f"\nSample real team: {real_team_name} = {real_team_id}")
    print(f"Sample fantasy team: {teams[0].get('teamname')} = {team_id_fantasy}")
    print(f"Sample user: {team_userid}")

    # Dump full team object
    print(f"\nFull team[0] dump:")
    print(json.dumps(teams[0], indent=2, ensure_ascii=False))

    # Try many variations
    print("\n=== Trying different teamId formats ===")

    variations = [
        ("fantasy team _id", {**base_q, "teamId": team_id_fantasy}),
        ("fantasy team userid", {**base_q, "teamId": team_userid}),
        ("real team id", {**base_q, "teamId": real_team_id}),
        ("real team name", {**base_q, "teamId": real_team_name}),
        ("team= fantasy _id", {**base_q, "team": team_id_fantasy}),
        ("team= real id", {**base_q, "team": real_team_id}),
        ("_id= fantasy", {**base_q, "_id": team_id_fantasy}),
        ("userid= user", {**base_q, "userid": team_userid}),
        ("leagueTeamId= fantasy", {**base_q, "leagueTeamId": team_id_fantasy}),
        ("userTeamId= fantasy", {**base_q, "userTeamId": team_id_fantasy}),
        ("teamid (lowercase)= real", {**base_q, "teamid": real_team_id}),
        ("teamid (lowercase)= fantasy", {**base_q, "teamid": team_id_fantasy}),
        ("realTeamId= real", {**base_q, "realTeamId": real_team_id}),
        ("footballTeamId= real", {**base_q, "footballTeamId": real_team_id}),
    ]

    for label, query in variations:
        try_market(token, userid, label, query)
        time.sleep(0.5)

    # Try /2/market/players
    print("\n=== Try /2/market/players ===")
    for label, path in [("/2/market/players", "/2/market/players"),
                        ("/1/market/team", "/1/market/team"),
                        ("/2/market/team", "/2/market/team")]:
        resp = raw_post(path, token, userid, {**base_q, "teamId": real_team_id})
        print(f"\n--- {label} (real teamId) ---")
        print(f"    Status: {resp.status_code}")
        if resp.status_code == 200:
            data = resp.json()
            answer = data.get("answer", {})
            if isinstance(answer, dict) and "code" in answer:
                print(f"    Code: {answer['code']}")
            elif isinstance(answer, list):
                print(f"    List: {len(answer)} players")
            elif isinstance(answer, dict):
                print(f"    Keys: {sorted(answer.keys())}")
        else:
            print(f"    Body: {resp.text[:200]}")
        time.sleep(0.5)

    # Try market with the LOGGED IN user's own teamId
    print("\n=== Try market with logged-in user's own team ===")
    my_team = None
    for t in teams:
        if t.get("userid") == userid:
            my_team = t
            break
    if my_team:
        my_team_id = my_team.get("teamid") or my_team.get("_id")
        print(f"My team: {my_team.get('teamname')} = {my_team_id}")
        try_market(token, userid, f"MY team id", {**base_q, "teamId": my_team_id})
        time.sleep(0.5)

    # Try without championshipId but with teamId
    print("\n=== Try without championshipId ===")
    try_market(token, userid, "only teamId (real)", {"teamId": real_team_id})
    time.sleep(0.5)
    try_market(token, userid, "only teamId (fantasy)", {"teamId": team_id_fantasy})
    time.sleep(0.5)

    # Try as GET instead of POST (maybe this endpoint is GET?)
    print("\n=== Try GET request ===")
    try:
        resp = _get_session().get(
            f"{BASE_URL}/1/market/players?championshipId={CHAMPIONSHIP_ID}&teamId={real_team_id}",
            timeout=60)
        print(f"  GET status: {resp.status_code}")
        print(f"  Body: {resp.text[:300]}")
    except Exception as e:
        print(f"  GET error: {e}")

    # Explore /1/market endpoint space more
    print("\n=== Explore /1/market/* endpoints ===")
    for sub in ["", "/index", "/home", "/offers", "/bids", "/myoffers",
                "/mybids", "/active", "/available", "/browse"]:
        path = f"/1/market{sub}"
        resp = raw_post(path, token, userid, base_q)
        status = resp.status_code
        if status == 200:
            data = resp.json()
            answer = data.get("answer", {})
            if isinstance(answer, dict) and "code" in answer:
                print(f"  {path}: code={answer['code']}")
            elif isinstance(answer, list):
                print(f"  {path}: list[{len(answer)}] *** FOUND ***")
                if answer and isinstance(answer[0], dict):
                    print(f"    Keys: {sorted(answer[0].keys())}")
            elif isinstance(answer, dict):
                print(f"  {path}: dict keys={sorted(answer.keys())}")
            else:
                print(f"  {path}: {type(answer)}")
        elif status == 404:
            pass  # skip 404s
        else:
            print(f"  {path}: {status}")
        time.sleep(0.3)

    # Try /1/locker/market endpoints
    print("\n=== Explore /1/locker/market* ===")
    for sub in ["market", "market/players", "market/list"]:
        path = f"/1/locker/{sub}"
        resp = raw_post(path, token, userid, base_q)
        if resp.status_code == 200:
            data = resp.json()
            answer = data.get("answer", {})
            if isinstance(answer, list):
                print(f"  {path}: list[{len(answer)}] *** FOUND ***")
            elif isinstance(answer, dict):
                print(f"  {path}: dict keys={sorted(answer.keys())}")
        elif resp.status_code != 404:
            print(f"  {path}: {resp.status_code}")
        time.sleep(0.3)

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
