"""Loader data FM27: single-pass fmsave bundle, CSV normalizer, demo data, & scanner."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any

import pandas as pd
import streamlit as st

try:
    import fmsave

    FMSAVE_AVAILABLE = True
except ImportError:
    FMSAVE_AVAILABLE = False

from fm27.config import (
    _format_positions,
    _format_team_label,
    _normalize_position_group,
    _resolve_competition_name,
    _safe_getattr,
)

def normalize_csv_dataframe(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Normalisasi CSV hasil export `fmsave export` agar cocok dengan skema analyzer."""
    df = raw_df.copy()
    df.columns = [c.strip().lower().replace(".", "_") for c in df.columns]

    rename_candidates = {
        "ability_current": "ca",
        "current_ability": "ca",
        "ability_potential": "pa",
        "potential_ability": "pa",
        "contract_wage": "wage_pw",
        "wage": "wage_pw",
        "contract_end": "contract_expires",
        "contract_expires": "contract_expires",
        "natural_positions": "position",
        "positions_natural_summary": "position",
        "positions_best": "position",
        "transfer_value": "market_value",
        "market_value": "market_value",
        "value": "market_value",
    }
    for old_col, new_col in rename_candidates.items():
        if old_col in df.columns and new_col not in df.columns:
            df[new_col] = df[old_col]

    # Bersihkan prefix "attributes_" jika berasal dari flatten fmsave
    df.columns = [c.replace("attributes_", "") for c in df.columns]

    for required, default in [
        ("name", "Unknown"),
        ("age", 0),
        ("position", ""),
        ("ca", 0),
        ("pa", 0),
        ("wage_pw", 0.0),
        ("contract_expires", ""),
        ("market_value", 0.0),
    ]:
        if required not in df.columns:
            df[required] = default

    df["age"] = pd.to_numeric(df["age"], errors="coerce").fillna(0).astype(int)
    df["ca"] = pd.to_numeric(df["ca"], errors="coerce").fillna(0).astype(int)
    df["pa"] = pd.to_numeric(df["pa"], errors="coerce").fillna(0).astype(int)
    df["wage_pw"] = pd.to_numeric(df["wage_pw"], errors="coerce").fillna(0.0)
    if "team_slot" in df.columns:
        df["team_slot"] = pd.to_numeric(df["team_slot"], errors="coerce")
    else:
        df["team_slot"] = pd.NA
    df["team"] = df["team_slot"].apply(_format_team_label)
    df["pos_group"] = df["position"].apply(_normalize_position_group)
    df["headroom"] = df["pa"] - df["ca"]
    return df


def build_demo_squad() -> pd.DataFrame:
    """Data skuad contoh untuk mencoba fitur analisis sebelum memuat file .fm."""
    demo_rows = [
        {"name": "Raka Pratama", "age": 27, "position": "GK", "ca": 142, "pa": 145, "wage_pw": 45000, "contract_expires": "2029-06-30", "reflexes": 16, "one_on_ones": 15, "handling": 14, "command_of_area": 14, "passing": 12, "decisions": 14, "agility": 14, "consistency": 15, "important_matches": 14, "injury_proneness": 6, "versatility": 8, "dirtiness": 5},
        {"name": "Bagas Nugroho", "age": 19, "position": "GK", "ca": 110, "pa": 152, "wage_pw": 6500, "contract_expires": "2030-06-30", "reflexes": 13, "one_on_ones": 12, "handling": 12, "command_of_area": 11, "passing": 11, "decisions": 11, "agility": 14, "consistency": 11, "important_matches": 12, "injury_proneness": 7, "versatility": 7, "dirtiness": 6},
        {"name": "Mateo Silva", "age": 25, "position": "D (C)", "ca": 148, "pa": 154, "wage_pw": 62000, "contract_expires": "2028-06-30", "tackling": 16, "marking": 15, "heading": 15, "positioning": 15, "composure": 14, "passing": 14, "decisions": 15, "pace": 14, "jumping_reach": 15, "consistency": 16, "important_matches": 15, "injury_proneness": 8, "versatility": 13, "dirtiness": 11},
        {"name": "Jonas Lindqvist", "age": 30, "position": "D (C)", "ca": 138, "pa": 140, "wage_pw": 55000, "contract_expires": "2027-06-30", "tackling": 15, "marking": 15, "heading": 16, "positioning": 16, "composure": 14, "passing": 11, "decisions": 15, "pace": 11, "jumping_reach": 16, "consistency": 13, "important_matches": 13, "injury_proneness": 14, "versatility": 10, "dirtiness": 13},
        {"name": "Fajar Ramadhan", "age": 20, "position": "D/WB (R)", "ca": 124, "pa": 162, "wage_pw": 14000, "contract_expires": "2030-06-30", "stamina": 15, "work_rate": 15, "pace": 16, "acceleration": 16, "crossing": 13, "tackling": 13, "dribbling": 14, "off_the_ball": 13, "consistency": 12, "important_matches": 13, "injury_proneness": 9, "versatility": 15, "dirtiness": 9},
        {"name": "Lucas Moreau", "age": 26, "position": "D/WB (L)", "ca": 141, "pa": 146, "wage_pw": 48000, "contract_expires": "2028-06-30", "stamina": 16, "work_rate": 15, "pace": 15, "acceleration": 15, "crossing": 15, "tackling": 14, "dribbling": 14, "off_the_ball": 14, "consistency": 14, "important_matches": 13, "injury_proneness": 10, "versatility": 14, "dirtiness": 10},
        {"name": "Declan Hayes", "age": 28, "position": "DM, M (C)", "ca": 151, "pa": 153, "wage_pw": 85000, "contract_expires": "2029-06-30", "passing": 16, "vision": 16, "decisions": 16, "composure": 15, "first_touch": 15, "technique": 15, "positioning": 15, "tackling": 14, "stamina": 15, "work_rate": 15, "consistency": 16, "important_matches": 16, "injury_proneness": 7, "versatility": 14, "dirtiness": 12},
        {"name": "Kenji Takahashi", "age": 22, "position": "M (C)", "ca": 139, "pa": 158, "wage_pw": 32000, "contract_expires": "2030-06-30", "stamina": 16, "work_rate": 16, "passing": 15, "tackling": 13, "off_the_ball": 14, "decisions": 14, "dribbling": 14, "finishing": 12, "consistency": 14, "important_matches": 15, "injury_proneness": 6, "versatility": 16, "dirtiness": 8},
        {"name": "Naufal Hakim", "age": 18, "position": "AM (C)", "ca": 116, "pa": 168, "wage_pw": 5000, "contract_expires": "2029-06-30", "passing": 14, "vision": 15, "decisions": 13, "composure": 13, "first_touch": 15, "technique": 15, "dribbling": 15, "off_the_ball": 14, "consistency": 11, "important_matches": 14, "injury_proneness": 8, "versatility": 13, "dirtiness": 6},
        {"name": "Rafael Costa", "age": 24, "position": "AM (RL)", "ca": 149, "pa": 156, "wage_pw": 72000, "contract_expires": "2029-06-30", "dribbling": 16, "finishing": 15, "pace": 16, "acceleration": 16, "off_the_ball": 15, "technique": 16, "first_touch": 15, "composure": 14, "consistency": 14, "important_matches": 15, "injury_proneness": 13, "versatility": 15, "dirtiness": 10},
        {"name": "Viktor Novak", "age": 29, "position": "AM (L), ST (C)", "ca": 143, "pa": 145, "wage_pw": 68000, "contract_expires": "2027-06-30", "dribbling": 14, "finishing": 15, "pace": 14, "acceleration": 14, "off_the_ball": 15, "technique": 14, "first_touch": 14, "composure": 15, "consistency": 12, "important_matches": 11, "injury_proneness": 15, "versatility": 12, "dirtiness": 14},
        {"name": "Andi Wijaya", "age": 21, "position": "ST (C)", "ca": 136, "pa": 164, "wage_pw": 26000, "contract_expires": "2030-06-30", "finishing": 15, "off_the_ball": 15, "pace": 16, "acceleration": 16, "composure": 14, "dribbling": 14, "first_touch": 14, "anticipation": 14, "consistency": 13, "important_matches": 15, "injury_proneness": 8, "versatility": 11, "dirtiness": 9},
    ]
    df = pd.DataFrame(demo_rows).fillna(11)
    df["team_slot"] = 0
    df["team"] = "Tim Utama"
    df["pos_group"] = df["position"].apply(_normalize_position_group)
    df["headroom"] = df["pa"] - df["ca"]
    return df

