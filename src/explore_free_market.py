"""Explore Futmondo API — find endpoints for free market players and stats.

Goal: discover how to list all players not owned by any league user,
along with their stats (points, averages, form, etc.) for a draft ranking.
"""

import sys
import json
import time
from src.futmondo_api import login, get_teams, get_roster, _post, _get_session, BASE_URL
from src.config import CHAMPIONSHIP_ID


def raw_post(path, token, userid, query):
    body = {
        "header": {"token": token, "userid": userid},
        "query": query,
        "answer": {},
    }
    resp = _get_session().post(f"{BASE_URL}{path}", json=body, timeout=30)
    resp.raise_for_status()
    return resp.json()


def probe(label, path, token, userid, query, show_full=False):
    try:
        full = raw_post(path, token, userid, query)
        answer = full.get("answer", {})

        if isinstance(answer, dict) and answer.get("error"):
            return None

        has_content = False
        if isinstance(answer, list) and len(answer) > 0:
            has_content = True
        elif isinstance(answer, dict):
            for k, v in answer.items():
                if isinstance(v, (list, dict)) and len(v) > 0:
                    has_content = True
                    break

        if has_content or show_full:
            answer_str = json.dumps(answer, indent=2, ensure_ascii=False)
            print(f"\n  [HIT] {label}: {path}")
            if isinstance(answer, dict):
                print(f"    Keys: {sorted(answer.keys())}")
            elif isinstance(answer, list):
                print(f"    List length: {len(answer)}")
            print(f"    Response: {answer_str[:8000]}")
            return answer
        else:
            if isinstance(answer, dict):
                print(f"  [empty] {label}: {path} -> keys={sorted(answer.keys())}")
            else:
                print(f"  [empty] {label}: {path}")
            return answer
    except Exception as e:
        err = str(e)[:100]
        print(f"  [ERR] {label}: {path} -> {err}")
        return None


