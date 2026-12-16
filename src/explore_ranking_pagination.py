"""Try slugs, team endpoints, and alternative approaches for all players."""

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


def try_ep(token, userid, label, path, query, show_detail=False):
    print(f"\n--- {label} ---")
    resp = raw_post(path, token, userid, query)
    if resp.status_code != 200:
        print(f"    {resp.status_code}: {resp.text[:150]}")
        return None
    data = resp.json()
    answer = data.get("answer", {})
    if isinstance(answer, dict) and "code" in answer:
        print(f"    code: {answer['code']}")
        return None
    if isinstance(answer, list):
        print(f"    list[{len(answer)}]")
        if answer and isinstance(answer[0], dict):
            print(f"    Keys: {sorted(answer[0].keys())}")
            if show_detail:
                for p in answer[:3]:
                    print(f"      {json.dumps(p, ensure_ascii=False)[:300]}")
        return answer
    if isinstance(answer, dict):
        for k, v in answer.items():
            if isinstance(v, list):
                print(f"    {k}: list[{len(v)}]")
                if v and isinstance(v[0], dict) and show_detail:
                    print(f"      Keys: {sorted(v[0].keys())}")
                    for p in v[:2]:
                        print(f"        {json.dumps(p, ensure_ascii=False)[:300]}")
                return v
            elif isinstance(v, dict):
                print(f"    {k}: {json.dumps(v, ensure_ascii=False)[:200]}")
            else:
                print(f"    {k}: {repr(v)[:100]}")
        return answer
    return answer