def scan_market_targets_from_fmsave(
    save_path: str,
    own_club_uid: int | None,
    pos_group: str,
    min_ca: int,
    max_age: int,
    max_value_m: float,
    mode: str = "buy",
) -> pd.DataFrame:
    """Scan database pemain klub lain di file .fm untuk menemukan target beli / pinjam masuk."""
    if not FMSAVE_AVAILABLE or not save_path or not os.path.exists(save_path):
        return pd.DataFrame()

    max_value = float(max_value_m) * 1_000_000.0
    rows: list[dict[str, Any]] = []
    with fmsave.open(save_path) as career_save:
        for p in career_save.players():
            p_club_uid = _safe_getattr(p, "club_uid")
            if own_club_uid is not None and p_club_uid == own_club_uid:
                continue

            age = int(_safe_getattr(p, "age", 0) or 0)
            if age <= 0 or age > max_age:
                continue

            ca = int(_safe_getattr(p, "ability.current", 0) or 0)
            pa = int(_safe_getattr(p, "ability.potential", 0) or 0)
            if ca < min_ca:
                continue

            pos_raw = _format_positions(p)
            if _normalize_position_group(pos_raw) != pos_group:
                continue

            val = float(_safe_getattr(p, "transfer_value", 0) or 0)
            on_loan = bool(_safe_getattr(p, "on_loan", False) or False)
            wage = float(_safe_getattr(p, "contract.wage", 0) or 0)
            contract_end = str(_safe_getattr(p, "contract.end", "") or "")
            club_name = str(_safe_getattr(p, "club_name", "Free Agent") or "Free Agent")

            if mode == "buy":
                if max_value > 0 and val > max_value:
                    continue
            elif mode == "loan_in":
                if on_loan or p_club_uid is None:
                    continue
                if age > 25 and (pa - ca) < 5:
                    continue

            rows.append(
                {
                    "name": str(_safe_getattr(p, "name", "Unknown") or "Unknown"),
                    "club": club_name,
                    "position": pos_raw,
                    "age": age,
                    "ca": ca,
                    "pa": pa,
                    "headroom": pa - ca,
                    "market_value": val,
                    "wage_pw": wage,
                    "contract_expires": contract_end,
                }
            )

    if not rows:
        return pd.DataFrame()

    df_targets = pd.DataFrame(rows)
    if mode == "loan_in":
        df_targets = df_targets.sort_values(["pa", "ca"], ascending=False).head(15)
    else:
        df_targets = df_targets.sort_values(["ca", "pa"], ascending=False).head(15)
    return df_targets

def build_demo_season_stats() -> pd.DataFrame:
    """Statistik performa musim contoh untuk mode Data Demo."""
    demo_stats = [
        {"name": "Rafael Costa", "apps": 26, "starts": 24, "subs": 2, "minutes": 2120, "avg_rating": 7.58, "goals": 14, "assists": 9, "xg": 11.4, "xa": 7.8, "potm": 6, "key_passes": 52, "tackles": 18, "interceptions": 14, "clean_sheets": 0, "yellow_cards": 3, "red_cards": 0, "mistakes": 0},
        {"name": "Andi Wijaya", "apps": 24, "starts": 20, "subs": 4, "minutes": 1840, "avg_rating": 7.34, "goals": 16, "assists": 4, "xg": 14.9, "xa": 3.5, "potm": 5, "key_passes": 24, "tackles": 10, "interceptions": 6, "clean_sheets": 0, "yellow_cards": 2, "red_cards": 0, "mistakes": 0},
        {"name": "Declan Hayes", "apps": 28, "starts": 27, "subs": 1, "minutes": 2410, "avg_rating": 7.45, "goals": 4, "assists": 11, "xg": 3.2, "xa": 9.4, "potm": 4, "key_passes": 68, "tackles": 74, "interceptions": 59, "clean_sheets": 0, "yellow_cards": 6, "red_cards": 0, "mistakes": 1},
        {"name": "Mateo Silva", "apps": 27, "starts": 27, "subs": 0, "minutes": 2430, "avg_rating": 7.31, "goals": 3, "assists": 1, "xg": 2.4, "xa": 0.9, "potm": 3, "key_passes": 11, "tackles": 62, "interceptions": 54, "clean_sheets": 12, "yellow_cards": 5, "red_cards": 0, "mistakes": 0},
        {"name": "Kenji Takahashi", "apps": 25, "starts": 21, "subs": 4, "minutes": 1890, "avg_rating": 7.22, "goals": 6, "assists": 7, "xg": 5.1, "xa": 6.2, "potm": 2, "key_passes": 44, "tackles": 51, "interceptions": 39, "clean_sheets": 0, "yellow_cards": 4, "red_cards": 0, "mistakes": 0},
        {"name": "Raka Pratama", "apps": 28, "starts": 28, "subs": 0, "minutes": 2520, "avg_rating": 7.18, "goals": 0, "assists": 0, "xg": 0.0, "xa": 0.1, "potm": 2, "key_passes": 2, "tackles": 0, "interceptions": 4, "clean_sheets": 13, "yellow_cards": 1, "red_cards": 0, "mistakes": 1},
        {"name": "Lucas Moreau", "apps": 23, "starts": 22, "subs": 1, "minutes": 1950, "avg_rating": 7.14, "goals": 1, "assists": 6, "xg": 1.1, "xa": 5.4, "potm": 1, "key_passes": 37, "tackles": 48, "interceptions": 33, "clean_sheets": 10, "yellow_cards": 4, "red_cards": 0, "mistakes": 1},
        {"name": "Viktor Novak", "apps": 19, "starts": 12, "subs": 7, "minutes": 1140, "avg_rating": 6.78, "goals": 5, "assists": 3, "xg": 7.8, "xa": 2.9, "potm": 1, "key_passes": 19, "tackles": 9, "interceptions": 7, "clean_sheets": 0, "yellow_cards": 3, "red_cards": 0, "mistakes": 0},
        {"name": "Jonas Lindqvist", "apps": 18, "starts": 16, "subs": 2, "minutes": 1410, "avg_rating": 6.82, "goals": 1, "assists": 0, "xg": 1.6, "xa": 0.3, "potm": 0, "key_passes": 4, "tackles": 34, "interceptions": 28, "clean_sheets": 6, "yellow_cards": 5, "red_cards": 1, "mistakes": 3},
        {"name": "Fajar Ramadhan", "apps": 16, "starts": 11, "subs": 5, "minutes": 1020, "avg_rating": 7.05, "goals": 1, "assists": 4, "xg": 0.9, "xa": 3.6, "potm": 1, "key_passes": 22, "tackles": 29, "interceptions": 21, "clean_sheets": 5, "yellow_cards": 2, "red_cards": 0, "mistakes": 0},
        {"name": "Naufal Hakim", "apps": 12, "starts": 4, "subs": 8, "minutes": 480, "avg_rating": 7.11, "goals": 2, "assists": 3, "xg": 1.5, "xa": 2.4, "potm": 1, "key_passes": 18, "tackles": 7, "interceptions": 5, "clean_sheets": 0, "yellow_cards": 0, "red_cards": 0, "mistakes": 0},
    ]
    return pd.DataFrame(demo_stats).sort_values("avg_rating", ascending=False).reset_index(drop=True)

