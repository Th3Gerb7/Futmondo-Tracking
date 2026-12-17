"""Draft Ranking: comprehensive ranking of free players for a league draft.

Uses /5/league/championshipplayers to get ALL players in one call.
Players with computer=True are free (owned by Futmondo).
Ranks free players by composite score based on points, averages, form, and value.
"""

import sys
import json
import time
from collections import defaultdict
from src.futmondo_api import login, get_teams, get_roster, _post, _get_session, BASE_URL
from src.config import CHAMPIONSHIP_ID


def raw_post(path, token, userid, query):
    body = {
        "header": {"token": token, "userid": userid},
        "query": query,
        "answer": {},
    }
    resp = _get_session().post(f"{BASE_URL}{path}", json=body, timeout=120)
    resp.raise_for_status()
    return resp.json()


def get_all_championship_players(token, userid):
    """Get ALL players via /5/league/championshipplayers — one call, all data."""
    full = raw_post("/5/league/championshipplayers", token, userid, {
        "championshipId": CHAMPIONSHIP_ID,
    })
    answer = full.get("answer", {})
    players = answer if isinstance(answer, list) else answer.get("players", [])
    if not players and isinstance(answer, dict):
        for key in answer:
            val = answer[key]
            if isinstance(val, list) and len(val) > 10:
                players = val
                break
    return players


def get_player_matches(token, userid, player_id):
    try:
        full = raw_post("/2/player/matches", token, userid, {
            "championshipId": CHAMPIONSHIP_ID,
            "playerId": player_id,
        })
        return full.get("answer", {})
    except Exception:
        return {}


def compute_draft_score(player):
    points = player.get("points", 0) or 0
    value = player.get("value", 0) or 0
    avg_data = player.get("average", {}) or {}

    average = 0
    avg_last5 = 0
    matches = 0

    if isinstance(avg_data, dict):
        avg_val = avg_data.get("average", 0)
        average = float(avg_val) if avg_val else 0
        al5 = avg_data.get("averageLastFive", 0)
        avg_last5 = float(al5) if al5 else 0
        matches = int(avg_data.get("matches", 0) or 0)

    status = player.get("status", "")
    rating = player.get("rating", 0) or 0
    fitness = []
    if isinstance(avg_data, dict):
        fitness = avg_data.get("fitness", []) or []

    score = 0.0

    # 1. Points (40%) — total accumulated points
    score += points * 0.40

    # 2. Average per match (25%) — consistency
    if matches >= 3:
        score += average * 15 * 0.25
    elif matches > 0:
        score += average * 10 * 0.25

    # 3. Recent form — last 5 matches average (20%)
    if avg_last5 > 0:
        score += avg_last5 * 15 * 0.20
    elif average > 0:
        score += average * 10 * 0.20

    # 4. Value efficiency (10%) — points per million
    if value > 0 and points > 0:
        pts_per_million = points / (value / 1_000_000)
        score += min(pts_per_million * 2, 50) * 0.10

    # 5. Fitness trend bonus (5%) — based on recent fitness scores
    if fitness and len(fitness) >= 3:
        recent_fitness = fitness[-3:]
        avg_fitness = sum(recent_fitness) / len(recent_fitness)
        if avg_fitness >= 7:
            score *= 1.08
        elif avg_fitness >= 5:
            score *= 1.03

    # 6. Status penalty
    if status == "injured":
        score *= 0.3
    elif status == "doubt":
        score *= 0.7
    elif status in ("suspended", "yellowcard"):
        score *= 0.85

    # 7. Matches played bonus (reliability)
    if matches >= 12:
        score *= 1.20
    elif matches >= 8:
        score *= 1.10
    elif matches >= 5:
        score *= 1.05
    elif matches == 0:
        score *= 0.5

    # 8. Rating bonus
    if rating >= 8:
        score *= 1.10
    elif rating >= 6:
        score *= 1.05

    return round(score, 1)


ROLE_MAP = {
    "portero": "POR",
    "defensa": "DEF",
    "centrocampista": "CEN",
    "delantero": "DEL",
}

STATUS_MAP = {
    "injured": "LESIONADO",
    "doubt": "DUDA",
    "suspended": "SANCIONADO",
    "yellowcard": "AMARILLA",
}


