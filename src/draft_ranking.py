"""Draft Ranking: comprehensive ranking of free players for a league draft.

Fetches all players from the Futmondo ranking API, filters out those
already owned by league users, and ranks free players by a composite
score based on points, averages, value, form, and status.
"""

import sys
import json
import time
import html
from collections import defaultdict
from src.futmondo_api import login, get_teams, get_roster, _post, _get_session, BASE_URL
from src.supabase_client import get_client
from src.config import CHAMPIONSHIP_ID


LALIGA_DIFFICULTY = {
    "Barcelona": 5,
    "Real Madrid": 5,
    "Atlético de Madrid": 4,
    "Athletic Club": 4,
    "Villarreal": 4,
    "Real Betis": 3,
    "Real Sociedad": 3,
    "Girona": 3,
    "Mallorca": 3,
    "Osasuna": 3,
    "Celta de Vigo": 2,
    "Celta": 2,
    "Sevilla": 3,
    "Rayo Vallecano": 2,
    "Getafe": 2,
    "Alavés": 2,
    "Espanyol": 2,
    "Leganés": 1,
    "Valladolid": 1,
    "Las Palmas": 1,
    "Valencia": 2,
    "Levante": 2,
    "Racing": 1,
    "Deportivo": 1,
    "Almería": 1,
    "Eibar": 1,
    "Zaragoza": 1,
    "Oviedo": 1,
    "Sporting": 1,
    "Elche": 1,
    "Tenerife": 1,
    "Huesca": 1,
    "Ponferradina": 1,
    "Mirandés": 1,
    "Cartagena": 1,
    "Eldense": 1,
    "Albacete": 1,
    "Burgos": 1,
}


def raw_post(path, token, userid, query):
    body = {
        "header": {"token": token, "userid": userid},
        "query": query,
        "answer": {},
    }
    resp = _get_session().post(f"{BASE_URL}{path}", json=body, timeout=60)
    resp.raise_for_status()
    return resp.json()


def get_all_team_players(token, userid, real_team_ids):
    """Get ALL players from all LaLiga teams via /1/team/players."""
    all_players = {}
    for tid, tname in sorted(real_team_ids.items(), key=lambda x: x[1]):
        try:
            full = raw_post("/1/team/players", token, userid, {
                "championshipId": CHAMPIONSHIP_ID,
                "teamId": tid,
            })
            answer = full.get("answer", {})
            players = answer if isinstance(answer, list) else []
            for p in players:
                pid = p.get("id", "")
                if pid:
                    all_players[pid] = p
            print(f"    {tname}: {len(players)} jugadores")
        except Exception as e:
            print(f"    {tname}: ERROR - {e}")
        time.sleep(0.3)
    return all_players


def enrich_with_ranking(token, userid, all_players):
    """Enrich player data with ranking stats (average, rating, etc.)."""
    ranking_data = {}
    for role in ["portero", "defensa", "centrocampista", "delantero"]:
        full = raw_post("/1/player/ranking", token, userid, {
            "championshipId": CHAMPIONSHIP_ID,
            "role": role,
        })
        for p in full.get("answer", {}).get("players", []):
            pid = p.get("id", "")
            if pid:
                ranking_data[pid] = p
        time.sleep(0.5)
    # Also overall top
    full = raw_post("/1/player/ranking", token, userid, {
        "championshipId": CHAMPIONSHIP_ID,
    })
    for p in full.get("answer", {}).get("players", []):
        pid = p.get("id", "")
        if pid:
            ranking_data[pid] = p

    enriched = 0
    for pid, rdata in ranking_data.items():
        if pid in all_players:
            all_players[pid].update(rdata)
            enriched += 1
        else:
            all_players[pid] = rdata
    print(f"    Enriquecidos con ranking: {enriched}, nuevos del ranking: {len(ranking_data) - enriched}")
    return all_players


def get_player_matches(token, userid, player_id):
    try:
        full = raw_post("/2/player/matches", token, userid, {
            "championshipId": CHAMPIONSHIP_ID,
            "playerId": player_id,
        })
        return full.get("answer", {})
    except Exception:
        return {}