@st.cache_data(show_spinner=False, max_entries=4)
def analyze_opponent_from_fmsave(
    save_path: str,
    opponent_uid: int,
    own_avg_ca: float,
    own_line_ca_tuple: tuple[tuple[str, float], ...],
    file_mtime: float = 0.0,
) -> dict[str, Any]:
    """Analisis mendalam lawan: 5 laga terakhir, kekuatan, kelemahan, taktik, dan saran counter."""
    own_line_ca = dict(own_line_ca_tuple)
    if not FMSAVE_AVAILABLE or not save_path or not os.path.exists(save_path):
        return {}

    with fmsave.open(save_path) as career_save:
        comp_db_map: dict[int, tuple[int | None, str | None]] = {
            int(_safe_getattr(c, "id")): (_safe_getattr(c, "database_id"), _safe_getattr(c, "name"))
            for c in career_save.competitions()
            if _safe_getattr(c, "id") is not None
        }
        # 1. 5 pertandingan terakhir lawan (aman terhadap build FM27 baru)
        opp_matches: list[dict[str, Any]] = []
        opp_name = f"Club {opponent_uid}"
        try:
            fx_iter = list(career_save.fixtures())
        except Exception:
            fx_iter = []
        for fx in fx_iter:
            if not bool(_safe_getattr(fx, "played", False)):
                continue
            h_uid = _safe_getattr(fx, "home_club_uid")
            a_uid = _safe_getattr(fx, "away_club_uid")
            h_slot = _safe_getattr(fx, "home_team_slot")
            a_slot = _safe_getattr(fx, "away_team_slot")

            is_home = (h_uid == opponent_uid and h_slot in (0, None))
            is_away = (a_uid == opponent_uid and a_slot in (0, None))
            if not (is_home or is_away):
                continue

            if is_home and _safe_getattr(fx, "home_club_name"):
                opp_name = str(_safe_getattr(fx, "home_club_name"))
            elif is_away and _safe_getattr(fx, "away_club_name"):
                opp_name = str(_safe_getattr(fx, "away_club_name"))

            hg = int(_safe_getattr(fx, "home_goals", 0) or 0)
            ag = int(_safe_getattr(fx, "away_goals", 0) or 0)
            gf, ga = (hg, ag) if is_home else (ag, hg)
            res = "W" if gf > ga else ("D" if gf == ga else "L")
            res_badge = "🟢 W" if res == "W" else ("🟡 D" if res == "D" else "🔴 L")
            vs_name = str((_safe_getattr(fx, "away_club_name") if is_home else _safe_getattr(fx, "home_club_name")) or "Lawan")
            comp_label = _resolve_competition_name(
                _safe_getattr(fx, "competition_id"), _safe_getattr(fx, "competition_name"), comp_db_map
            )
            is_neutral_opp = bool(_safe_getattr(fx, "is_neutral_venue", False))
            opp_venue = "⚖️ Netral" if is_neutral_opp else ("🏠 Home" if is_home else "✈️ Away")
            comp_label = _resolve_competition_name(
                _safe_getattr(fx, "competition_id"), _safe_getattr(fx, "competition_name"), comp_db_map
            )
            is_neutral_opp = bool(_safe_getattr(fx, "is_neutral_venue", False))
            opp_venue = "⚖️ Netral" if is_neutral_opp else ("🏠 Home" if is_home else "✈️ Away")
            opp_matches.append(
                {
                    "date": str(_safe_getattr(fx, "date") or ""),
                    "_sort_date": _safe_getattr(fx, "date"),
                    "venue": opp_venue,
                    "lawan": vs_name,
                    "skor": f"{gf} - {ga}",
                    "hasil": res_badge,
                    "_res": res,
                    "_gf": gf,
                    "_ga": ga,
                    "kompetisi": comp_label,
                }
            )

        opp_recent_df = (
            pd.DataFrame(opp_matches).sort_values("_sort_date", ascending=False).head(5).reset_index(drop=True)
            if opp_matches
            else pd.DataFrame()
        )

        # 2. Skuad tim utama lawan
        opp_players: list[dict[str, Any]] = []
        for p in career_save.players().where(club_uid=opponent_uid):
            if _safe_getattr(p, "team_slot") not in (0, None):
                continue
            pos_raw = _format_positions(p)
            opp_players.append(
                {
                    "name": str(_safe_getattr(p, "name", "Unknown") or "Unknown"),
                    "position": pos_raw,
                    "pos_group": _normalize_position_group(pos_raw),
                    "age": int(_safe_getattr(p, "age", 0) or 0),
                    "ca": int(_safe_getattr(p, "ability.current", 0) or 0),
                    "pa": int(_safe_getattr(p, "ability.potential", 0) or 0),
                    "pace": int(_safe_getattr(p, "attributes.pace", 0) or 0),
                    "acceleration": int(_safe_getattr(p, "attributes.acceleration", 0) or 0),
                    "jumping_reach": int(_safe_getattr(p, "attributes.jumping_reach", 0) or 0),
                    "heading": int(_safe_getattr(p, "attributes.heading", 0) or 0),
                    "stamina": int(_safe_getattr(p, "attributes.stamina", 0) or 0),
                    "passing": int(_safe_getattr(p, "attributes.passing", 0) or 0),
                    "consistency": int(_safe_getattr(p, "attributes.consistency", 0) or 0),
                    "important_matches": int(_safe_getattr(p, "attributes.important_matches", 0) or 0),
                    "injury_proneness": int(_safe_getattr(p, "attributes.injury_proneness", 0) or 0),
                    "dirtiness": int(_safe_getattr(p, "attributes.dirtiness", 0) or 0),
                }
            )

        opp_squad_df = pd.DataFrame(opp_players)

        # 3. Taktik aktif lawan
        opp_tactics: list[dict[str, str]] = []
        for t in career_save.tactics().where(club_uid=opponent_uid):
            if _safe_getattr(t, "team_slot") not in (0, None):
                continue
            m_obj = _safe_getattr(t, "mentality")
            m_val = getattr(m_obj, "value", m_obj)
            opp_tactics.append(
                {
                    "name": str(_safe_getattr(t, "name") or "Taktik Lawan"),
                    "style": str(_safe_getattr(t, "style_name") or "-"),
                    "mentality": getattr(m_val, "name", str(m_val or "Unknown")).replace("_", " ").title(),
                }
            )

    # 4. Analisis Kekuatan, Kelemahan & Saran Counter
    opp_line_ca: dict[str, float] = {}
    weaknesses: list[str] = []
    strengths: list[str] = []
    counter_tips: list[str] = []
    opp_avg_ca = 0.0

    if not opp_squad_df.empty:
        opp_avg_ca = float(opp_squad_df["ca"].mean())
        for pg in ["GK", "DF", "MF", "FW"]:
            sub = opp_squad_df[opp_squad_df["pos_group"] == pg]
            opp_line_ca[pg] = round(float(sub["ca"].mean()), 1) if not sub.empty else 0.0

        # Cari lini terlemah & terkuat lawan
        valid_lines = {k: v for k, v in opp_line_ca.items() if v > 0}
        line_id_map = {"GK": "Kiper (GK)", "DF": "Lini Belakang (DF)", "MF": "Lini Tengah (MF)", "FW": "Lini Depan (FW)"}
        if valid_lines:
            weakest_pg = min(valid_lines, key=valid_lines.get)
            strongest_pg = max(valid_lines, key=valid_lines.get)
            weaknesses.append(f"**{line_id_map[weakest_pg]}** adalah sektor terlemah lawan (rata-rata CA **{valid_lines[weakest_pg]:.0f}**).")
            strengths.append(f"**{line_id_map[strongest_pg]}** adalah sektor terkuat lawan (rata-rata CA **{valid_lines[strongest_pg]:.0f}**).")

        # Cek kecepatan & duel udara bek lawan
        opp_df = opp_squad_df[opp_squad_df["pos_group"] == "DF"]
        if not opp_df.empty:
            avg_df_pace = float(opp_df["pace"].mean())
            avg_df_air = float(opp_df[["jumping_reach", "heading"]].mean().mean())
            if avg_df_pace < 13.5:
                weaknesses.append(f"Bek lawan relatif lambat (rata-rata Pace **{avg_df_pace:.1f}**).")
                counter_tips.append("⚡ **Eksploitasi ruang di belakang bek**: gunakan *Pass Into Space*, *Higher Tempo*, dan penyerang cepat (*Advanced Forward / Inside Forward*).")
            if avg_df_air < 13.5:
                weaknesses.append(f"Duel udara bek lawan kurang dominan (rata-rata Jumping/Heading **{avg_df_air:.1f}**).")
                counter_tips.append("🎯 **Manfaatkan umpan silang & set-piece**: aktifkan *Float/Mixed Crosses* dan targetkan duel udara di kotak penalti.")

        # Cek stamina & ketahanan pressing lawan
        avg_stamina = float(opp_squad_df["stamina"].mean())
        if avg_stamina < 13.5:
            weaknesses.append(f"Stamina rata-rata lawan rendah (**{avg_stamina:.1f}**), rentan kelelahan di babak kedua.")
            counter_tips.append("🔥 **Tekan dengan Gegenpress / High Press**: paksa lawan kehabisan tenaga di menit 60+.")

        # Cek agresivitas / kartu
        dirty_players = opp_squad_df[opp_squad_df["dirtiness"] >= 14].sort_values("ca", ascending=False)
        if not dirty_players.empty:
            names_d = ", ".join(dirty_players["name"].head(3).tolist())
            weaknesses.append(f"Pemain agresif/rawan kartu: **{names_d}** (Dirtiness ≥ 14).")
            counter_tips.append(f"🟨 **Pancing pelanggaran**: instruksikan dribbler kamu menyerang sisi **{dirty_players.iloc[0]['name']}**.")

        # Cek gugup di laga besar
        nervous = opp_squad_df[(opp_squad_df["important_matches"] > 0) & (opp_squad_df["important_matches"] <= 9)].sort_values("ca", ascending=False)
        if not nervous.empty:
            weaknesses.append(f"Pemain yang cenderung gugup di laga besar: **{', '.join(nervous['name'].head(3).tolist())}**.")

    # Cek performa 5 laga terakhir lawan
    form_str = "-"
    gf5, ga5 = 0, 0
    if not opp_recent_df.empty:
        form_str = " ".join(opp_recent_df["_res"].tolist())
        gf5 = int(opp_recent_df["_gf"].sum())
        ga5 = int(opp_recent_df["_ga"].sum())
        if ga5 >= 8:
            weaknesses.append(f"Pertahanan sedang rapuh: kebobolan **{ga5} gol** dalam 5 laga terakhir.")
            counter_tips.append("⚔️ **Main menyerang sejak awal (Positive/Attacking)** untuk memanfaatkan rapuhnya pertahanan mereka.")
        if gf5 >= 10:
            strengths.append(f"Serangan sedang tajam: mencetak **{gf5} gol** dalam 5 laga terakhir.")
            counter_tips.append("🛡️ **Waspadai transisi lawan**: jaga jarak lini belakang & pertimbangkan 1 gelandang bertahan (*Anchor / DM Defend*).")

    # Rekomendasi Tim Inti vs Tim Rotasi
    ca_diff = own_avg_ca - opp_avg_ca
    if opp_avg_ca == 0:
        squad_advice = "🏆 Gunakan **Tim Inti (Best XI)** untuk hasil paling aman."
    elif ca_diff >= 18:
        squad_advice = f"🔄 Skuad kita jauh lebih unggul (**+{ca_diff:.0f} CA**) — aman memakai **Tim Rotasi (Second XI)** untuk menghemat stamina!"
    elif ca_diff >= 8:
        squad_advice = f"⚖️ Skuad kita sedikit lebih unggul (**+{ca_diff:.0f} CA**) — pakai **Tim Inti** dengan 2–3 rotasi ringan."
    else:
        squad_advice = f"🏆 Lawan seimbang/lebih kuat (**{ca_diff:+.0f} CA**) — wajib turunkan **Tim Inti (Best XI)**!"

    if not counter_tips:
        # Bandingkan lini kita vs lawan untuk beri saran serangan
        best_adv_pg = None
        best_adv_val = -999.0
        for pg in ["DF", "MF", "FW"]:
            adv = own_line_ca.get(pg, 0.0) - opp_line_ca.get(pg, 0.0)
            if adv > best_adv_val:
                best_adv_val = adv
                best_adv_pg = pg
        if best_adv_pg == "MF":
            counter_tips.append("⚙️ **Dominasi lini tengah**: kita unggul kualitas di sektor gelandang — pakai *Play Through The Middle* & kontrol penguasaan bola.")
        elif best_adv_pg == "FW":
            counter_tips.append("⚡ **Serang langsung ke kotak penalti**: lini depan kita unggul atas lawan — maksimalkan *Pass Into Space* & *Early Crosses*.")
        else:
            counter_tips.append("🛡️ **Main sabar & terorganisir**: jaga bentuk pertahanan solid lalu serang balik cepat.")

    key_threats = (
        opp_squad_df.sort_values("ca", ascending=False)[["name", "position", "age", "ca", "pa"]].head(5)
        if not opp_squad_df.empty
        else pd.DataFrame()
    )

    return {
        "opponent_name": opp_name,
        "opp_avg_ca": round(opp_avg_ca, 1),
        "opp_line_ca": opp_line_ca,
        "opp_squad_df": opp_squad_df,
        "form_str": form_str,
        "gf5": gf5,
        "ga5": ga5,
        "recent_df": opp_recent_df[["date", "venue", "lawan", "skor", "hasil", "kompetisi"]] if not opp_recent_df.empty else pd.DataFrame(),
        "key_threats": key_threats,
        "weaknesses": weaknesses,
        "strengths": strengths,
        "counter_tips": counter_tips,
        "squad_advice": squad_advice,
        "opp_tactics": opp_tactics,
    }