def explore():
    token, userid = login()
    print(f"[OK] Login: userid={userid}\n")

    teams = get_teams(token, userid)
    my_team = next((t for t in teams if t.get("userid") == userid), None)
    my_team_id = my_team.get("teamid") or my_team.get("_id") if my_team else None
    print(f"[OK] Mi equipo: {my_team.get('teamname')} (team_id={my_team_id})")

    # Get a sample roster player for testing player-specific endpoints
    roster = get_roster(token, userid, my_team_id)
    sample_player = roster[0] if roster else {}
    sample_pid = sample_player.get("id", "")
    sample_pname = sample_player.get("name", "")
    print(f"[OK] Sample player: {sample_pname} (id={sample_pid})")

    # Show full roster structure
    print(f"\n--- Roster player structure (sample) ---")
    print(json.dumps(sample_player, indent=2, ensure_ascii=False)[:3000])

    # =========================================================
    # 1. MARKET / FREE PLAYERS endpoints
    # =========================================================
    print("\n" + "=" * 80)
    print("1. ENDPOINTS DE MERCADO / JUGADORES LIBRES")
    print("=" * 80)

    market_endpoints = [
        "market/players",
        "market/free",
        "market/available",
        "market/list",
        "market/search",
        "market/filter",
        "market/ranking",
        "championship/market",
        "championship/players",
        "championship/ranking",
        "championship/classification",
        "championship/stats",
        "championship/freemarket",
        "championship/free",
        "locker/market",
        "locker/ranking",
        "locker/players",
        "locker/freemarket",
        "locker/classification",
        "locker/stats",
        "players/list",
        "players/free",
        "players/market",
        "players/ranking",
        "players/search",
        "player/list",
        "player/ranking",
        "player/search",
        "player/market",
        "player/stats",
        "ranking/players",
        "ranking/list",
        "stats/players",
        "stats/ranking",
        "clasificacion/players",
    ]

    for ver in ["1", "2", "3"]:
        for ep in market_endpoints:
            probe(f"v{ver}", f"/{ver}/{ep}", token, userid,
                  {"championshipId": CHAMPIONSHIP_ID})
        time.sleep(0.5)

    # =========================================================
    # 2. MARKET SEARCH with filters (position, team, etc.)
    # =========================================================
    print("\n" + "=" * 80)
    print("2. BÚSQUEDA DE MERCADO CON FILTROS")
    print("=" * 80)

    search_queries = [
        ("by position del", {"championshipId": CHAMPIONSHIP_ID, "position": "del"}),
        ("by position por", {"championshipId": CHAMPIONSHIP_ID, "position": "por"}),
        ("by role del", {"championshipId": CHAMPIONSHIP_ID, "role": "del"}),
        ("by filter", {"championshipId": CHAMPIONSHIP_ID, "filter": {}}),
        ("with limit", {"championshipId": CHAMPIONSHIP_ID, "limit": 20}),
        ("with page", {"championshipId": CHAMPIONSHIP_ID, "page": 1}),
        ("with offset", {"championshipId": CHAMPIONSHIP_ID, "offset": 0, "limit": 20}),
        ("with sort value", {"championshipId": CHAMPIONSHIP_ID, "sort": "value", "order": "desc"}),
        ("with sort points", {"championshipId": CHAMPIONSHIP_ID, "sort": "points", "order": "desc"}),
        ("free only", {"championshipId": CHAMPIONSHIP_ID, "free": True}),
        ("available", {"championshipId": CHAMPIONSHIP_ID, "available": True}),
        ("status free", {"championshipId": CHAMPIONSHIP_ID, "status": "free"}),
        ("type free", {"championshipId": CHAMPIONSHIP_ID, "type": "free"}),
    ]

    for label, query in search_queries:
        for path in ["/1/market/players", "/2/market/players",
                     "/1/market/search", "/2/market/search",
                     "/1/championship/players", "/2/championship/players",
                     "/1/championship/market", "/2/championship/market",
                     "/1/locker/market", "/2/locker/market"]:
            probe(label, path, token, userid, query)

    # =========================================================
    # 3. PLAYER DETAIL — get full stats for a known player
    # =========================================================
    print("\n" + "=" * 80)
    print("3. DETALLE DE JUGADOR / STATS INDIVIDUALES")
    print("=" * 80)

    if sample_pid:
        player_endpoints = [
            "player/detail",
            "player/info",
            "player/stats",
            "player/history",
            "player/points",
            "player/scores",
            "player/performance",
            "player/data",
            "player/profile",
            "player/card",
            "player/value",
            "player/evolution",
            "player/matches",
            "player/games",
        ]

        for ver in ["1", "2", "3"]:
            for ep in player_endpoints:
                probe(f"v{ver} player", f"/{ver}/{ep}", token, userid,
                      {"championshipId": CHAMPIONSHIP_ID, "playerId": sample_pid},
                      show_full=(ep in ["player/detail", "player/info", "player/stats",
                                         "player/card", "player/data"]))

    # =========================================================
    # 4. CLASSIFICATION / RANKING endpoints (league standings)
    # =========================================================
    print("\n" + "=" * 80)
    print("4. CLASIFICACIÓN / RANKING DE LIGA")
    print("=" * 80)

    ranking_endpoints = [
        "championship/classification",
        "championship/ranking",
        "championship/standings",
        "championship/leaderboard",
        "championship/results",
        "championship/scores",
        "championship/round",
        "championship/gameweek",
        "championship/jornada",
        "championship/matchday",
        "locker/classification",
        "locker/ranking",
        "locker/standings",
        "locker/scores",
        "locker/leaderboard",
        "locker/round",
        "locker/gameweek",
    ]

    for ver in ["1", "2", "3"]:
        for ep in ranking_endpoints:
            probe(f"v{ver}", f"/{ver}/{ep}", token, userid,
                  {"championshipId": CHAMPIONSHIP_ID}, show_full=True)

    # =========================================================
    # 5. TEAM OBJECT — check if teams have player-level data
    # =========================================================
    print("\n" + "=" * 80)
    print("5. ESTRUCTURA COMPLETA DEL EQUIPO")
    print("=" * 80)

    # Show full first team object
    if teams:
        print(f"\n--- Team object completo (mi equipo) ---")
        print(json.dumps(my_team, indent=2, ensure_ascii=False)[:5000])

    # =========================================================
    # 6. Try specific LaLiga/real teams endpoints
    # =========================================================
    print("\n" + "=" * 80)
    print("6. EQUIPOS REALES / LALIGA")
    print("=" * 80)

    real_team_endpoints = [
        "teams/list",
        "teams/laliga",
        "teams/real",
        "team/list",
        "team/players",
        "laliga/teams",
        "laliga/players",
        "laliga/calendar",
        "laliga/fixtures",
        "calendar/list",
        "calendar/next",
        "fixtures/list",
        "fixtures/next",
        "gameweek/current",
        "gameweek/next",
        "jornada/current",
        "jornada/next",
        "round/current",
        "round/next",
    ]

    for ver in ["1", "2", "3"]:
        for ep in real_team_endpoints:
            probe(f"v{ver}", f"/{ver}/{ep}", token, userid,
                  {"championshipId": CHAMPIONSHIP_ID})

    print("\n\n=== EXPLORACIÓN DE MERCADO LIBRE COMPLETADA ===")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(explore())
    except Exception as e:
        print(f"\nERROR: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