def compute_draft_score(player, owned_player_ids):
    points = player.get("points", 0) or 0
    value = player.get("value", 0) or 0
    avg_data = player.get("average", {}) or {}
    average = avg_data.get("average", 0) or 0
    avg_last5 = avg_data.get("averageLastFive", 0) or 0
    home_avg = avg_data.get("homeAverage", 0) or 0
    away_avg = avg_data.get("awayAverage", 0) or 0
    matches = avg_data.get("matches", 0) or 0
    status = player.get("status", "")
    rating = player.get("rating", 0) or 0
    team = player.get("team", "")

    if player.get("id") in owned_player_ids:
        return None

    score = 0.0

    # 1. Points (40% weight) — total accumulated points, normalized
    score += points * 0.40

    # 2. Average per match (25% weight) — consistency matters
    if matches >= 3:
        score += average * 15 * 0.25
    elif matches > 0:
        score += average * 10 * 0.25

    # 3. Recent form — last 5 matches average (20% weight)
    if avg_last5 > 0:
        score += avg_last5 * 15 * 0.20
    elif average > 0:
        score += average * 10 * 0.20

    # 4. Value efficiency (10% weight) — points per million
    if value > 0:
        pts_per_million = (points / (value / 1_000_000))
        score += min(pts_per_million * 2, 50) * 0.10

    # 5. Status penalty
    if status == "injured":
        score *= 0.3
    elif status == "doubt":
        score *= 0.7
    elif status == "suspended":
        score *= 0.4

    # 6. Matches played bonus (reliability)
    if matches >= 10:
        score *= 1.15
    elif matches >= 5:
        score *= 1.05
    elif matches == 0:
        score *= 0.5

    # 7. Rating bonus
    if rating >= 8:
        score *= 1.10
    elif rating >= 6:
        score *= 1.05

    return round(score, 1)


def format_status(status):
    if status == "injured":
        return "LESIONADO"
    elif status == "doubt":
        return "DUDA"
    elif status == "suspended":
        return "SANCIONADO"
    return "OK"


ROLE_MAP = {
    "portero": "POR",
    "defensa": "DEF",
    "centrocampista": "CEN",
    "delantero": "DEL",
}