def _detect_default_fm_dir() -> str:
    """Deteksi otomatis folder save FM27 di komputer lokal."""
    candidates = [
        os.path.join(os.path.expanduser("~"), "OneDrive", "Documents", "Sports Interactive", "Football Manager 27", "games"),
        os.path.join(os.path.expanduser("~"), "Documents", "Sports Interactive", "Football Manager 27", "games"),
    ]
    for path in candidates:
        if os.path.isdir(path):
            return path
    return ""


@st.cache_data(show_spinner=False, max_entries=2)
def _load_save_bundle_cached(save_path: str, club_uid: int | None, file_mtime: float) -> dict[str, Any]:
    """Buka file .fm HANYA SEKALI untuk membaca skuad, taktik, statistik musim, klasemen, dan jadwal sekaligus."""
    empty_bundle: dict[str, Any] = {
        "df_squad": pd.DataFrame(),
        "clubs": [],
        "saved_tactics": [],
        "season_stats_all": pd.DataFrame(),
        "lf_data": {
            "game_date": None,
            "league_name": "",
            "league_df": pd.DataFrame(),
            "upcoming_df": pd.DataFrame(),
            "recent_own_df": pd.DataFrame(),
            "club_map": {},
        },
    }
    if not FMSAVE_AVAILABLE or not save_path or not os.path.exists(save_path):
        return empty_bundle

    attr_names = [
        "crossing", "dribbling", "finishing", "first_touch", "free_kick_taking",
        "heading", "long_shots", "long_throws", "marking", "passing",
        "penalty_taking", "tackling", "technique",
        "aggression", "anticipation", "bravery", "composure", "concentration",
        "decisions", "determination", "flair", "leadership", "off_the_ball",
        "positioning", "teamwork", "vision", "work_rate",
        "acceleration", "agility", "balance", "jumping_reach", "natural_fitness",
        "pace", "stamina", "strength",
        "aerial_reach", "command_of_area", "communication", "eccentricity",
        "handling", "kicking", "one_on_ones", "punching", "reflexes",
        "rushing_out", "throwing",
        "consistency", "important_matches", "injury_proneness", "versatility", "dirtiness",
    ]

    with fmsave.open(save_path) as career_save:
        # 1. Klub yang dikelola
        managed = list(career_save.managed_clubs() or [])
        clubs_info = [
            {
                "club_uid": _safe_getattr(c, "club_uid"),
                "name": str(
                    _safe_getattr(c, "club_name")
                    or _safe_getattr(c, "club_short_name")
                    or _safe_getattr(c, "name")
                    or f"Club {_safe_getattr(c, 'club_uid')}"
                ),
            }
            for c in managed
        ]
        target_uid = club_uid if club_uid is not None else (clubs_info[0]["club_uid"] if clubs_info else None)

        # 2. Pemain klub
        players_table = career_save.players()
        if target_uid is not None:
            players_table = players_table.where(club_uid=target_uid)

        player_rows: list[dict[str, Any]] = []
        for p in players_table:
            ca = _safe_getattr(p, "ability.current", _safe_getattr(p, "ca", 0))
            pa = _safe_getattr(p, "ability.potential", _safe_getattr(p, "pa", 0))
            pos_raw = _format_positions(p)
            wage = _safe_getattr(p, "contract.wage", _safe_getattr(p, "wage", 0)) or 0
            contract_end = (
                _safe_getattr(p, "contract.end")
                or _safe_getattr(p, "contract.expires")
                or _safe_getattr(p, "contract_expires")
                or ""
            )
            value = (
                _safe_getattr(p, "transfer_value")
                or _safe_getattr(p, "value")
                or _safe_getattr(p, "market_value")
                or 0
            )
            nationality = _safe_getattr(p, "nationality")
            if not nationality:
                nation_id = _safe_getattr(p, "nation_id")
                nationality = f"Nation {nation_id}" if nation_id is not None else ""
            team_slot = _safe_getattr(p, "team_slot")
            on_loan = bool(_safe_getattr(p, "on_loan", False) or False)

            row: dict[str, Any] = {
                "name": str(_safe_getattr(p, "name", "Unknown") or "Unknown"),
                "age": int(_safe_getattr(p, "age", 0) or 0),
                "nationality": str(nationality),
                "team_slot": team_slot,
                "team": _format_team_label(team_slot),
                "on_loan": on_loan,
                "position": pos_raw,
                "pos_group": _normalize_position_group(pos_raw),
                "ca": int(ca or 0),
                "pa": int(pa or 0),
                "wage_pw": float(wage or 0),
                "contract_expires": str(contract_end or ""),
                "market_value": float(value or 0),
            }
            for attr in attr_names:
                val = _safe_getattr(p, f"attributes.{attr}", _safe_getattr(p, attr, 0))
                row[attr] = int(val or 0)
            player_rows.append(row)

        df_squad = pd.DataFrame(player_rows)
        if not df_squad.empty:
            df_squad["headroom"] = df_squad["pa"] - df_squad["ca"]

        # 3. Taktik aktif klub
        saved_tactics: list[dict[str, Any]] = []
        try:
            tactics_table = career_save.tactics()
            if target_uid is not None:
                tactics_table = tactics_table.where(club_uid=target_uid)
            for t in tactics_table:
                if _safe_getattr(t, "team_slot") not in (0, None):
                    continue
                mentality_obj = _safe_getattr(t, "mentality")
                mentality_val = getattr(mentality_obj, "value", mentality_obj)
                mentality_name = getattr(mentality_val, "name", str(mentality_val or "Unknown")).replace("_", " ").title()
                slots_list: list[dict[str, str]] = []
                for s in (_safe_getattr(t, "slots") or []):
                    in_pos = [
                        getattr(getattr(pos_item, "value", pos_item), "name", str(pos_item)).replace("_", " ").title()
                        for pos_item in (_safe_getattr(s, "in_possession_positions") or [])
                    ]
                    out_pos = [
                        getattr(getattr(pos_item, "value", pos_item), "name", str(pos_item)).replace("_", " ").title()
                        for pos_item in (_safe_getattr(s, "out_of_possession_positions") or [])
                    ]
                    slots_list.append(
                        {
                            "slot": f"#{_safe_getattr(s, 'number', '')}",
                            "in_possession_pos": ", ".join(in_pos) or "-",
                            "in_possession_role": str(_safe_getattr(s, "in_possession_role") or "-"),
                            "out_of_possession_pos": ", ".join(out_pos) or "-",
                            "out_of_possession_role": str(_safe_getattr(s, "out_of_possession_role") or "-"),
                        }
                    )
                saved_tactics.append(
                    {
                        "name": str(_safe_getattr(t, "name") or f"Taktik #{_safe_getattr(t, 'index', 0)}"),
                        "style_name": str(_safe_getattr(t, "style_name") or "-"),
                        "mentality": mentality_name,
                        "slots": slots_list,
                    }
                )
        except Exception:
            saved_tactics = []

        # 4. Statistik performa musim (semua cakupan sekaligus)
        stats_rows: list[dict[str, Any]] = []
        try:
            stats_table = career_save.player_season_stats()
            if target_uid is not None:
                stats_table = stats_table.where(club_uid=target_uid)
            for s in stats_table:
                if _safe_getattr(s, "team_slot") not in (0, None):
                    continue
                k_obj = _safe_getattr(s, "kind")
                k_str = getattr(k_obj, "name", str(k_obj or "")).upper()
                starts = int(_safe_getattr(s, "starts", 0) or 0)
                subs = int(_safe_getattr(s, "substitute_appearances", 0) or 0)
                apps = starts + subs
                minutes = int(_safe_getattr(s, "minutes", 0) or 0)
                if apps == 0 and minutes == 0:
                    continue
                rating = _safe_getattr(s, "average_rating")
                stats_rows.append(
                    {
                        "kind": k_str,
                        "name": str(_safe_getattr(s, "player_name", "Unknown") or "Unknown"),
                        "apps": apps,
                        "starts": starts,
                        "subs": subs,
                        "minutes": minutes,
                        "avg_rating": round(float(rating), 2) if rating is not None else 0.0,
                        "goals": int(_safe_getattr(s, "goals", 0) or 0),
                        "assists": int(_safe_getattr(s, "assists", 0) or 0),
                        "xg": round(float(_safe_getattr(s, "expected_goals", 0) or 0), 2),
                        "xa": round(float(_safe_getattr(s, "expected_assists", 0) or 0), 2),
                        "potm": int(_safe_getattr(s, "player_of_the_match", 0) or 0),
                        "key_passes": int(_safe_getattr(s, "key_passes", 0) or 0),
                        "tackles": int(_safe_getattr(s, "tackles_completed", 0) or 0),
                        "interceptions": int(_safe_getattr(s, "interceptions", 0) or 0),
                        "clean_sheets": int(_safe_getattr(s, "clean_sheets", 0) or 0),
                        "yellow_cards": int(_safe_getattr(s, "yellow_cards", 0) or 0),
                        "red_cards": int(_safe_getattr(s, "red_cards", 0) or 0),
                        "mistakes": int(_safe_getattr(s, "mistakes_leading_to_goal", 0) or 0),
                    }
                )
        except Exception:
            stats_rows = []
        season_stats_all = pd.DataFrame(stats_rows) if stats_rows else pd.DataFrame()

        # 5. Klasemen liga, kompetisi & jadwal (aman terhadap perubahan layout build FM27)
        info = career_save.info
        game_date = _safe_getattr(info, "game_date")
        build_str = str(_safe_getattr(info, "build", "") or "")
        try:
            comp_db_map: dict[int, tuple[int | None, str | None]] = {
                int(_safe_getattr(c, "id")): (_safe_getattr(c, "database_id"), _safe_getattr(c, "name"))
                for c in career_save.competitions()
                if _safe_getattr(c, "id") is not None
            }
        except Exception:
            comp_db_map = {}

        UEFA_LEAGUE_PHASE_DB_IDS = {1301394, 1301396, 2000018094}
        tables_found: list[dict[str, Any]] = []
        club_map: dict[str, int] = {}
        fixtures_warning = ""

        try:
            for tbl in career_save.league_tables():
                rows_in_tbl = list(_safe_getattr(tbl, "rows") or [])
                has_club = any(
                    _safe_getattr(r, "club_uid") == target_uid and _safe_getattr(r, "team_slot") in (0, None)
                    for r in rows_in_tbl
                )
                if not has_club:
                    continue
                c_id = _safe_getattr(tbl, "competition_id")
                db_id = comp_db_map.get(int(c_id), (None, None))[0] if c_id is not None else None
                is_uefa = db_id in UEFA_LEAGUE_PHASE_DB_IDS
                base_name = _resolve_competition_name(c_id, _safe_getattr(tbl, "competition_name"), comp_db_map)
                display_name = f"{base_name} (League Phase)" if is_uefa else base_name

                rows_map: dict[int, dict[str, Any]] = {}
                for r in rows_in_tbl:
                    c_uid = _safe_getattr(r, "club_uid")
                    c_name = str(_safe_getattr(r, "club_name") or _safe_getattr(r, "club_short_name") or f"Club {c_uid}")
                    gf = int(_safe_getattr(r, "goals_for", 0) or 0)
                    ga = int(_safe_getattr(r, "goals_against", 0) or 0)
                    if c_uid is not None:
                        if c_uid != target_uid:
                            club_map[c_name] = int(c_uid)
                        rows_map[int(c_uid)] = {
                            "pos": int(_safe_getattr(r, "position", 0) or 0),
                            "club": c_name,
                            "club_uid": int(c_uid),
                            "played": int(_safe_getattr(r, "played", 0) or 0),
                            "won": int(_safe_getattr(r, "won", 0) or 0),
                            "drawn": int(_safe_getattr(r, "drawn", 0) or 0),
                            "lost": int(_safe_getattr(r, "lost", 0) or 0),
                            "gf": gf,
                            "ga": ga,
                            "gd": gf - ga,
                            "points": int(_safe_getattr(r, "points", 0) or 0),
                        }
                tables_found.append(
                    {
                        "name": display_name,
                        "comp_id": c_id,
                        "db_id": db_id,
                        "is_uefa": is_uefa,
                        "rows_map": rows_map,
                    }
                )
        except Exception as exc:
            fixtures_warning = f"Klasemen & jadwal belum didukung oleh fmsave untuk build FM27 {build_str} ({exc})."

        try:
            all_fixtures = list(career_save.fixtures())
        except Exception as exc:
            all_fixtures = []
            if not fixtures_warning:
                fixtures_warning = f"Jadwal belum didukung oleh fmsave untuk build FM27 {build_str} ({exc})."

        # Jika fixtures/klasemen gagal dibaca di build FM27 baru, tetap isi daftar klub lawan dari clubs() agar Scout Lawan & Duel 2 Formasi tetap jalan!
        if not club_map:
            try:
                clubs_ranked: list[tuple[int, str, int]] = []
                for cl in career_save.clubs():
                    c_uid = _safe_getattr(cl, "uid")
                    c_name = str(_safe_getattr(cl, "name") or "")
                    c_rep = int(_safe_getattr(cl, "reputation", 0) or 0)
                    if c_uid is not None and c_uid != target_uid and c_name and c_rep >= 5000:
                        clubs_ranked.append((c_rep, c_name, int(c_uid)))
                clubs_ranked.sort(key=lambda x: x[0], reverse=True)
                for _, c_name, c_uid in clubs_ranked[:150]:
                    club_map[c_name] = c_uid
            except Exception:
                pass

        # Urutkan tabel: liga domestik (Premier League, dll.) SELALU pertama, lalu UEFA League Phase (UCL/UEL/UECL)
        tables_found.sort(key=lambda item: (1 if item["is_uefa"] else 0, item["name"]))

        # Bangun DataFrame tiap klasemen (untuk UEFA League Phase JANGAN gabung kualifikasi; domestik lengkapi jika < 18 klub)
        league_tables_dict: dict[str, dict[str, Any]] = {}
        for t_info in tables_found:
            t_comp_id = t_info["comp_id"]
            t_rows_map: dict[int, dict[str, Any]] = dict(t_info["rows_map"])
            if not t_info["is_uefa"] and len(t_rows_map) < 18 and t_comp_id is not None and all_fixtures:
                season_years = [
                    int(_safe_getattr(fx, "season_start_year"))
                    for fx in all_fixtures
                    if _safe_getattr(fx, "competition_id") == t_comp_id
                    and _safe_getattr(fx, "season_start_year") is not None
                ]
                cur_sy = max(season_years) if season_years else (
                    (game_date.year if game_date.month >= 7 else game_date.year - 1) if game_date is not None else None
                )
                fx_standings: dict[int, dict[str, Any]] = {}
                for fx in all_fixtures:
                    if _safe_getattr(fx, "competition_id") != t_comp_id:
                        continue
                    fx_sy = _safe_getattr(fx, "season_start_year")
                    if cur_sy is not None and fx_sy is not None and int(fx_sy) != cur_sy:
                        continue
                    h_uid = _safe_getattr(fx, "home_club_uid")
                    a_uid = _safe_getattr(fx, "away_club_uid")
                    h_name = str(_safe_getattr(fx, "home_club_name") or f"Club {h_uid}")
                    a_name = str(_safe_getattr(fx, "away_club_name") or f"Club {a_uid}")
                    if h_uid is None or a_uid is None:
                        continue
                    for uid_k, nm_k in [(int(h_uid), h_name), (int(a_uid), a_name)]:
                        if uid_k not in fx_standings:
                            fx_standings[uid_k] = {
                                "pos": 0, "club": nm_k, "club_uid": uid_k,
                                "played": 0, "won": 0, "drawn": 0, "lost": 0,
                                "gf": 0, "ga": 0, "gd": 0, "points": 0,
                            }
                        if uid_k != target_uid:
                            club_map[nm_k] = uid_k
                    if bool(_safe_getattr(fx, "played", False)):
                        hg = int(_safe_getattr(fx, "home_goals", 0) or 0)
                        ag = int(_safe_getattr(fx, "away_goals", 0) or 0)
                        hs, as_ = fx_standings[int(h_uid)], fx_standings[int(a_uid)]
                        hs["played"] += 1
                        as_["played"] += 1
                        hs["gf"] += hg
                        hs["ga"] += ag
                        as_["gf"] += ag
                        as_["ga"] += hg
                        if hg > ag:
                            hs["won"] += 1
                            hs["points"] += 3
                            as_["lost"] += 1
                        elif hg < ag:
                            as_["won"] += 1
                            as_["points"] += 3
                            hs["lost"] += 1
                        else:
                            hs["drawn"] += 1
                            as_["drawn"] += 1
                            hs["points"] += 1
                            as_["points"] += 1
                        hs["gd"] = hs["gf"] - hs["ga"]
                        as_["gd"] = as_["gf"] - as_["ga"]
                for uid_k, row_fx in fx_standings.items():
                    if uid_k not in t_rows_map:
                        t_rows_map[uid_k] = row_fx

            if t_rows_map:
                t_df = pd.DataFrame(list(t_rows_map.values()))
                if (t_df["pos"] > 0).all() and len(t_df) == len(t_info["rows_map"]):
                    t_df = t_df.sort_values("pos").reset_index(drop=True)
                else:
                    t_df = (
                        t_df.sort_values(["points", "gd", "gf", "club"], ascending=[False, False, False, True])
                        .reset_index(drop=True)
                    )
                    t_df["pos"] = range(1, len(t_df) + 1)
                league_tables_dict[t_info["name"]] = {
                    "df": t_df,
                    "is_uefa": t_info["is_uefa"],
                }

        league_name = next(iter(league_tables_dict.keys()), "")
        league_df = league_tables_dict[league_name]["df"] if league_name else pd.DataFrame()

        upcoming_rows: list[dict[str, Any]] = []
        recent_rows: list[dict[str, Any]] = []
        own_team_ids: set[int] = set()
        for fx in all_fixtures:
            h_uid = _safe_getattr(fx, "home_club_uid")
            a_uid = _safe_getattr(fx, "away_club_uid")
            h_slot = _safe_getattr(fx, "home_team_slot")
            a_slot = _safe_getattr(fx, "away_team_slot")
            is_home = (h_uid == target_uid and h_slot in (0, None))
            is_away = (a_uid == target_uid and a_slot in (0, None))
            if not (is_home or is_away):
                continue

            tid = _safe_getattr(fx, "home_team_id") if is_home else _safe_getattr(fx, "away_team_id")
            if tid is not None:
                own_team_ids.add(int(tid))

            fx_date = _safe_getattr(fx, "date")
            comp_id_fx = _safe_getattr(fx, "competition_id")
            comp = _resolve_competition_name(
                comp_id_fx, _safe_getattr(fx, "competition_name"), comp_db_map
            )
            opp_uid = a_uid if is_home else h_uid
            opp_name = str(
                (_safe_getattr(fx, "away_club_name") if is_home else _safe_getattr(fx, "home_club_name"))
                or f"Club {opp_uid}"
            )
            if opp_uid is not None and opp_uid != target_uid:
                club_map[opp_name] = int(opp_uid)

            is_neutral = bool(_safe_getattr(fx, "is_neutral_venue", False))
            venue_label = "Netral" if is_neutral else ("Home" if is_home else "Away")
            if not bool(_safe_getattr(fx, "played", False)):
                if game_date is not None and fx_date is not None and fx_date < game_date:
                    continue
                upcoming_rows.append(
                    {
                        "date": str(fx_date or ""),
                        "_sort_date": fx_date,
                        "venue": venue_label,
                        "opponent": opp_name,
                        "opponent_uid": opp_uid,
                        "competition": comp,
                    }
                )
            else:
                hg = int(_safe_getattr(fx, "home_goals", 0) or 0)
                ag = int(_safe_getattr(fx, "away_goals", 0) or 0)
                gf_m, ga_m = (hg, ag) if is_home else (ag, hg)
                res = "M" if gf_m > ga_m else ("S" if gf_m == ga_m else "K")
                recent_rows.append(
                    {
                        "date": str(fx_date or ""),
                        "_sort_date": fx_date,
                        "_comp_id": comp_id_fx,
                        "_is_home": is_home,
                        "_gf": gf_m,
                        "_ga": ga_m,
                        "venue": venue_label,
                        "opponent": opp_name,
                        "skor": f"{gf_m} - {ga_m}",
                        "hasil": res,
                        "competition": comp,
                    }
                )

        # Reputasi klub untuk menentukan lawan berat vs ringan (perencanaan Full Tim vs Rotasi)
        club_rep_map: dict[int, int] = {}
        try:
            for cl in career_save.clubs():
                c_uid = _safe_getattr(cl, "uid")
                c_rep = int(_safe_getattr(cl, "reputation", 0) or 0)
                if c_uid is not None:
                    club_rep_map[int(c_uid)] = c_rep
        except Exception:
            club_rep_map = {}

        # Posisi klasemen domestik untuk bantu deteksi lawan papan atas vs papan bawah
        dom_pos_map: dict[int, int] = {}
        if not league_df.empty and "club_uid" in league_df.columns:
            for _, lr_tmp in league_df.iterrows():
                if pd.notna(lr_tmp["club_uid"]):
                    dom_pos_map[int(lr_tmp["club_uid"])] = int(lr_tmp["pos"])

        # 6. Statistik detail pertandingan terakhir kita (team_match_stats) dalam 1x buka yang sama
        tms_by_key: dict[tuple[str, Any, bool], dict[str, Any]] = {}
        try:
            if own_team_ids:
                for tms in career_save.team_match_stats():
                    if _safe_getattr(tms, "team_id") not in own_team_ids:
                        continue
                    t_date = str(_safe_getattr(tms, "date") or "")
                    t_comp = _safe_getattr(tms, "competition_id")
                    t_home = bool(_safe_getattr(tms, "is_home", False))
                    p_att = int(_safe_getattr(tms, "passes_attempted", 0) or 0)
                    p_cmp = int(_safe_getattr(tms, "passes_completed", 0) or 0)
                    c_att = int(_safe_getattr(tms, "crosses_attempted", 0) or 0)
                    c_cmp = int(_safe_getattr(tms, "crosses_completed", 0) or 0)
                    tk_att = int(_safe_getattr(tms, "tackles_attempted", 0) or 0)
                    tk_cmp = int(_safe_getattr(tms, "tackles_completed", 0) or 0)
                    ar_att = int(_safe_getattr(tms, "aerial_challenges_attempted", 0) or 0)
                    ar_won = int(_safe_getattr(tms, "headers_won", 0) or 0)
                    tms_by_key[(t_date, t_comp, t_home)] = {
                        "poss": int(_safe_getattr(tms, "possession_percent", 0) or 0),
                        "shots": int(_safe_getattr(tms, "shots", 0) or 0),
                        "sot": int(_safe_getattr(tms, "shots_on_target", 0) or 0),
                        "outside_box": int(_safe_getattr(tms, "shots_outside_box", 0) or 0),
                        "ccc": int(_safe_getattr(tms, "clear_cut_chances", 0) or 0),
                        "xg": round(float(_safe_getattr(tms, "expected_goals", 0) or 0), 2),
                        "pass_acc": round((p_cmp / p_att) * 100.0, 1) if p_att > 0 else 0.0,
                        "cross_att": c_att,
                        "cross_acc": round((c_cmp / c_att) * 100.0, 1) if c_att > 0 else 0.0,
                        "tackle_acc": round((tk_cmp / tk_att) * 100.0, 1) if tk_att > 0 else 0.0,
                        "header_acc": round((ar_won / ar_att) * 100.0, 1) if ar_att > 0 else 0.0,
                        "fouls": int(_safe_getattr(tms, "fouls_made", 0) or 0),
                        "yellows": int(_safe_getattr(tms, "yellow_cards", 0) or 0),
                        "reds": int(_safe_getattr(tms, "red_cards", 0) or 0),
                    }
        except Exception:
            tms_by_key = {}

    if upcoming_rows:
        up_sorted = sorted(upcoming_rows, key=lambda r: r["_sort_date"] or datetime.max.date())[:15]
        own_rep = club_rep_map.get(int(target_uid), 8000) if target_uid is not None else 8000

        # Tandai laga mana yang krusial agar bisa cek apakah laga sebelumnya butuh hemat stamina
        def _is_big_match(item: dict[str, Any]) -> bool:
            c_low = str(item["competition"]).lower()
            o_uid = item.get("opponent_uid")
            o_rep = club_rep_map.get(int(o_uid), 0) if o_uid is not None else 0
            o_pos = dom_pos_map.get(int(o_uid), 99) if o_uid is not None else 99
            return ("champions league" in c_low) or (o_rep >= own_rep - 650) or (o_pos <= 6)

        enriched_up: list[dict[str, Any]] = []
        for idx_u, item in enumerate(up_sorted):
            cur_dt = item["_sort_date"]
            prev_dt = up_sorted[idx_u - 1]["_sort_date"] if idx_u > 0 else None
            next_item = up_sorted[idx_u + 1] if idx_u + 1 < len(up_sorted) else None
            next_dt = next_item["_sort_date"] if next_item else None

            rest_days = (cur_dt - prev_dt).days if (cur_dt and prev_dt) else None
            days_to_next = (next_dt - cur_dt).days if (cur_dt and next_dt) else None
            jeda_str = f"{rest_days} hr" if rest_days is not None else "-"

            c_low = str(item["competition"]).lower()
            o_uid = item.get("opponent_uid")
            o_rep = club_rep_map.get(int(o_uid), 0) if o_uid is not None else 0
            o_pos = dom_pos_map.get(int(o_uid), 99) if o_uid is not None else 99
            rep_gap = own_rep - o_rep if o_rep > 0 else 0
            is_home_m = item["venue"] == "Home"
            next_is_big_soon = bool(next_item and days_to_next is not None and days_to_next <= 4 and _is_big_match(next_item))

            if "friendly" in c_low:
                plan = "Rotasi Penuh"
                reason = "Laga uji coba — cocok untuk kebugaran & pemain muda"
            elif "champions league" in c_low or "community shield" in c_low or "super cup" in c_low:
                if o_rep > 0 and rep_gap >= 1600 and is_home_m:
                    plan = "Rotasi Ringan"
                    reason = "Laga Eropa kandang lawan reputasi lebih rendah"
                else:
                    plan = "Full Tim"
                    reason = "Laga krusial Eropa / trofi"
            elif "carabao" in c_low or "efl trophy" in c_low or "fa cup" in c_low:
                if o_rep > 0 and rep_gap <= 600:
                    plan = "Full Tim"
                    reason = "Laga piala melawan tim papan atas"
                else:
                    plan = "Bisa Rotasi"
                    reason = "Laga piala domestik — ideal untuk Tim Rotasi"
            elif o_rep > 0 and (rep_gap <= 600 or o_pos <= 6):
                plan = "Full Tim"
                reason = "Lawan kuat / papan atas"
            elif o_rep > 0 and (rep_gap >= 1450 or o_pos >= 15):
                if next_is_big_soon:
                    plan = "Bisa Rotasi"
                    reason = f"Lawan papan bawah & {days_to_next} hr lagi laga besar"
                else:
                    plan = "Bisa Rotasi" if is_home_m else "Rotasi Ringan"
                    reason = "Lawan di bawah level kita"
            else:
                if next_is_big_soon and is_home_m:
                    plan = "Rotasi Ringan"
                    reason = f"Hemat tenaga ({days_to_next} hr sebelum laga besar)"
                elif is_home_m:
                    plan = "Rotasi Ringan"
                    reason = "Laga kandang menengah — inti + 2–3 rotasi"
                else:
                    plan = "Full Tim"
                    reason = "Laga tandang menengah — rawan terpeleset"

            enriched_up.append(
                {
                    "date": item["date"],
                    "venue": item["venue"],
                    "opponent": item["opponent"],
                    "opponent_uid": o_uid,
                    "competition": item["competition"],
                    "jeda": jeda_str,
                    "skuad_plan": plan,
                    "alasan_plan": reason,
                }
            )
        upcoming_df = pd.DataFrame(enriched_up)
    else:
        upcoming_df = pd.DataFrame()
    if recent_rows:
        recent_sorted = sorted(recent_rows, key=lambda r: r["_sort_date"] or datetime.min.date(), reverse=True)[:10]
        enriched_recent: list[dict[str, Any]] = []
        for r in recent_sorted:
            stats_m = tms_by_key.get((r["date"], r["_comp_id"], r["_is_home"]), {})
            rec_item = {
                "date": r["date"],
                "venue": r["venue"],
                "opponent": r["opponent"],
                "skor": r["skor"],
                "hasil": r["hasil"],
                "competition": r["competition"],
                "gf": r["_gf"],
                "ga": r["_ga"],
                "poss": stats_m.get("poss"),
                "shots": stats_m.get("shots"),
                "sot": stats_m.get("sot"),
                "outside_box": stats_m.get("outside_box"),
                "ccc": stats_m.get("ccc"),
                "xg": stats_m.get("xg"),
                "pass_acc": stats_m.get("pass_acc"),
                "cross_att": stats_m.get("cross_att"),
                "cross_acc": stats_m.get("cross_acc"),
                "tackle_acc": stats_m.get("tackle_acc"),
                "header_acc": stats_m.get("header_acc"),
                "fouls": stats_m.get("fouls"),
                "yellows": stats_m.get("yellows"),
                "reds": stats_m.get("reds"),
            }
            enriched_recent.append(rec_item)
        recent_own_df = pd.DataFrame(enriched_recent)
    else:
        recent_own_df = pd.DataFrame()

    return {
        "df_squad": df_squad,
        "clubs": clubs_info,
        "saved_tactics": saved_tactics,
        "season_stats_all": season_stats_all,
        "lf_data": {
            "game_date": str(game_date) if game_date else None,
            "league_name": league_name,
            "league_df": league_df,
            "league_tables": league_tables_dict,
            "upcoming_df": upcoming_df,
            "recent_own_df": recent_own_df,
            "club_map": dict(sorted(club_map.items())),
            "fixtures_warning": fixtures_warning,
        },
    }