def format_status(status):
    return STATUS_MAP.get(status, "OK")


def run():
    print("=" * 110)
    print("DRAFT RANKING — JUGADORES LIBRES FUTMONDO")
    print("=" * 110)

    # 1. Login
    print("\n[1] Login...")
    token, userid = login()

    # 2. Get ALL championship players in one call
    print("\n[2] Obteniendo TODOS los jugadores del campeonato (/5/league/championshipplayers)...")
    all_players = get_all_championship_players(token, userid)
    print(f"    Total jugadores recibidos: {len(all_players)}")

    if not all_players:
        print("    ERROR: No se recibieron jugadores. Abortando.")
        return 1

    # Analyze the data structure
    sample = all_players[0] if all_players else {}
    print(f"    Campos del primer jugador: {list(sample.keys())[:20]}")
    computer_count = sum(1 for p in all_players if p.get("computer") is True)
    owned_count = sum(1 for p in all_players if p.get("computer") is False)
    print(f"    computer=True (libres): {computer_count}")
    print(f"    computer=False (con dueño): {owned_count}")

    # 3. Get league teams for context
    print("\n[3] Obteniendo datos de liga (equipos y propietarios)...")
    teams = get_teams(token, userid)
    print(f"    Equipos en liga: {len(teams)}")

    team_names = {}
    for t in teams:
        tid = t.get("userid", "")
        tname = t.get("teamname", t.get("name", "???"))
        if tid:
            team_names[tid] = tname

    # Get rosters to know who owns each player
    owned_map = {}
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
                    owned_map[pid] = team_name
        except Exception:
            pass
        time.sleep(0.2)
    print(f"    Jugadores mapeados a propietarios: {len(owned_map)}")

    # 4. Separate free vs owned players
    print("\n[4] Clasificando jugadores...")
    free_players = []
    owned_players = []
    for p in all_players:
        pid = p.get("id", "")
        is_free = p.get("computer") is True
        in_roster = pid in owned_map

        if is_free and not in_roster:
            score = compute_draft_score(p)
            if score > 0:
                free_players.append({**p, "_draft_score": score})
        else:
            owned_players.append(p)

    free_players.sort(key=lambda x: x["_draft_score"], reverse=True)
    print(f"    Jugadores libres (computer=True): {len(free_players)}")
    print(f"    Jugadores con dueño: {len(owned_players)}")

    # PLAYER SEARCH: look up specific players in the full list
    search_names = ["huijsen"]
    print("\n[BUSQUEDA] Buscando jugadores específicos en TODOS los datos...")
    for sname in search_names:
        found = [p for p in all_players if sname.lower() in p.get("name", "").lower()]
        if found:
            for p in found:
                pid = p.get("id", "")
                is_comp = p.get("computer")
                owner_team = p.get("userteam", "")
                owner_id = p.get("userteamId", "")
                avg_obj = p.get("average", {}) or {}
                avg_val = avg_obj.get("average", 0) if isinstance(avg_obj, dict) else 0
                avg_last5 = avg_obj.get("averageLastFive", 0) if isinstance(avg_obj, dict) else 0
                avg_home = avg_obj.get("homeAverage", 0) if isinstance(avg_obj, dict) else 0
                avg_away = avg_obj.get("awayAverage", 0) if isinstance(avg_obj, dict) else 0
                matches = avg_obj.get("matches", 0) if isinstance(avg_obj, dict) else 0
                total_pts = avg_obj.get("total", 0) if isinstance(avg_obj, dict) else 0
                score = compute_draft_score(p)
                owner_name = owned_map.get(pid, owner_team or "???")
                print(f"    ENCONTRADO: {p.get('name')}")
                print(f"      ID: {pid}")
                print(f"      computer: {is_comp} ({'LIBRE' if is_comp else 'CON DUEÑO'})")
                print(f"      Propietario equipo: {owner_name} (userteamId: {owner_id})")
                print(f"      Posición: {p.get('role', '?')} / {p.get('role2', '?')}")
                print(f"      Equipo real: {p.get('team', '?')}")
                print(f"      Valor: {p.get('value', 0):,.0f}")
                print(f"      Puntos totales: {total_pts}")
                print(f"      Media general: {avg_val}")
                print(f"      Media últimos 5: {avg_last5}")
                print(f"      Media local: {avg_home} / visitante: {avg_away}")
                print(f"      Partidos jugados: {matches}")
                print(f"      Puntuación: {p.get('points', 0)}")
                print(f"      Rating: {p.get('rating', 0)}")
                print(f"      Status: {p.get('status', 'ok')}")
                print(f"      Draft Score (calculado): {score}")
                print(f"      Slug: {p.get('slug', '')}")
        else:
            print(f"    '{sname}': NO encontrado en los {len(all_players)} jugadores del campeonato")

    # Count by position
    by_pos_free = defaultdict(int)
    by_pos_owned = defaultdict(int)
    for p in free_players:
        by_pos_free[p.get("role", "?")] += 1
    for p in owned_players:
        by_pos_owned[p.get("role", "?")] += 1

    for role in ["portero", "defensa", "centrocampista", "delantero"]:
        code = ROLE_MAP.get(role, role)
        print(f"      {code}: {by_pos_free.get(role, 0)} libres / {by_pos_owned.get(role, 0)} con dueño")

    # 5. Get detailed match data for top 20
    print("\n[5] Obteniendo stats detalladas de los top 20...")
    top_details = {}
    for p in free_players[:20]:
        pid = p.get("id", "")
        pname = p.get("name", "")
        detail = get_player_matches(token, userid, pid)
        if detail:
            top_details[pid] = detail
            matches = detail.get("matches", [])
            print(f"    {pname}: {len(matches)} partidos detallados")
        time.sleep(0.3)

    # =========================================================================
    # OUTPUT
    # =========================================================================

    # 6. General ranking top 50
    print("\n" + "=" * 120)
    print("RANKING GENERAL — TOP 50 JUGADORES LIBRES")
    print("=" * 120)
    print(f"\n{'#':>3} {'Jugador':25s} {'Pos':4s} {'Equipo':18s} {'Pts':>5s} {'Media':>6s} "
          f"{'Ult5':>6s} {'Partidos':>8s} {'Valor':>14s} {'Estado':>10s} {'Score':>7s}")
    print("-" * 120)

    for i, p in enumerate(free_players[:50], 1):
        avg = p.get("average", {}) or {}
        pos = ROLE_MAP.get(p.get("role", ""), "???")
        status_str = format_status(p.get("status", ""))
        value = p.get("value", 0) or 0
        average = float(avg.get("average", 0) or 0)
        avg_last5 = float(avg.get("averageLastFive", 0) or 0)
        matches = int(avg.get("matches", 0) or 0)

        print(f"{i:>3} {p.get('name', ''):25s} {pos:4s} {p.get('team', ''):18s} "
              f"{p.get('points', 0):>5} {average:>6.2f} {avg_last5:>6.2f} "
              f"{matches:>8} {value:>14,} {status_str:>10s} {p['_draft_score']:>7.1f}")

    # 7. By position
    for role_name, role_code in [("PORTEROS", "POR"), ("DEFENSAS", "DEF"),
                                  ("CENTROCAMPISTAS", "CEN"), ("DELANTEROS", "DEL")]:
        role_key = {v: k for k, v in ROLE_MAP.items()}.get(role_code, "")
        role_players = [p for p in free_players if p.get("role") == role_key]

        print(f"\n{'=' * 120}")
        print(f"TOP 15 {role_name} LIBRES")
        print(f"{'=' * 120}")
        print(f"\n{'#':>3} {'Jugador':25s} {'Equipo':18s} {'Pts':>5s} {'Media':>6s} {'Ult5':>6s} "
              f"{'CasaAvg':>8s} {'FueraAvg':>9s} {'Partidos':>8s} {'Valor':>14s} {'Estado':>10s} {'Score':>7s}")
        print("-" * 130)

        for i, p in enumerate(role_players[:15], 1):
            avg = p.get("average", {}) or {}
            status_str = format_status(p.get("status", ""))
            value = p.get("value", 0) or 0
            average = float(avg.get("average", 0) or 0)
            avg_last5 = float(avg.get("averageLastFive", 0) or 0)
            home_avg = float(avg.get("homeAverage", 0) or 0)
            away_avg = float(avg.get("awayAverage", 0) or 0)
            matches = int(avg.get("matches", 0) or 0)

            print(f"{i:>3} {p.get('name', ''):25s} {p.get('team', ''):18s} "
                  f"{p.get('points', 0):>5} {average:>6.2f} {avg_last5:>6.2f} "
                  f"{home_avg:>8.2f} {away_avg:>9.2f} "
                  f"{matches:>8} {value:>14,} {status_str:>10s} {p['_draft_score']:>7.1f}")

    # 8. Best value picks
    print(f"\n{'=' * 120}")
    print("MEJORES CHOLLOS — Score alto, precio bajo (< 10M)")
    print(f"{'=' * 120}")
    bargains = [p for p in free_players if (p.get("value", 0) or 0) < 10_000_000
                and p.get("status", "") not in ("injured", "suspended")]
    print(f"\n{'#':>3} {'Jugador':25s} {'Pos':4s} {'Equipo':18s} {'Pts':>5s} {'Media':>6s} "
          f"{'Valor':>14s} {'Score':>7s}")
    print("-" * 95)
    for i, p in enumerate(bargains[:20], 1):
        avg = p.get("average", {}) or {}
        pos = ROLE_MAP.get(p.get("role", ""), "???")
        value = p.get("value", 0) or 0
        average = float(avg.get("average", 0) or 0)
        print(f"{i:>3} {p.get('name', ''):25s} {pos:4s} {p.get('team', ''):18s} "
              f"{p.get('points', 0):>5} {average:>6.2f} "
              f"{value:>14,} {p['_draft_score']:>7.1f}")

    # 9. Top 10 detailed match breakdown
    print(f"\n{'=' * 120}")
    print("DETALLE PARTIDOS — TOP 10 JUGADORES LIBRES")
    print(f"{'=' * 120}")

    for p in free_players[:10]:
        pid = p.get("id", "")
        pname = p.get("name", "")
        detail = top_details.get(pid, {})
        matches_list = detail.get("matches", [])

        avg = p.get("average", {}) or {}
        pos = ROLE_MAP.get(p.get("role", ""), "???")
        value = p.get("value", 0) or 0
        status_str = format_status(p.get("status", ""))
        fitness = avg.get("fitness", []) if isinstance(avg, dict) else []

        print(f"\n  --- {pname} ({pos}) | {p.get('team', '')} | "
              f"Valor: {value:,} | Pts: {p.get('points', 0)} | "
              f"Media: {float(avg.get('average', 0) or 0):.2f} | "
              f"Ult5: {float(avg.get('averageLastFive', 0) or 0):.2f} | "
              f"Casa: {float(avg.get('homeAverage', 0) or 0):.2f} | "
              f"Fuera: {float(avg.get('awayAverage', 0) or 0):.2f} | "
              f"{status_str} | Score: {p['_draft_score']:.1f} ---")

        if fitness:
            print(f"    Fitness (últimas jornadas): {fitness}")

        if matches_list:
            for m in matches_list[:10]:
                home_team = m.get("h", {}).get("name", "???")
                away_team = m.get("a", {}).get("name", "???")
                home_score = m.get("h", {}).get("score", "?")
                away_score = m.get("a", {}).get("score", "?")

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

    # 10. Summary
    print(f"\n{'=' * 120}")
    print("RESUMEN")
    print(f"{'=' * 120}")
    print(f"  Total jugadores campeonato: {len(all_players)}")
    print(f"  Jugadores libres (computer=True): {len(free_players)}")
    print(f"  Jugadores con dueño: {len(owned_players)}")

    for role in ["portero", "defensa", "centrocampista", "delantero"]:
        code = ROLE_MAP.get(role, role)
        count = sum(1 for p in free_players if p.get("role") == role)
        print(f"    {code}: {count} libres")

    injured = sum(1 for p in free_players if p.get("status") == "injured")
    doubt = sum(1 for p in free_players if p.get("status") == "doubt")
    suspended = sum(1 for p in free_players if p.get("status") == "suspended")
    yellow = sum(1 for p in free_players if p.get("status") == "yellowcard")
    print(f"  Lesionados: {injured} | Dudas: {doubt} | Sancionados: {suspended} | Amarillas: {yellow}")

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