def run():
    print("=" * 100)
    print("DRAFT RANKING — JUGADORES LIBRES FUTMONDO")
    print("=" * 100)

    # 1. Login and get league data
    print("\n[1] Login y datos de liga...")
    token, userid = login()
    teams = get_teams(token, userid)
    print(f"    Equipos en liga: {len(teams)}")

    # 2. Get all owned players and collect real team IDs
    print("\n[2] Obteniendo plantillas de todos los equipos...")
    owned_player_ids = set()
    owned_by_user = defaultdict(list)
    real_team_ids = {}

    for team in teams:
        team_id = team.get("teamid") or team.get("_id")
        team_userid = team.get("userid", "")
        team_name = team.get("teamname", "???")
        if not team_id:
            continue
        try:
            roster = get_roster(token, userid, team_id)
            for p in roster:
                pid = p.get("id", "")
                if pid:
                    owned_player_ids.add(pid)
                    owned_by_user[team_userid].append(p.get("name", ""))
                tid = p.get("teamId", "")
                tname = p.get("team", "")
                if tid and tname:
                    real_team_ids[tid] = tname
            print(f"    {team_name}: {len(roster)} jugadores")
        except Exception as e:
            print(f"    {team_name}: ERROR - {e}")
        time.sleep(0.3)

    print(f"    Total jugadores en plantillas: {len(owned_player_ids)}")
    print(f"    Equipos reales detectados: {len(real_team_ids)}")

    # 3. Get ALL players from every real LaLiga team
    print("\n[3] Obteniendo TODOS los jugadores por equipo real (/1/team/players)...")
    all_players_dict = get_all_team_players(token, userid, real_team_ids)
    print(f"    Total jugadores de equipos reales: {len(all_players_dict)}")

    # 3b. Enrich with ranking stats (average, rating, etc.)
    print("\n[3b] Enriqueciendo con datos del ranking...")
    all_players_dict = enrich_with_ranking(token, userid, all_players_dict)
    all_players = list(all_players_dict.values())
    print(f"    Total jugadores combinados: {len(all_players)}")

    # 4. Filter and score free players
    print("\n[4] Filtrando jugadores libres y calculando scores...")
    free_players = []
    for p in all_players:
        pid = p.get("id", "")
        if pid in owned_player_ids:
            continue
        score = compute_draft_score(p, owned_player_ids)
        if score is not None and score > 0:
            free_players.append({**p, "_draft_score": score})

    free_players.sort(key=lambda x: x["_draft_score"], reverse=True)
    print(f"    Jugadores libres con score > 0: {len(free_players)}")

    # 5. Get detailed match data for top 30 free players
    print("\n[5] Obteniendo stats detalladas de los top 30...")
    top_details = {}
    for p in free_players[:30]:
        pid = p.get("id", "")
        pname = p.get("name", "")
        detail = get_player_matches(token, userid, pid)
        if detail:
            top_details[pid] = detail
            matches = detail.get("matches", [])
            print(f"    {pname}: {len(matches)} partidos detallados")
        time.sleep(0.3)

    # 6. Print rankings by position
    print("\n" + "=" * 100)
    print("RANKING GENERAL — TOP 50 JUGADORES LIBRES")
    print("=" * 100)
    print(f"\n{'#':>3} {'Jugador':25s} {'Pos':4s} {'Equipo':18s} {'Pts':>5s} {'Media':>6s} {'Ult5':>6s} "
          f"{'Partidos':>8s} {'Valor':>14s} {'Estado':>10s} {'Score':>7s}")
    print("-" * 115)

    for i, p in enumerate(free_players[:50], 1):
        avg = p.get("average", {}) or {}
        pos = ROLE_MAP.get(p.get("role", ""), "???")
        status_str = format_status(p.get("status", ""))
        value = p.get("value", 0) or 0
        average = avg.get("average", 0) or 0
        avg_last5 = avg.get("averageLastFive", 0) or 0
        matches = avg.get("matches", 0) or 0

        print(f"{i:>3} {p['name']:25s} {pos:4s} {p.get('team', ''):18s} "
              f"{p.get('points', 0):>5} {average:>6.1f} {avg_last5:>6.1f} "
              f"{matches:>8} {value:>14,} {status_str:>10s} {p['_draft_score']:>7.1f}")

    # 7. Print by position
    for role_name, role_code in [("PORTEROS", "POR"), ("DEFENSAS", "DEF"),
                                  ("CENTROCAMPISTAS", "CEN"), ("DELANTEROS", "DEL")]:
        role_key = {v: k for k, v in ROLE_MAP.items()}.get(role_code, "")
        role_players = [p for p in free_players if p.get("role") == role_key]

        print(f"\n{'=' * 100}")
        print(f"TOP 15 {role_name} LIBRES")
        print(f"{'=' * 100}")
        print(f"\n{'#':>3} {'Jugador':25s} {'Equipo':18s} {'Pts':>5s} {'Media':>6s} {'Ult5':>6s} "
              f"{'Partidos':>8s} {'Valor':>14s} {'Estado':>10s} {'Score':>7s}")
        print("-" * 105)

        for i, p in enumerate(role_players[:15], 1):
            avg = p.get("average", {}) or {}
            status_str = format_status(p.get("status", ""))
            value = p.get("value", 0) or 0
            average = avg.get("average", 0) or 0
            avg_last5 = avg.get("averageLastFive", 0) or 0
            matches = avg.get("matches", 0) or 0

            print(f"{i:>3} {p['name']:25s} {p.get('team', ''):18s} "
                  f"{p.get('points', 0):>5} {average:>6.1f} {avg_last5:>6.1f} "
                  f"{matches:>8} {value:>14,} {status_str:>10s} {p['_draft_score']:>7.1f}")

    # 8. Best value picks (high score, low price)
    print(f"\n{'=' * 100}")
    print("MEJORES CHOLLOS — Score alto, precio bajo (< 10M)")
    print(f"{'=' * 100}")
    bargains = [p for p in free_players if (p.get("value", 0) or 0) < 10_000_000
                and p.get("status", "") not in ("injured", "suspended")]
    print(f"\n{'#':>3} {'Jugador':25s} {'Pos':4s} {'Equipo':18s} {'Pts':>5s} {'Media':>6s} "
          f"{'Valor':>14s} {'Score':>7s}")
    print("-" * 90)
    for i, p in enumerate(bargains[:20], 1):
        avg = p.get("average", {}) or {}
        pos = ROLE_MAP.get(p.get("role", ""), "???")
        value = p.get("value", 0) or 0
        average = avg.get("average", 0) or 0
        print(f"{i:>3} {p['name']:25s} {pos:4s} {p.get('team', ''):18s} "
              f"{p.get('points', 0):>5} {average:>6.1f} "
              f"{value:>14,} {p['_draft_score']:>7.1f}")

    # 9. Top 10 detailed match breakdown
    print(f"\n{'=' * 100}")
    print("DETALLE PARTIDOS — TOP 10 JUGADORES LIBRES")
    print(f"{'=' * 100}")

    for p in free_players[:10]:
        pid = p.get("id", "")
        pname = p.get("name", "")
        detail = top_details.get(pid, {})
        matches = detail.get("matches", [])

        avg = p.get("average", {}) or {}
        pos = ROLE_MAP.get(p.get("role", ""), "???")
        value = p.get("value", 0) or 0
        status_str = format_status(p.get("status", ""))

        print(f"\n  --- {pname} ({pos}) | {p.get('team', '')} | "
              f"Valor: {value:,} | Pts: {p.get('points', 0)} | "
              f"Media: {avg.get('average', 0):.1f} | {status_str} | "
              f"Score: {p['_draft_score']:.1f} ---")

        if matches:
            # Show last matches with points
            for m in matches[:10]:
                home_team = m.get("h", {}).get("name", "???")
                away_team = m.get("a", {}).get("name", "???")
                home_score = m.get("h", {}).get("score", "?")
                away_score = m.get("a", {}).get("score", "?")

                # Get player points from this match
                ps_data = m.get("ps", {})
                po_list = ps_data.get("po", []) if isinstance(ps_data, dict) else []
                match_points = 0
                match_goals = 0
                for po in po_list:
                    if isinstance(po, dict):
                        match_points += po.get("p", 0)
                        match_goals += po.get("g", 0)

                date = m.get("date", m.get("d", ""))[:10] if m.get("date") or m.get("d") else ""
                print(f"    {date:10s} | {home_team:18s} {home_score}-{away_score} {away_team:18s} "
                      f"| Pts: {match_points:>3} | Goles: {match_goals}")
        else:
            print("    (sin datos de partidos)")

    # 10. Summary stats
    print(f"\n{'=' * 100}")
    print("RESUMEN")
    print(f"{'=' * 100}")
    print(f"  Total jugadores en ranking: {len(all_players)}")
    print(f"  Jugadores en plantillas:    {len(owned_player_ids)}")
    print(f"  Jugadores libres:           {len(free_players)}")

    by_pos = defaultdict(int)
    for p in free_players:
        pos = ROLE_MAP.get(p.get("role", ""), "???")
        by_pos[pos] += 1
    for pos in ["POR", "DEF", "CEN", "DEL"]:
        print(f"    {pos}: {by_pos.get(pos, 0)} libres")

    injured = sum(1 for p in free_players if p.get("status") == "injured")
    doubt = sum(1 for p in free_players if p.get("status") == "doubt")
    print(f"  Lesionados: {injured} | Dudas: {doubt}")

    print("\n=== DRAFT RANKING COMPLETADO ===")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(run())
    except Exception as e:
        print(f"\nERROR: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)