def run():
    print("=" * 80)
    print("TRYING SLUGS AND ALTERNATIVE ENDPOINTS")
    print("=" * 80)

    token, userid = login()
    base_q = {"championshipId": CHAMPIONSHIP_ID}

    # Get team data
    teams = get_teams(token, userid)
    team_id = teams[0].get("teamid") or teams[0].get("_id")
    roster = get_roster(token, userid, team_id)

    # Collect real team info from player/matches
    print("\n=== STEP 1: Get team slugs from /2/player/matches ===")
    team_slugs = {}
    for p in roster[:5]:
        pid = p.get("id", "")
        resp = raw_post("/2/player/matches", token, userid,
                        {**base_q, "playerId": pid})
        if resp.status_code == 200:
            answer = resp.json().get("answer", {})
            team_info = answer.get("team", {})
            if team_info:
                team_slugs[team_info.get("_id", "")] = {
                    "name": team_info.get("name", ""),
                    "slug": team_info.get("slug", ""),
                    "_id": team_info.get("_id", ""),
                }
                print(f"    {p['name']:25s} -> {team_info.get('name')} "
                      f"slug={team_info.get('slug')} _id={team_info.get('_id')}")
        time.sleep(0.3)

    # Try market/players with slug
    print("\n=== STEP 2: market/players with slugs ===")
    for slug_info in team_slugs.values():
        slug = slug_info["slug"]
        tid = slug_info["_id"]
        name = slug_info["name"]

        for param_name, param_val in [
            ("teamId=slug", slug),
            ("team=slug", slug),
            ("teamSlug=slug", slug),
        ]:
            try_ep(token, userid, f"{name}: {param_name}",
                   "/1/market/players",
                   {**base_q, param_name.split("=")[0]: param_val})
            time.sleep(0.3)
        break  # Only try first team

    # Try team/roster and team/players endpoints
    print("\n=== STEP 3: Try /1/team/* endpoints with real team IDs ===")
    sample_team = list(team_slugs.values())[0] if team_slugs else {}
    tid = sample_team.get("_id", "")
    slug = sample_team.get("slug", "")
    name = sample_team.get("name", "")

    for path in ["/1/team/roster", "/1/team/players", "/1/team/squad",
                 "/2/team/roster", "/2/team/players", "/2/team/squad"]:
        for param, val in [("teamId", tid), ("team", tid), ("teamId", slug),
                           ("_id", tid), ("id", tid)]:
            result = try_ep(token, userid, f"{path} {param}={val[:20]}",
                           path, {**base_q, param: val})
            time.sleep(0.2)
            if result:
                break
        time.sleep(0.3)

    # Try querying market/players with the team slug in various places
    print("\n=== STEP 4: Try market/players creative queries ===")
    creative = [
        ("nested query.team", "/1/market/players", {**base_q, "query": {"teamId": tid}}),
        ("filter.teamId", "/1/market/players", {**base_q, "filter": {"teamId": tid}}),
        ("teamId + type", "/1/market/players", {**base_q, "teamId": tid, "type": "all"}),
        ("slug in teamId", "/1/market/players", {**base_q, "teamId": slug}),
    ]
    for label, path, query in creative:
        try_ep(token, userid, label, path, query)
        time.sleep(0.3)

    # Try /1/market/players with the query structure used by the app
    # The app likely uses a different field or structure
    print("\n=== STEP 5: Try market/players with app-like structures ===")
    app_queries = [
        ("fteamid", {**base_q, "fteamid": tid}),
        ("footballTeam", {**base_q, "footballTeam": tid}),
        ("realTeam", {**base_q, "realTeam": tid}),
        ("_team", {**base_q, "_team": tid}),
        ("_teamId", {**base_q, "_teamId": tid}),
        ("tId", {**base_q, "tId": tid}),
        ("t", {**base_q, "t": tid}),
        ("teams", {**base_q, "teams": [tid]}),
        ("teamIds", {**base_q, "teamIds": [tid]}),
    ]
    for label, query in app_queries:
        try_ep(token, userid, label, "/1/market/players", query)
        time.sleep(0.2)

    # ALTERNATIVE APPROACH: Since ranking only gives top 10 per role,
    # but we know ALL 114 owned players, maybe we can use a different
    # method to get all players
    print("\n=== STEP 6: Alternative - search/browse endpoints ===")
    alt_endpoints = [
        ("/1/player/browse", base_q),
        ("/1/player/browse", {**base_q, "role": "portero"}),
        ("/1/player/list", base_q),
        ("/1/players", base_q),
        ("/2/players", base_q),
        ("/1/championship/roster", base_q),
        ("/1/freemarket", base_q),
        ("/1/mercado", base_q),
        ("/1/jugadores", base_q),
        ("/1/player/top", base_q),
        ("/1/player/top", {**base_q, "limit": 100}),
        ("/1/player/stats", base_q),
        ("/1/stats/players", base_q),
        ("/1/fantasy/players", base_q),
        ("/1/liga/players", base_q),
    ]
    for path, query in alt_endpoints:
        try_ep(token, userid, path, path, query, show_detail=True)
        time.sleep(0.3)

    # Try market/players with userTeam context
    print("\n=== STEP 7: market/players with user context ===")
    my_team = None
    for t in teams:
        if t.get("userid") == userid:
            my_team = t
            break
    if my_team:
        my_id = my_team.get("teamid") or my_team.get("_id")
        my_userid = my_team.get("userid", "")
        queries = [
            ("myTeam + realTeam", {**base_q, "myTeamId": my_id, "teamId": tid}),
            ("userTeamId", {**base_q, "userTeamId": my_id, "teamId": tid}),
            ("just myTeamId", {**base_q, "myTeamId": my_id}),
        ]
        for label, query in queries:
            try_ep(token, userid, label, "/1/market/players", query)
            time.sleep(0.3)

    # ALTERNATIVE: use ranking per role BUT also query by team
    print("\n=== STEP 8: ranking with role + team combo ===")
    for combo in [
        {"role": "portero", "team": "Barcelona"},
        {"role": "defensa", "team": "barcelona"},
        {"role": "portero", "teamId": tid},
    ]:
        result = try_ep(token, userid, f"ranking {combo}",
                       "/1/player/ranking", {**base_q, **combo}, show_detail=True)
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
