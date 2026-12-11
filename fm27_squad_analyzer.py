"""
FM 27 Squad Analyzer (berbasis fmsave)
=====================================
Aplikasi dashboard interaktif untuk menganalisis skuad Football Manager 27
menggunakan library `fmsave` (baca file `.fm` langsung) atau file CSV hasil
export dari `fmsave`.

Cara menjalankan di komputer lokal:
1. Pastikan Python 3.12+ terpasang.
2. Install dependensi:
   pip install fmsave streamlit pandas plotly
3. Jalankan aplikasi:
   streamlit run fm27_squad_analyzer.py
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import datetime
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

try:
    import fmsave

    FMSAVE_AVAILABLE = True
except ImportError:
    FMSAVE_AVAILABLE = False


# ==============================================================================
# KONFIGURASI HALAMAN
# ==============================================================================
st.set_page_config(
    page_title="FM27 Squad Analyzer",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="auto",
)

st.markdown(
    """
    <style>
    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        font-variant-numeric: tabular-nums;
    }
    .block-container {
        padding-top: 1.4rem;
        padding-bottom: 2.5rem;
        max-width: 1440px;
    }
    h1, h2, h3 {
        letter-spacing: -0.02em;
        font-weight: 600;
        color: #f8fafc;
    }
    .fm-hero {
        background: #11161d;
        border: 1px solid #1e293b;
        border-left: 3px solid #10b981;
        border-radius: 8px;
        padding: 1rem 1.25rem;
        margin-bottom: 1rem;
    }
    .fm-hero-title {
        font-size: 1.45rem;
        font-weight: 700;
        color: #f8fafc;
        margin: 0 0 0.35rem 0;
        letter-spacing: -0.025em;
    }
    .fm-pills {
        display: flex;
        flex-wrap: wrap;
        gap: 0.45rem;
        align-items: center;
    }
    .fm-pill {
        display: inline-block;
        padding: 0.16rem 0.55rem;
        border-radius: 4px;
        font-size: 0.76rem;
        font-weight: 500;
        color: #cbd5e1;
        background: #18202c;
        border: 1px solid #263244;
    }
    .fm-pill-green {
        background: rgba(16, 185, 129, 0.12);
        border-color: rgba(16, 185, 129, 0.32);
        color: #34d399;
        font-weight: 600;
    }
    .fm-card {
        background: #11161d;
        border: 1px solid #1e293b;
        border-radius: 8px;
        padding: 0.9rem 1rem;
        margin-bottom: 0.75rem;
    }
    .fm-card-label {
        font-size: 0.70rem;
        text-transform: uppercase;
        letter-spacing: 0.07em;
        color: #94a3b8;
        font-weight: 600;
        margin-bottom: 0.3rem;
    }
    .fm-card-value {
        font-size: 1.18rem;
        font-weight: 700;
        color: #f8fafc;
        margin-bottom: 0.25rem;
        letter-spacing: -0.015em;
    }
    .fm-card-sub {
        font-size: 0.81rem;
        color: #94a3b8;
        line-height: 1.45;
    }
    div[data-testid="stMetric"] {
        background: #11161d;
        border: 1px solid #1e293b;
        border-radius: 8px;
        padding: 0.75rem 0.95rem;
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.75rem;
        text-transform: uppercase;
        letter-spacing: 0.05em;
        color: #94a3b8;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.4rem;
        font-weight: 700;
        color: #f8fafc;
    }
    button[data-baseweb="tab"] {
        font-size: 0.86rem;
        font-weight: 500;
        padding: 0.45rem 0.85rem;
    }
    @media (max-width: 768px) {
        .block-container { padding-top: 0.8rem; }
        .fm-hero { padding: 0.85rem 0.95rem; }
        .fm-hero-title { font-size: 1.2rem; }
        .fm-pill { font-size: 0.72rem; padding: 0.14rem 0.48rem; }
        .fm-card { padding: 0.75rem 0.85rem; }
        .fm-card-value { font-size: 1.05rem; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

POS_COLORS: dict[str, str] = {
    "GK": "#f59e0b",
    "DF": "#38bdf8",
    "MF": "#10b981",
    "FW": "#f43f5e",
    "Lainnya": "#94a3b8",
}

AGE_COLORS: dict[str, str] = {
    "Youth (<=20)": "#38bdf8",
    "Developing (21-24)": "#10b981",
    "Prime (25-28)": "#f59e0b",
    "Veteran (29+)": "#f43f5e",
}

TECH_ATTRS = [
    "crossing", "dribbling", "finishing", "first_touch", "free_kick_taking",
    "heading", "long_shots", "marking", "passing", "penalty_taking",
    "tackling", "technique",
]
MENTAL_ATTRS = [
    "aggression", "anticipation", "bravery", "composure", "concentration",
    "decisions", "determination", "flair", "leadership", "off_the_ball",
    "positioning", "teamwork", "vision", "work_rate",
]
PHYS_ATTRS = [
    "acceleration", "agility", "balance", "jumping_reach",
    "natural_fitness", "pace", "stamina", "strength",
]


POS_GROUP_ORDER: dict[str, int] = {"GK": 0, "DF": 1, "MF": 2, "FW": 3, "Lainnya": 4}


def _position_sort_key(pos_text: str) -> int:
    """Urutan posisi taktis khas Football Manager dari GK sampai ST."""
    first = str(pos_text or "").split(",")[0].strip().upper()
    rules = [
        (0, r"\bGK\b|GOALKEEPER"),
        (1, r"\bSW\b|\bDC\b|\bCB\b|\bD\s*\([^)]*C[^)]*\)"),
        (2, r"\bDL\b|\bWBL\b|\bD/WB\s*\(L\)|\bD\s*\([^)]*L[^)]*\)"),
        (3, r"\bDR\b|\bWBR\b|\bWB\b|\bD/WB\s*\(R\)|\bD\s*\([^)]*R[^)]*\)|\bFB\b"),
        (4, r"\bDM\b|\bCDM\b"),
        (5, r"\bMC\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"),
        (6, r"\bML\b|(?<!A)\bM\s*\([^)]*L[^)]*\)"),
        (7, r"\bMR\b|(?<!A)\bM\s*\([^)]*R[^)]*\)"),
        (8, r"\bAMC\b|\bAM\s*\([^)]*C[^)]*\)"),
        (9, r"\bAML\b|\bLW\b|\bAM\s*\([^)]*L[^)]*\)"),
        (10, r"\bAMR\b|\bRW\b|\bAM\s*\([^)]*R[^)]*\)"),
        (11, r"\bSTC\b|\bST\b|\bSC\b|\bCF\b|\bFW\b|STRIKER"),
    ]
    for rank, pattern in rules:
        if re.search(pattern, first):
            return rank
    return 99


def _format_money(val: float) -> str:
    """Format nominal uang/gaji agar ringkas dan mudah dibaca."""
    v = float(val or 0)
    if v >= 1_000_000:
        return f"£{v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"£{v / 1_000:.0f}K"
    return f"£{v:,.0f}"


def _tier_badge(ca: int) -> str:
    """Label kualitas pemain berdasarkan Current Ability."""
    if ca >= 155:
        return "Bintang"
    if ca >= 135:
        return "Inti"
    if ca >= 115:
        return "Rotasi"
    return "Prospek"


def _wonderkid_badge(pa: int) -> str:
    """Label potensi wonderkid berdasarkan Potential Ability."""
    if pa >= 165:
        return "Elite"
    if pa >= 150:
        return "Tinggi"
    return "Bagus"


def _compute_pillar_score(df: pd.DataFrame, attrs: list[str]) -> pd.Series:
    """Hitung rata-rata pilar atribut (skala 0-20) yang tersedia di DataFrame."""
    available = [a for a in attrs if a in df.columns]
    if not available:
        return pd.Series(0.0, index=df.index)
    num_df = df[available].apply(pd.to_numeric, errors="coerce")
    return num_df.mean(axis=1).fillna(0.0).round(1)


PLOTLY_CONFIG: dict[str, Any] = {
    "displayModeBar": False,
    "doubleClick": False,
    "scrollZoom": False,
    "showTips": False,
}


def _style_plotly(fig: go.Figure, height: int = 380, legend_bottom: bool = True) -> go.Figure:
    """Terapkan gaya visual modern, bersih, tanpa overlap & nonaktifkan zoom/double-click."""
    legend_cfg = (
        dict(
            orientation="h",
            yanchor="top",
            y=-0.18,
            xanchor="center",
            x=0.5,
            title_text="",
            itemclick=False,
            itemdoubleclick=False,
        )
        if legend_bottom
        else dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="center",
            x=0.5,
            title_text="",
            itemclick=False,
            itemdoubleclick=False,
        )
    )
    fig.update_layout(
        height=height,
        dragmode=False,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        title=dict(x=0.0, xanchor="left", y=0.97, font=dict(size=15)),
        margin=dict(l=24, r=24, t=54, b=68 if legend_bottom else 36),
        legend=legend_cfg,
        hoverlabel=dict(bgcolor="#0f172a", font_color="#f8fafc", bordercolor="#334155"),
    )
    fig.update_xaxes(showgrid=True, gridcolor="rgba(148,163,184,0.12)", zeroline=False, fixedrange=True)
    fig.update_yaxes(showgrid=True, gridcolor="rgba(148,163,184,0.12)", zeroline=False, fixedrange=True)
    return fig


# ==============================================================================
# UTILITAS EKSTRAKSI DATA (KOMPATIBEL DENGAN FMSAVE RECORDS & CSV EXPORT)
# ==============================================================================
ROLE_PROFILES: dict[str, dict[str, float]] = {
    "Sweeper Keeper (GK)": {
        "reflexes": 1.4,
        "one_on_ones": 1.3,
        "handling": 1.2,
        "command_of_area": 1.1,
        "passing": 1.1,
        "decisions": 1.2,
        "agility": 1.1,
    },
    "Ball-Playing Defender (BPD)": {
        "tackling": 1.4,
        "marking": 1.3,
        "heading": 1.2,
        "positioning": 1.3,
        "composure": 1.3,
        "passing": 1.2,
        "decisions": 1.2,
        "pace": 1.1,
        "jumping_reach": 1.1,
    },
    "Wing-Back (WB)": {
        "stamina": 1.4,
        "work_rate": 1.3,
        "pace": 1.3,
        "acceleration": 1.3,
        "crossing": 1.3,
        "tackling": 1.2,
        "dribbling": 1.1,
        "off_the_ball": 1.1,
    },
    "Deep-Lying Playmaker (DLP)": {
        "passing": 1.5,
        "vision": 1.4,
        "decisions": 1.3,
        "composure": 1.3,
        "first_touch": 1.2,
        "technique": 1.2,
        "positioning": 1.1,
        "tackling": 1.0,
    },
    "Box-to-Box Midfielder (BBM)": {
        "stamina": 1.5,
        "work_rate": 1.4,
        "passing": 1.2,
        "tackling": 1.2,
        "off_the_ball": 1.2,
        "decisions": 1.2,
        "dribbling": 1.0,
        "finishing": 1.0,
    },
    "Inside Forward (IF)": {
        "dribbling": 1.4,
        "finishing": 1.3,
        "pace": 1.3,
        "acceleration": 1.3,
        "off_the_ball": 1.3,
        "technique": 1.2,
        "first_touch": 1.1,
        "composure": 1.1,
    },
    "Advanced Forward (AF)": {
        "finishing": 1.5,
        "off_the_ball": 1.4,
        "pace": 1.3,
        "acceleration": 1.3,
        "composure": 1.3,
        "dribbling": 1.2,
        "first_touch": 1.2,
        "anticipation": 1.2,
    },
}


ROLE_POSITION_PATTERNS: dict[str, str] = {
    "Sweeper Keeper (GK)": r"\bGK\b|GOALKEEPER",
    "Ball-Playing Defender (BPD)": r"\bDC\b|\bCB\b|\bSW\b|\bD\s*\([^)]*C[^)]*\)",
    "Wing-Back (WB)": r"\bDL\b|\bDR\b|\bWBL\b|\bWBR\b|\bWB\b|\bFB\b|\bD/WB\b|\bD\s*\([^)]*[LR][^)]*\)",
    "Deep-Lying Playmaker (DLP)": r"\bDM\b|\bMC\b|\bCDM\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)",
    "Box-to-Box Midfielder (BBM)": r"\bMC\b|\bDM\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)",
    "Inside Forward (IF)": r"\bAML\b|\bAMR\b|\bML\b|\bMR\b|\bLW\b|\bRW\b|\bAM\s*\([^)]*[LR][^)]*\)|\bM\s*\([^)]*[LR][^)]*\)",
    "Advanced Forward (AF)": r"\bSTC\b|\bST\b|\bSC\b|\bCF\b|\bFW\b|STRIKER",
}


def _position_matches_role(pos_text: str, role_name: str) -> bool:
    """Cek apakah string posisi pemain cocok dengan role taktik yang dipilih."""
    pattern = ROLE_POSITION_PATTERNS.get(role_name)
    if not pattern:
        return True
    return bool(re.search(pattern, str(pos_text or "").upper()))


def _safe_getattr(obj: Any, path: str, default: Any = None) -> Any:
    """Ambil atribut bersarang dengan aman dari record fmsave."""
    curr = obj
    for part in path.split("."):
        if curr is None:
            return default
        if isinstance(curr, dict):
            curr = curr.get(part, None)
        else:
            curr = getattr(curr, part, None)
    return default if curr is None else curr


def _normalize_position_group(pos_text: str) -> str:
    """Kelompokkan string posisi menjadi GK / DF / MF / FW."""
    p = str(pos_text or "").upper()
    if "GK" in p or "GOALKEEPER" in p:
        return "GK"
    if any(k in p for k in ["DC", "DL", "DR", "WBL", "WBR", "D (", "WB", "CB", "FB", "DEF"]):
        return "DF"
    if any(k in p for k in ["DM", "MC", "ML", "MR", "AMC", "AML", "AMR", "M (", "AM", "MID"]):
        return "MF"
    if any(k in p for k in ["ST", "SC", "FW", "ATT", "STRIKER"]):
        return "FW"
    return "Lainnya"


def _format_team_label(slot: Any) -> str:
    """Ubah team_slot fmsave menjadi label tim yang mudah dibaca."""
    if slot is None or pd.isna(slot):
        return "Tidak Diketahui"
    s = int(slot)
    if s == 0:
        return "Tim Utama"
    return f"Tim Cadangan/Youth (Slot {s})"


def _format_positions(p: Any) -> str:
    """Format posisi pemain dari record fmsave menjadi string rapi."""
    nat = _safe_getattr(p, "natural_positions")
    if isinstance(nat, (list, tuple)) and nat:
        return ", ".join(str(x) for x in nat if x)
    if nat:
        return str(nat)

    acc = _safe_getattr(p, "accomplished_positions")
    if isinstance(acc, (list, tuple)) and acc:
        return ", ".join(str(x) for x in acc if x)

    pos_raw = (
        _safe_getattr(p, "positions.natural_summary")
        or _safe_getattr(p, "positions.best")
        or _safe_getattr(p, "position")
        or ""
    )
    return str(pos_raw)


def extract_players_from_fmsave(save_path: str, club_uid: int | None = None) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Baca file .fm menggunakan library fmsave dan kembalikan DataFrame standar + daftar klub."""
    if not FMSAVE_AVAILABLE:
        raise RuntimeError("Library `fmsave` belum terpasang. Jalankan: pip install fmsave")

    with fmsave.open(save_path) as career_save:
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

        target_uid = club_uid
        if target_uid is None and clubs_info:
            target_uid = clubs_info[0]["club_uid"]

        players_table = career_save.players()
        if target_uid is not None:
            players_table = players_table.where(club_uid=target_uid)

        rows: list[dict[str, Any]] = []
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

            rows.append(row)

    df = pd.DataFrame(rows)
    if not df.empty:
        df["headroom"] = df["pa"] - df["ca"]
    return df, clubs_info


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


def compute_role_fit(df: pd.DataFrame, role_name: str) -> pd.Series:
    """Hitung skor kecocokan role (skala 0-100) berdasarkan bobot atribut."""
    weights = ROLE_PROFILES[role_name]
    total_weight = sum(weights.values())
    scores = pd.Series(0.0, index=df.index)
    for attr, weight in weights.items():
        if attr in df.columns:
            scores += pd.to_numeric(df[attr], errors="coerce").fillna(0) * weight
    return ((scores / (20.0 * total_weight)) * 100.0).round(1)


def analyze_transfer_recommendations(df: pd.DataFrame) -> dict[str, Any]:
    """Analisis otomatis kebutuhan beli, pinjam masuk, pinjamkan keluar, dan jual pemain."""
    squad_avg_ca = float(df["ca"].mean()) if not df.empty else 120.0
    median_wage = float(df["wage_pw"].median()) if not df.empty else 0.0
    on_loan_series = df["on_loan"].fillna(False).astype(bool) if "on_loan" in df.columns else pd.Series(False, index=df.index)

    # 1. Kebutuhan Beli & Pinjam Masuk berdasarkan kedalaman, kualitas, dan usia per lini
    ideal_min = {"GK": 2, "DF": 6, "MF": 5, "FW": 3}
    line_labels = {"GK": "Kiper (GK)", "DF": "Bek (DF)", "MF": "Gelandang (MF)", "FW": "Penyerang (FW)"}
    buy_needs: list[dict[str, Any]] = []
    loan_in_needs: list[dict[str, Any]] = []

    for pg in ["GK", "DF", "MF", "FW"]:
        sub = df[df["pos_group"] == pg]
        cnt = len(sub)
        avg_ca_line = float(sub["ca"].mean()) if cnt > 0 else 0.0
        avg_age_line = float(sub["age"].mean()) if cnt > 0 else 0.0
        has_youth = bool((sub["age"] <= 22).any()) if cnt > 0 else False

        reasons: list[str] = []
        urgency = ""
        action = ""
        if cnt < ideal_min[pg]:
            reasons.append(f"Kedalaman tipis ({cnt}/{ideal_min[pg]} pemain)")
            urgency = "🔴 Mendesak"
            action = "Beli Permanen / Pinjam Masuk"
            loan_in_needs.append(
                {
                    "pos_group": pg,
                    "lini": line_labels[pg],
                    "stok": cnt,
                    "ideal": ideal_min[pg],
                    "target_ca": int(max(100, round(squad_avg_ca - 5))),
                    "alasan": f"Butuh tambahan cepat ({cnt} dari minimal {ideal_min[pg]} pemain)",
                }
            )
        if cnt > 0 and avg_ca_line < squad_avg_ca - 5:
            reasons.append(f"Rata-rata CA lini ({avg_ca_line:.0f}) di bawah standar skuad ({squad_avg_ca:.0f})")
            if not urgency:
                urgency = "🟡 Upgrade Inti"
                action = "Beli Starter"
        if cnt > 0 and avg_age_line >= 28.0 and not has_youth:
            reasons.append(f"Lini menua (rata-rata {avg_age_line:.1f} thn, minim pemain <=22)")
            if not urgency:
                urgency = "🟢 Regenerasi"
                action = "Beli Pemain Muda"

        if reasons:
            buy_needs.append(
                {
                    "pos_group": pg,
                    "lini": line_labels[pg],
                    "urgensi": urgency,
                    "aksi": action,
                    "target_ca": int(max(105, round(squad_avg_ca + 2))),
                    "alasan": " • ".join(reasons),
                }
            )

    # 2. Rekomendasi Pinjamkan Keluar (Loan Out)
    own_players = df[~on_loan_series].copy()
    loan_out_rows: list[dict[str, Any]] = []
    for _, p in own_players.iterrows():
        age = int(p["age"])
        ca = int(p["ca"])
        pa = int(p["pa"])
        headroom = int(p["headroom"])
        if age <= 21 and ca < (squad_avg_ca - 8) and (headroom >= 15 or pa >= squad_avg_ca):
            loan_out_rows.append(
                {
                    "name": p["name"],
                    "position": p["position"],
                    "age": age,
                    "ca": ca,
                    "pa": pa,
                    "headroom": headroom,
                    "alasan": f"Butuh menit bermain untuk kejar PA {pa} (+{headroom})",
                }
            )
    loan_out_df = (
        pd.DataFrame(loan_out_rows).sort_values(["pa", "headroom"], ascending=False)
        if loan_out_rows
        else pd.DataFrame(columns=["name", "position", "age", "ca", "pa", "headroom", "alasan"])
    )

    # 3. Rekomendasi Jual / Lepas (Sell)
    sell_rows: list[dict[str, Any]] = []
    for _, p in own_players.iterrows():
        age = int(p["age"])
        ca = int(p["ca"])
        pa = int(p["pa"])
        headroom = int(p["headroom"])
        wage = float(p.get("wage_pw", 0) or 0)
        val = float(p.get("market_value", 0) or 0)
        contract_str = str(p.get("contract_expires", "") or "")

        sell_reasons: list[str] = []
        priority = ""
        if age >= 29 and ca < (squad_avg_ca - 4):
            sell_reasons.append("Veteran dengan CA di bawah rata-rata skuad")
            priority = "🔴 Prioritas Jual"
        if age >= 27 and median_wage > 0 and wage > median_wage * 1.15 and ca < squad_avg_ca:
            sell_reasons.append("Beban gaji tinggi dibanding kontribusi CA")
            priority = "🔴 Prioritas Jual"
        if age >= 24 and headroom <= 5 and ca < (squad_avg_ca - 10):
            sell_reasons.append("Potensi mentok & jauh di bawah standar skuad")
            if not priority:
                priority = "🟡 Pertimbangkan Jual"

        if sell_reasons:
            sell_rows.append(
                {
                    "name": p["name"],
                    "position": p["position"],
                    "age": age,
                    "ca": ca,
                    "pa": pa,
                    "wage_pw": wage,
                    "market_value": val,
                    "contract_expires": contract_str,
                    "prioritas": priority,
                    "alasan": " • ".join(sell_reasons),
                }
            )
    sell_df = (
        pd.DataFrame(sell_rows).sort_values(["prioritas", "wage_pw"], ascending=[True, False])
        if sell_rows
        else pd.DataFrame(
            columns=["name", "position", "age", "ca", "pa", "wage_pw", "market_value", "contract_expires", "prioritas", "alasan"]
        )
    )

    return {
        "buy_needs": buy_needs,
        "loan_in_needs": loan_in_needs,
        "loan_out_df": loan_out_df,
        "sell_df": sell_df,
    }


@st.cache_data(show_spinner=False)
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


# ==============================================================================
# UTILITAS TAKTIK, FORMASI & BEST XI PITCH
# ==============================================================================
FORMATIONS: dict[str, list[dict[str, Any]]] = {
    "4-3-3 DM Wide": [
        {"slot": "GK", "role": "Sweeper Keeper", "x": 50, "y": 8, "pattern": r"\bGK\b|GOALKEEPER"},
        {"slot": "DL", "role": "Wing-Back (L)", "x": 14, "y": 26, "pattern": r"\bDL\b|\bWBL\b|\bD/WB\s*\(L\)|\bD\s*\([^)]*L[^)]*\)"},
        {"slot": "DCL", "role": "Ball-Playing Def", "x": 37, "y": 23, "pattern": r"\bDC\b|\bCB\b|\bSW\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DCR", "role": "Ball-Playing Def", "x": 63, "y": 23, "pattern": r"\bDC\b|\bCB\b|\bSW\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DR", "role": "Wing-Back (R)", "x": 86, "y": 26, "pattern": r"\bDR\b|\bWBR\b|\bD/WB\s*\(R\)|\bD\s*\([^)]*R[^)]*\)"},
        {"slot": "DM", "role": "Deep-Lying PM", "x": 50, "y": 42, "pattern": r"\bDM\b|\bCDM\b|\bMC\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "MCL", "role": "Box-to-Box", "x": 32, "y": 58, "pattern": r"\bMC\b|\bDM\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "MCR", "role": "Mezzala / CM", "x": 68, "y": 58, "pattern": r"\bMC\b|\bAMC\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "AML", "role": "Inside Forward", "x": 18, "y": 76, "pattern": r"\bAML\b|\bML\b|\bLW\b|\bAM\s*\([^)]*L[^)]*\)"},
        {"slot": "AMR", "role": "Inside Forward", "x": 82, "y": 76, "pattern": r"\bAMR\b|\bMR\b|\bRW\b|\bAM\s*\([^)]*R[^)]*\)"},
        {"slot": "ST", "role": "Advanced Forward", "x": 50, "y": 89, "pattern": r"\bSTC\b|\bST\b|\bSC\b|\bCF\b|\bFW\b|STRIKER"},
    ],
    "4-2-3-1 DM AM Wide": [
        {"slot": "GK", "role": "Sweeper Keeper", "x": 50, "y": 8, "pattern": r"\bGK\b|GOALKEEPER"},
        {"slot": "DL", "role": "Wing-Back (L)", "x": 14, "y": 25, "pattern": r"\bDL\b|\bWBL\b|\bD/WB\s*\(L\)|\bD\s*\([^)]*L[^)]*\)"},
        {"slot": "DCL", "role": "Ball-Playing Def", "x": 37, "y": 22, "pattern": r"\bDC\b|\bCB\b|\bSW\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DCR", "role": "Ball-Playing Def", "x": 63, "y": 22, "pattern": r"\bDC\b|\bCB\b|\bSW\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DR", "role": "Wing-Back (R)", "x": 86, "y": 25, "pattern": r"\bDR\b|\bWBR\b|\bD/WB\s*\(R\)|\bD\s*\([^)]*R[^)]*\)"},
        {"slot": "DML", "role": "Deep-Lying PM", "x": 36, "y": 43, "pattern": r"\bDM\b|\bMC\b|\bCDM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "DMR", "role": "Segundo Volante", "x": 64, "y": 43, "pattern": r"\bDM\b|\bMC\b|\bCDM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "AML", "role": "Inside Forward", "x": 18, "y": 69, "pattern": r"\bAML\b|\bML\b|\bLW\b|\bAM\s*\([^)]*L[^)]*\)"},
        {"slot": "AMC", "role": "Attacking Mid", "x": 50, "y": 69, "pattern": r"\bAMC\b|\bAM\s*\([^)]*C[^)]*\)|\bMC\b"},
        {"slot": "AMR", "role": "Inside Forward", "x": 82, "y": 69, "pattern": r"\bAMR\b|\bMR\b|\bRW\b|\bAM\s*\([^)]*R[^)]*\)"},
        {"slot": "ST", "role": "Advanced Forward", "x": 50, "y": 89, "pattern": r"\bSTC\b|\bST\b|\bSC\b|\bCF\b|\bFW\b|STRIKER"},
    ],
    "3-4-2-1": [
        {"slot": "GK", "role": "Sweeper Keeper", "x": 50, "y": 8, "pattern": r"\bGK\b|GOALKEEPER"},
        {"slot": "DCL", "role": "Wide CB (L)", "x": 24, "y": 24, "pattern": r"\bDC\b|\bCB\b|\bDL\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DCC", "role": "Ball-Playing Def", "x": 50, "y": 22, "pattern": r"\bDC\b|\bCB\b|\bSW\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DCR", "role": "Wide CB (R)", "x": 76, "y": 24, "pattern": r"\bDC\b|\bCB\b|\bDR\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "WBL", "role": "Wing-Back (L)", "x": 13, "y": 50, "pattern": r"\bWBL\b|\bDL\b|\bML\b|\bD/WB\s*\(L\)|\bD\s*\([^)]*L[^)]*\)"},
        {"slot": "MCL", "role": "Deep-Lying PM", "x": 38, "y": 48, "pattern": r"\bDM\b|\bMC\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "MCR", "role": "Box-to-Box", "x": 62, "y": 48, "pattern": r"\bMC\b|\bDM\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "WBR", "role": "Wing-Back (R)", "x": 87, "y": 50, "pattern": r"\bWBR\b|\bDR\b|\bMR\b|\bD/WB\s*\(R\)|\bD\s*\([^)]*R[^)]*\)"},
        {"slot": "AMCL", "role": "Shadow Striker", "x": 33, "y": 71, "pattern": r"\bAMC\b|\bAML\b|\bAM\s*\([^)]*[CL][^)]*\)"},
        {"slot": "AMCR", "role": "Adv Playmaker", "x": 67, "y": 71, "pattern": r"\bAMC\b|\bAMR\b|\bAM\s*\([^)]*[CR][^)]*\)"},
        {"slot": "ST", "role": "Advanced Forward", "x": 50, "y": 89, "pattern": r"\bSTC\b|\bST\b|\bSC\b|\bCF\b|\bFW\b|STRIKER"},
    ],
    "4-4-2": [
        {"slot": "GK", "role": "Sweeper Keeper", "x": 50, "y": 8, "pattern": r"\bGK\b|GOALKEEPER"},
        {"slot": "DL", "role": "Full-Back (L)", "x": 14, "y": 26, "pattern": r"\bDL\b|\bWBL\b|\bD/WB\s*\(L\)|\bD\s*\([^)]*L[^)]*\)"},
        {"slot": "DCL", "role": "Ball-Playing Def", "x": 37, "y": 23, "pattern": r"\bDC\b|\bCB\b|\bSW\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DCR", "role": "Central Def", "x": 63, "y": 23, "pattern": r"\bDC\b|\bCB\b|\bSW\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DR", "role": "Full-Back (R)", "x": 86, "y": 26, "pattern": r"\bDR\b|\bWBR\b|\bD/WB\s*\(R\)|\bD\s*\([^)]*R[^)]*\)"},
        {"slot": "ML", "role": "Inverted Winger", "x": 15, "y": 56, "pattern": r"\bML\b|\bAML\b|\bLW\b|\bAM\s*\([^)]*L[^)]*\)"},
        {"slot": "MCL", "role": "Deep-Lying PM", "x": 38, "y": 52, "pattern": r"\bMC\b|\bDM\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "MCR", "role": "Box-to-Box", "x": 62, "y": 52, "pattern": r"\bMC\b|\bDM\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "MR", "role": "Winger (R)", "x": 85, "y": 56, "pattern": r"\bMR\b|\bAMR\b|\bRW\b|\bAM\s*\([^)]*R[^)]*\)"},
        {"slot": "STL", "role": "Deep-Lying Fwd", "x": 36, "y": 86, "pattern": r"\bSTC\b|\bST\b|\bSC\b|\bCF\b|\bAMC\b|STRIKER"},
        {"slot": "STR", "role": "Advanced Forward", "x": 64, "y": 86, "pattern": r"\bSTC\b|\bST\b|\bSC\b|\bCF\b|\bFW\b|STRIKER"},
    ],
    "3-5-2": [
        {"slot": "GK", "role": "Sweeper Keeper", "x": 50, "y": 8, "pattern": r"\bGK\b|GOALKEEPER"},
        {"slot": "DCL", "role": "Wide CB (L)", "x": 24, "y": 24, "pattern": r"\bDC\b|\bCB\b|\bDL\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DCC", "role": "Ball-Playing Def", "x": 50, "y": 22, "pattern": r"\bDC\b|\bCB\b|\bSW\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DCR", "role": "Wide CB (R)", "x": 76, "y": 24, "pattern": r"\bDC\b|\bCB\b|\bDR\b|\bD\s*\([^)]*C[^)]*\)"},
        {"slot": "DM", "role": "Anchor / DLP", "x": 50, "y": 41, "pattern": r"\bDM\b|\bCDM\b|\bMC\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "WBL", "role": "Wing-Back (L)", "x": 13, "y": 54, "pattern": r"\bWBL\b|\bDL\b|\bML\b|\bD/WB\s*\(L\)|\bD\s*\([^)]*L[^)]*\)"},
        {"slot": "MCL", "role": "Box-to-Box", "x": 35, "y": 59, "pattern": r"\bMC\b|\bDM\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "MCR", "role": "Mezzala / CM", "x": 65, "y": 59, "pattern": r"\bMC\b|\bAMC\b|\bCM\b|(?<!A)\bM\s*\([^)]*C[^)]*\)"},
        {"slot": "WBR", "role": "Wing-Back (R)", "x": 87, "y": 54, "pattern": r"\bWBR\b|\bDR\b|\bMR\b|\bD/WB\s*\(R\)|\bD\s*\([^)]*R[^)]*\)"},
        {"slot": "STL", "role": "Deep-Lying Fwd", "x": 36, "y": 86, "pattern": r"\bSTC\b|\bST\b|\bSC\b|\bCF\b|\bAMC\b|STRIKER"},
        {"slot": "STR", "role": "Advanced Forward", "x": 64, "y": 86, "pattern": r"\bSTC\b|\bST\b|\bSC\b|\bCF\b|\bFW\b|STRIKER"},
    ],
}

TACTICAL_STYLES: dict[str, dict[str, Any]] = {
    "Gegenpress": {
        "attrs": ["stamina", "work_rate", "pace", "acceleration", "aggression", "anticipation", "teamwork"],
        "mentality": "Positive / Attacking",
        "instruksi": "High Press • Counter-Press • Higher Tempo • High Defensive Line",
        "desc": "Cocok untuk skuad atletis dengan stamina, kecepatan, dan work rate tinggi.",
    },
    "Tiki-Taka (Possession)": {
        "attrs": ["passing", "first_touch", "technique", "vision", "composure", "decisions", "off_the_ball"],
        "mentality": "Positive",
        "instruksi": "Shorter Passing • Play Out of Defence • Work Ball Into Box • Counter-Press",
        "desc": "Dominasi penguasaan bola untuk skuad dengan teknik, umpan, dan visi superior.",
    },
    "Vertical Tiki-Taka": {
        "attrs": ["passing", "off_the_ball", "first_touch", "dribbling", "pace", "decisions", "anticipation"],
        "mentality": "Positive",
        "instruksi": "Shorter/Standard Passing • Slightly Higher Tempo • Pass Into Space • Counter",
        "desc": "Kombinasi umpan pendek cepat yang langsung menusuk vertikal ke kotak penalti.",
    },
    "Wing Play": {
        "attrs": ["crossing", "pace", "acceleration", "dribbling", "heading", "jumping_reach", "off_the_ball"],
        "mentality": "Balanced / Positive",
        "instruksi": "Focus Play Down Left & Right • Overlap • Early/Mixed Crosses",
        "desc": "Memaksimalkan kecepatan sayap/wing-back dan duel udara di kotak penalti.",
    },
    "Fluid Counter-Attack": {
        "attrs": ["positioning", "tackling", "marking", "concentration", "pace", "passing", "composure"],
        "mentality": "Cautious / Balanced",
        "instruksi": "Mid Block • Regroup • Counter • More Direct Passing • Pass Into Space",
        "desc": "Disiplin bertahan rapat lalu menghukum lawan lewat transisi serangan balik cepat.",
    },
}


def select_best_xi(df: pd.DataFrame, formation_name: str) -> tuple[pd.DataFrame, float, int]:
    """Pilih Best XI otomatis untuk formasi tertentu dan kembalikan (xi_df, avg_ca, natural_count)."""
    slots = FORMATIONS[formation_name]
    used_indices: set[Any] = set()
    picked_rows: list[dict[str, Any]] = []
    natural_count = 0

    for slot_def in slots:
        pattern = slot_def["pattern"]
        remaining = df[~df.index.isin(used_indices)]
        if remaining.empty:
            break

        matches = remaining[remaining["position"].astype(str).str.upper().str.contains(pattern, regex=True, na=False)]
        if not matches.empty:
            chosen = matches.sort_values(["ca", "pa"], ascending=False).iloc[0]
            status = "✅ Natural"
            natural_count += 1
        else:
            chosen = remaining.sort_values(["ca", "pa"], ascending=False).iloc[0]
            status = "⚠️ Out of Pos"

        used_indices.add(chosen.name)
        picked_rows.append(
            {
                "slot": slot_def["slot"],
                "role": slot_def["role"],
                "x": slot_def["x"],
                "y": slot_def["y"],
                "name": chosen["name"],
                "position": chosen["position"],
                "pos_group": chosen["pos_group"],
                "age": int(chosen["age"]),
                "ca": int(chosen["ca"]),
                "pa": int(chosen["pa"]),
                "status": status,
            }
        )

    xi_df = pd.DataFrame(picked_rows)
    avg_ca_xi = float(xi_df["ca"].mean()) if not xi_df.empty else 0.0
    return xi_df, avg_ca_xi, natural_count


def evaluate_tactical_styles(df: pd.DataFrame) -> pd.DataFrame:
    """Hitung kecocokan 5 gaya main (skala 0-100) berdasarkan rata-rata atribut skuad."""
    rows: list[dict[str, Any]] = []
    for style_name, cfg in TACTICAL_STYLES.items():
        avail = [a for a in cfg["attrs"] if a in df.columns]
        if avail:
            score = float(df[avail].apply(pd.to_numeric, errors="coerce").mean().mean())
            fit_pct = round((score / 20.0) * 100.0, 1)
        else:
            fit_pct = 0.0
        rows.append(
            {
                "gaya_main": style_name,
                "kecocokan_%": fit_pct,
                "mentality": cfg["mentality"],
                "instruksi": cfg["instruksi"],
                "desc": cfg["desc"],
            }
        )
    return pd.DataFrame(rows).sort_values("kecocokan_%", ascending=False).reset_index(drop=True)


def build_pitch_figure(xi_df: pd.DataFrame, formation_name: str) -> go.Figure:
    """Gambar visual lapangan sepak bola taktis yang lega di desktop maupun mobile."""
    fig = go.Figure()

    # Garis lapangan (koordinat 0..100 x 0..100)
    line_style = dict(color="rgba(255, 255, 255, 0.32)", width=1.5)
    shapes = [
        dict(type="rect", x0=3, y0=3, x1=97, y1=97, line=line_style, fillcolor="rgba(16, 185, 129, 0.10)"),
        dict(type="line", x0=3, y0=50, x1=97, y1=50, line=line_style),
        dict(type="circle", x0=37, y0=41, x1=63, y1=59, line=line_style),
        dict(type="rect", x0=22, y0=3, x1=78, y1=18, line=line_style),
        dict(type="rect", x0=36, y0=3, x1=64, y1=9, line=line_style),
        dict(type="rect", x0=22, y0=82, x1=78, y1=97, line=line_style),
        dict(type="rect", x0=36, y0=91, x1=64, y1=97, line=line_style),
    ]

    if not xi_df.empty:
        colors = [
            "#f59e0b" if row["status"].startswith("⚠️") else POS_COLORS.get(row["pos_group"], "#10b981")
            for _, row in xi_df.iterrows()
        ]
        # Label ringkas supaya tidak bertabrakan/dempet di layar HP
        short_names = []
        for _, r in xi_df.iterrows():
            last = str(r["name"]).split()[-1]
            if len(last) > 10:
                last = last[:9] + "…"
            short_names.append(f"<b>{last}</b><br><span style='font-size:10px;opacity:0.88'>{r['slot']} • {r['ca']}</span>")

        hover_texts = [
            f"<b>{r['name']}</b><br>Slot: {r['slot']} ({r['role']})<br>Posisi Asli: {r['position']}<br>"
            f"Usia: {r['age']} thn • CA: {r['ca']} / PA: {r['pa']}<br>Status: {r['status']}"
            for _, r in xi_df.iterrows()
        ]
        fig.add_trace(
            go.Scatter(
                x=xi_df["x"],
                y=xi_df["y"],
                mode="markers+text",
                marker=dict(size=22, color=colors, line=dict(width=2.0, color="#f8fafc")),
                text=short_names,
                textposition="bottom center",
                textfont=dict(size=10, color="#f8fafc"),
                hovertext=hover_texts,
                hoverinfo="text",
                showlegend=False,
            )
        )

    fig.update_layout(
        title=dict(text=f"Visual Formasi — {formation_name}", x=0.0, xanchor="left", font=dict(size=15)),
        shapes=shapes,
        dragmode=False,
        xaxis=dict(range=[0, 100], visible=False, fixedrange=True),
        yaxis=dict(range=[-3, 101], visible=False, fixedrange=True),
        height=600,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=8, t=44, b=12),
        hoverlabel=dict(bgcolor="#0f172a", font_color="#f8fafc", bordercolor="#334155"),
    )
    return fig


@st.cache_data(show_spinner=False)
def extract_saved_tactics_from_fmsave(save_path: str, club_uid: int | None) -> list[dict[str, Any]]:
    """Baca taktik tersimpan milik klub dari file .fm menggunakan fmsave."""
    if not FMSAVE_AVAILABLE or not save_path or not os.path.exists(save_path):
        return []
    result: list[dict[str, Any]] = []
    with fmsave.open(save_path) as career_save:
        tactics_table = career_save.tactics()
        if club_uid is not None:
            tactics_table = tactics_table.where(club_uid=club_uid)
        for t in tactics_table:
            if _safe_getattr(t, "team_slot") not in (0, None):
                continue
            mentality_obj = _safe_getattr(t, "mentality")
            mentality_val = getattr(mentality_obj, "value", mentality_obj)
            mentality_name = getattr(mentality_val, "name", str(mentality_val or "Unknown")).replace("_", " ").title()

            slots_list: list[dict[str, str]] = []
            for s in (_safe_getattr(t, "slots") or []):
                in_pos = [
                    getattr(getattr(p, "value", p), "name", str(p)).replace("_", " ").title()
                    for p in (_safe_getattr(s, "in_possession_positions") or [])
                ]
                out_pos = [
                    getattr(getattr(p, "value", p), "name", str(p)).replace("_", " ").title()
                    for p in (_safe_getattr(s, "out_of_possession_positions") or [])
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
            result.append(
                {
                    "name": str(_safe_getattr(t, "name") or f"Taktik #{_safe_getattr(t, 'index', 0)}"),
                    "style_name": str(_safe_getattr(t, "style_name") or "-"),
                    "mentality": mentality_name,
                    "slots": slots_list,
                }
            )
    return result


# ==============================================================================
# UTILITAS HIDDEN ATTRIBUTES, PERFORMA MUSIM, KLASEMEN, JADWAL & ANALISIS LAWAN
# ==============================================================================
def _hidden_profile_badge(row: pd.Series) -> str:
    """Ringkas karakter hidden attributes pemain menjadi label visual."""
    tags: list[str] = []
    imp = int(pd.to_numeric(row.get("important_matches", 0), errors="coerce") or 0)
    cons = int(pd.to_numeric(row.get("consistency", 0), errors="coerce") or 0)
    inj = int(pd.to_numeric(row.get("injury_proneness", 0), errors="coerce") or 0)
    vers = int(pd.to_numeric(row.get("versatility", 0), errors="coerce") or 0)
    dirt = int(pd.to_numeric(row.get("dirtiness", 0), errors="coerce") or 0)

    if imp >= 14:
        tags.append("🔥 Big-Game")
    elif 0 < imp <= 8:
        tags.append("😬 Gugup Laga Besar")
    if cons >= 14:
        tags.append("🎯 Konsisten")
    elif 0 < cons <= 8:
        tags.append("📉 Inkonsisten")
    if inj >= 13:
        tags.append("🏥 Rawan Cedera")
    if vers >= 15:
        tags.append("🔄 Serba Bisa")
    if dirt >= 14:
        tags.append("🟨 Agresif")
    return " • ".join(tags) if tags else "⚖️ Standar"


@st.cache_data(show_spinner=False)
def extract_season_stats_from_fmsave(
    save_path: str,
    club_uid: int | None,
    kind_name: str = "OVERALL",
) -> pd.DataFrame:
    """Baca statistik performa musim pemain dari file .fm menggunakan fmsave."""
    if not FMSAVE_AVAILABLE or not save_path or not os.path.exists(save_path):
        return pd.DataFrame()

    rows: list[dict[str, Any]] = []
    with fmsave.open(save_path) as career_save:
        stats_table = career_save.player_season_stats()
        if club_uid is not None:
            stats_table = stats_table.where(club_uid=club_uid)

        for s in stats_table:
            if _safe_getattr(s, "team_slot") not in (0, None):
                continue
            k_obj = _safe_getattr(s, "kind")
            k_str = getattr(k_obj, "name", str(k_obj or "")).upper()
            if kind_name != "ALL" and k_str != kind_name:
                continue

            starts = int(_safe_getattr(s, "starts", 0) or 0)
            subs = int(_safe_getattr(s, "substitute_appearances", 0) or 0)
            apps = starts + subs
            minutes = int(_safe_getattr(s, "minutes", 0) or 0)
            if apps == 0 and minutes == 0:
                continue

            rating = _safe_getattr(s, "average_rating")
            rows.append(
                {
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

    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values(["avg_rating", "goals"], ascending=False).reset_index(drop=True)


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


FM_COMPETITION_DB_NAMES: dict[int, str] = {
    11: "Premier League",
    12: "EFL Championship",
    13: "EFL League One",
    14: "EFL League Two",
    16: "Ligue 1",
    22: "Bundesliga",
    29: "Eredivisie",
    32: "Serie A",
    60: "Liga Portugal",
    67: "La Liga",
    104551: "Friendly Match",
    1301394: "UEFA Champions League",
    1301396: "UEFA Europa League",
    1301397: "UEFA Super Cup",
    1301426: "FA Cup",
    1301427: "Carabao Cup",
    1301428: "FA Community Shield",
    1301429: "EFL Trophy",
    2000018094: "UEFA Conference League",
}


def _resolve_competition_name(comp_id: Any, comp_name: Any, comp_db_map: dict[int, tuple[int | None, str | None]]) -> str:
    """Resolve nama kompetisi dari fmsave (nama langsung, tabel competitions, atau database_id FM)."""
    if comp_name:
        return str(comp_name)
    if comp_id is None:
        return "Friendly Match"
    db_id, c_name = comp_db_map.get(int(comp_id), (None, None))
    if c_name:
        return str(c_name)
    if db_id is None:
        return "Friendly Match"
    if db_id in FM_COMPETITION_DB_NAMES:
        return FM_COMPETITION_DB_NAMES[db_id]
    return f"Kompetisi #{db_id}"


@st.cache_data(show_spinner=False)
def extract_league_and_fixtures_from_fmsave(save_path: str, club_uid: int | None) -> dict[str, Any]:
    """Baca klasemen liga lengkap (termasuk tim 0 poin dari jadwal), jadwal, hasil, dan nama kompetisi."""
    empty_res: dict[str, Any] = {
        "game_date": None,
        "league_name": "",
        "league_df": pd.DataFrame(),
        "upcoming_df": pd.DataFrame(),
        "recent_own_df": pd.DataFrame(),
        "club_map": {},
    }
    if not FMSAVE_AVAILABLE or not save_path or not os.path.exists(save_path):
        return empty_res

    with fmsave.open(save_path) as career_save:
        info = career_save.info
        game_date = _safe_getattr(info, "game_date")
        comp_db_map: dict[int, tuple[int | None, str | None]] = {
            int(_safe_getattr(c, "id")): (_safe_getattr(c, "database_id"), _safe_getattr(c, "name"))
            for c in career_save.competitions()
            if _safe_getattr(c, "id") is not None
        }

        # 1. Identifikasi liga utama klub dari league_tables()
        league_name = ""
        main_comp_id: int | None = None
        league_rows_by_uid: dict[int, dict[str, Any]] = {}
        club_map: dict[str, int] = {}

        for tbl in career_save.league_tables():
            rows_in_tbl = list(_safe_getattr(tbl, "rows") or [])
            has_club = any(
                _safe_getattr(r, "club_uid") == club_uid and _safe_getattr(r, "team_slot") in (0, None)
                for r in rows_in_tbl
            )
            if has_club and main_comp_id is None:
                main_comp_id = _safe_getattr(tbl, "competition_id")
                league_name = _resolve_competition_name(
                    main_comp_id, _safe_getattr(tbl, "competition_name"), comp_db_map
                )
                for r in rows_in_tbl:
                    c_uid = _safe_getattr(r, "club_uid")
                    c_name = str(_safe_getattr(r, "club_name") or _safe_getattr(r, "club_short_name") or f"Club {c_uid}")
                    gf = int(_safe_getattr(r, "goals_for", 0) or 0)
                    ga = int(_safe_getattr(r, "goals_against", 0) or 0)
                    if c_uid is not None:
                        if c_uid != club_uid:
                            club_map[c_name] = int(c_uid)
                        league_rows_by_uid[int(c_uid)] = {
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

        # 2. Baca semua fixtures: untuk jadwal klub kita & melengkapi klasemen liga (posisi 12-20 yang belum ada di league_tables)
        all_fixtures = list(career_save.fixtures())

        # Tentukan season_start_year musim berjalan untuk liga utama
        current_season_year: int | None = None
        if main_comp_id is not None:
            season_years = [
                int(_safe_getattr(fx, "season_start_year"))
                for fx in all_fixtures
                if _safe_getattr(fx, "competition_id") == main_comp_id
                and _safe_getattr(fx, "season_start_year") is not None
            ]
            if season_years:
                current_season_year = max(season_years)
            elif game_date is not None:
                current_season_year = game_date.year if game_date.month >= 7 else game_date.year - 1

        # Bangun statistik lengkap musim berjalan dari fixtures liga utama untuk melengkapi tim yang hilang (misal tim 0 poin)
        fx_standings: dict[int, dict[str, Any]] = {}
        if main_comp_id is not None:
            for fx in all_fixtures:
                if _safe_getattr(fx, "competition_id") != main_comp_id:
                    continue
                fx_sy = _safe_getattr(fx, "season_start_year")
                if current_season_year is not None and fx_sy is not None and int(fx_sy) != current_season_year:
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
                            "club": nm_k,
                            "club_uid": uid_k,
                            "played": 0,
                            "won": 0,
                            "drawn": 0,
                            "lost": 0,
                            "gf": 0,
                            "ga": 0,
                            "gd": 0,
                            "points": 0,
                        }
                    if uid_k != club_uid:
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

        # Gabungkan league_tables() dengan tim musim berjalan dari fixtures (agar lengkap 20 klub!)
        merged_league: dict[int, dict[str, Any]] = {}
        for uid_k, row_fx in fx_standings.items():
            merged_league[uid_k] = league_rows_by_uid.get(uid_k, row_fx)
        for uid_k, row_lt in league_rows_by_uid.items():
            if uid_k not in merged_league:
                merged_league[uid_k] = row_lt

        # 3. Jadwal & hasil tim utama klub kita (termasuk Premier League, UCL, FA Cup, Carabao Cup, Friendly)
        upcoming_rows: list[dict[str, Any]] = []
        recent_rows: list[dict[str, Any]] = []

        for fx in all_fixtures:
            h_uid = _safe_getattr(fx, "home_club_uid")
            a_uid = _safe_getattr(fx, "away_club_uid")
            h_slot = _safe_getattr(fx, "home_team_slot")
            a_slot = _safe_getattr(fx, "away_team_slot")

            is_home = (h_uid == club_uid and h_slot in (0, None))
            is_away = (a_uid == club_uid and a_slot in (0, None))
            if not (is_home or is_away):
                continue

            fx_date = _safe_getattr(fx, "date")
            comp = _resolve_competition_name(
                _safe_getattr(fx, "competition_id"), _safe_getattr(fx, "competition_name"), comp_db_map
            )
            opp_uid = a_uid if is_home else h_uid
            opp_name = str(
                (_safe_getattr(fx, "away_club_name") if is_home else _safe_getattr(fx, "home_club_name"))
                or f"Club {opp_uid}"
            )
            if opp_uid is not None and opp_uid != club_uid:
                club_map[opp_name] = int(opp_uid)

            is_neutral = bool(_safe_getattr(fx, "is_neutral_venue", False))
            venue_label = "⚖️ Netral" if is_neutral else ("🏠 Home" if is_home else "✈️ Away")

            played = bool(_safe_getattr(fx, "played", False))
            if not played:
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
                res = "🟢 M" if gf_m > ga_m else ("🟡 S" if gf_m == ga_m else "🔴 K")
                recent_rows.append(
                    {
                        "date": str(fx_date or ""),
                        "_sort_date": fx_date,
                        "venue": venue_label,
                        "opponent": opp_name,
                        "skor": f"{gf_m} - {ga_m}",
                        "hasil": res,
                        "competition": comp,
                    }
                )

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
    recent_own_df = (
        pd.DataFrame(recent_rows).sort_values("_sort_date", ascending=False).drop(columns=["_sort_date"]).head(10).reset_index(drop=True)
        if recent_rows
        else pd.DataFrame()
    )

    return {
        "game_date": str(game_date) if game_date else None,
        "league_name": league_name,
        "league_df": league_df,
        "upcoming_df": upcoming_df,
        "recent_own_df": recent_own_df,
        "club_map": dict(sorted(club_map.items())),
    }


@st.cache_data(show_spinner=False)
def analyze_opponent_from_fmsave(
    save_path: str,
    opponent_uid: int,
    own_avg_ca: float,
    own_line_ca_tuple: tuple[tuple[str, float], ...],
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


FORMATION_TACTICAL_EDGE: dict[tuple[str, str], tuple[float, str]] = {
    ("4-3-3 DM Wide", "4-4-2"): (3.0, "3 gelandang 4-3-3 unggul jumlah (3 vs 2) di lini tengah atas 4-4-2."),
    ("4-3-3 DM Wide", "3-5-2"): (2.5, "Winger lebar 4-3-3 efektif mengeksploitasi ruang di belakang wing-back 3-5-2."),
    ("4-3-3 DM Wide", "3-4-2-1"): (2.0, "Sayap 4-3-3 bisa memaksa wing-back 3-4-2-1 bertahan lebih dalam."),
    ("4-2-3-1 DM AM Wide", "4-3-3 DM Wide"): (2.0, "Double pivot + AMC 4-2-3-1 efektif menekan DM tunggal 4-3-3 di half-space."),
    ("4-2-3-1 DM AM Wide", "4-4-2"): (3.0, "AMC bebas di ruang antar-lini 4-4-2 dan unggul kontrol tengah."),
    ("4-2-3-1 DM AM Wide", "3-4-2-1"): (1.5, "Winger 4-2-3-1 meregangkan 3 bek lawan, meski perlu waspada dua AMC lawan."),
    ("3-4-2-1", "4-2-3-1 DM AM Wide"): (2.0, "Dua AMC 3-4-2-1 menciptakan overload di half-space depan 4 bek."),
    ("3-4-2-1", "4-4-2"): (3.5, "3 bek mengunci 2 striker lawan sementara dua AMC mendominasi ruang antar-lini."),
    ("3-5-2", "4-4-2"): (3.0, "3 gelandang sentral 3-5-2 mendominasi penguasaan bola lawan 2 CM 4-4-2."),
    ("3-5-2", "4-2-3-1 DM AM Wide"): (1.5, "2 striker 3-5-2 langsung menguji 2 bek tengah lawan secara konsisten."),
    ("4-4-2", "3-4-2-1"): (1.5, "Dua penyerang + dua sayap 4-4-2 cepat menghukum transisi 3-4-2-1 lewat sisi lebar."),
}


def _pick_best_formation_for_df(df: pd.DataFrame) -> str:
    """Pilih formasi terbaik untuk sebuah skuad berdasarkan skor Best XI."""
    best_f = "4-3-3 DM Wide"
    best_s = -1.0
    for fname in FORMATIONS:
        _, ca_t, nat_t = select_best_xi(df, fname)
        sc = (ca_t / 200.0) * 65.0 + (nat_t / 11.0) * 35.0
        if sc > best_s:
            best_s = sc
            best_f = fname
    return best_f


def evaluate_formation_duel(
    own_xi: pd.DataFrame,
    own_form: str,
    opp_xi: pd.DataFrame,
    opp_form: str,
    own_name: str,
    opp_name: str,
) -> dict[str, Any]:
    """Bandingkan 2 formasi & Starting XI secara head-to-head untuk memprediksi keunggulan taktis."""
    def _sector_ca(xi: pd.DataFrame, slots_prefix: tuple[str, ...]) -> float:
        if xi.empty:
            return 0.0
        sub = xi[xi["slot"].astype(str).str.startswith(slots_prefix)]
        return float(sub["ca"].mean()) if not sub.empty else float(xi["ca"].mean())

    own_att = _sector_ca(own_xi, ("ST", "AM"))
    own_mid = _sector_ca(own_xi, ("DM", "MC", "ML", "MR", "WB"))
    own_def = _sector_ca(own_xi, ("GK", "D"))

    opp_att = _sector_ca(opp_xi, ("ST", "AM"))
    opp_mid = _sector_ca(opp_xi, ("DM", "MC", "ML", "MR", "WB"))
    opp_def = _sector_ca(opp_xi, ("GK", "D"))

    own_avg = float(own_xi["ca"].mean()) if not own_xi.empty else 0.0
    opp_avg = float(opp_xi["ca"].mean()) if not opp_xi.empty else 0.0

    # Bonus taktis antar formasi
    if own_form == opp_form:
        tac_bonus, tac_note = 0.0, f"Kedua tim memakai formasi identik ({own_form}) — duel akan ditentukan kualitas individu & instruksi."
    elif (own_form, opp_form) in FORMATION_TACTICAL_EDGE:
        tac_bonus, tac_note = FORMATION_TACTICAL_EDGE[(own_form, opp_form)]
    elif (opp_form, own_form) in FORMATION_TACTICAL_EDGE:
        rev_b, rev_note = FORMATION_TACTICAL_EDGE[(opp_form, own_form)]
        tac_bonus, tac_note = -rev_b, f"Waspada: {rev_note}"
    else:
        tac_bonus, tac_note = 0.0, f"Matchup {own_form} vs {opp_form} relatif berimbang secara struktur."

    # Skor keunggulan (CA XI + 3 duel sektor + bonus taktis)
    duel_att = round(own_att - opp_def, 1)
    duel_mid = round(own_mid - opp_mid, 1)
    duel_def = round(own_def - opp_att, 1)

    raw_edge = (own_avg - opp_avg) * 0.55 + (duel_att + duel_mid + duel_def) * 0.15 + tac_bonus
    own_pct = int(round(max(18.0, min(82.0, 50.0 + raw_edge * 1.45))))
    opp_pct = 100 - own_pct

    if own_pct >= 56:
        verdict = f"🟢 {own_name} Unggul ({own_pct}% vs {opp_pct}%)"
    elif opp_pct >= 56:
        verdict = f"🔴 {opp_name} Unggul ({opp_pct}% vs {own_pct}%)"
    else:
        verdict = f"🟡 Duel Sangat Ketat ({own_pct}% vs {opp_pct}%)"

    def _duel_status(diff: float) -> str:
        if diff >= 4:
            return f"🟢 {own_name} (+{diff:.0f})"
        if diff <= -4:
            return f"🔴 {opp_name} ({diff:.0f})"
        return f"🟡 Seimbang ({diff:+.0f})"

    return {
        "own_pct": own_pct,
        "opp_pct": opp_pct,
        "own_avg_ca": round(own_avg, 1),
        "opp_avg_ca": round(opp_avg, 1),
        "verdict": verdict,
        "tac_note": tac_note,
        "sectors": [
            {"Duel Sektor": f"⚔️ Serangan {own_name} vs Pertahanan {opp_name}", "Kita": round(own_att, 1), "Lawan": round(opp_def, 1), "Unggul": _duel_status(duel_att)},
            {"Duel Sektor": "⚙️ Pertarungan Lini Tengah", "Kita": round(own_mid, 1), "Lawan": round(opp_mid, 1), "Unggul": _duel_status(duel_mid)},
            {"Duel Sektor": f"🛡️ Pertahanan {own_name} vs Serangan {opp_name}", "Kita": round(own_def, 1), "Lawan": round(opp_att, 1), "Unggul": _duel_status(duel_def)},
        ],
    }


def build_duel_pitch_figure(
    own_xi: pd.DataFrame,
    own_name: str,
    own_form: str,
    opp_xi: pd.DataFrame,
    opp_name: str,
    opp_form: str,
) -> go.Figure:
    """Gambar 1 lapangan penuh menampilkan duel 2 formasi: Tim Kita (bawah, hijau) vs Lawan (atas, merah)."""
    fig = go.Figure()

    line_style = dict(color="rgba(255, 255, 255, 0.30)", width=1.4)
    shapes = [
        dict(type="rect", x0=3, y0=2, x1=97, y1=98, line=line_style, fillcolor="rgba(16, 185, 129, 0.08)"),
        dict(type="line", x0=3, y0=50, x1=97, y1=50, line=line_style),
        dict(type="circle", x0=38, y0=42, x1=62, y1=58, line=line_style),
        dict(type="rect", x0=22, y0=2, x1=78, y1=15, line=line_style),
        dict(type="rect", x0=22, y0=85, x1=78, y1=98, line=line_style),
    ]

    # Tim Kita di separuh bawah (y: 6..45)
    if not own_xi.empty:
        own_y = 4.0 + (own_xi["y"] / 100.0) * 44.0
        own_labels = [
            f"<b>{(str(r['name']).split()[-1][:8] + '…' if len(str(r['name']).split()[-1]) > 9 else str(r['name']).split()[-1])}</b><br><span style='font-size:9px'>{r['ca']}</span>"
            for _, r in own_xi.iterrows()
        ]
        own_hover = [
            f"<b>{r['name']} ({own_name})</b><br>Slot: {r['slot']} ({r['role']})<br>Posisi: {r['position']}<br>CA: {r['ca']} / PA: {r['pa']}"
            for _, r in own_xi.iterrows()
        ]
        fig.add_trace(
            go.Scatter(
                x=own_xi["x"],
                y=own_y,
                mode="markers+text",
                marker=dict(size=18, color="#10b981", line=dict(width=1.8, color="#f8fafc")),
                text=own_labels,
                textposition="bottom center",
                textfont=dict(size=9, color="#d1fae5"),
                hovertext=own_hover,
                hoverinfo="text",
                name=f"{own_name} ({own_form})",
            )
        )

    # Tim Lawan di separuh atas (y: 96..55, x dicerminkan agar sayap kiri vs bek kanan berhadapan)
    if not opp_xi.empty:
        opp_x = 100.0 - opp_xi["x"]
        opp_y = 96.0 - (opp_xi["y"] / 100.0) * 44.0
        opp_labels = [
            f"<b>{(str(r['name']).split()[-1][:8] + '…' if len(str(r['name']).split()[-1]) > 9 else str(r['name']).split()[-1])}</b><br><span style='font-size:9px'>{r['ca']}</span>"
            for _, r in opp_xi.iterrows()
        ]
        opp_hover = [
            f"<b>{r['name']} ({opp_name})</b><br>Slot: {r['slot']} ({r['role']})<br>Posisi: {r['position']}<br>CA: {r['ca']} / PA: {r['pa']}"
            for _, r in opp_xi.iterrows()
        ]
        fig.add_trace(
            go.Scatter(
                x=opp_x,
                y=opp_y,
                mode="markers+text",
                marker=dict(size=18, color="#f43f5e", line=dict(width=1.8, color="#f8fafc")),
                text=opp_labels,
                textposition="top center",
                textfont=dict(size=9, color="#ffe4e6"),
                hovertext=opp_hover,
                hoverinfo="text",
                name=f"{opp_name} ({opp_form})",
            )
        )

    fig.update_layout(
        title=dict(text=f"⚔️ Duel Formasi: {own_name} vs {opp_name}", x=0.0, xanchor="left", font=dict(size=15)),
        shapes=shapes,
        dragmode=False,
        xaxis=dict(range=[0, 100], visible=False, fixedrange=True),
        yaxis=dict(range=[-2, 103], visible=False, fixedrange=True),
        height=640,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=8, r=8, t=46, b=56),
        legend=dict(orientation="h", yanchor="top", y=-0.04, xanchor="center", x=0.5, itemclick=False, itemdoubleclick=False),
        hoverlabel=dict(bgcolor="#0f172a", font_color="#f8fafc", bordercolor="#334155"),
    )
    return fig


def _build_match_ai_context(
    club_name: str,
    own_df: pd.DataFrame,
    opp_name: str,
    opp_report: dict[str, Any],
) -> str:
    """Susun ringkasan data skuad kita & laporan lawan sebagai konteks untuk Chat AI taktik."""
    top_own = own_df.sort_values("ca", ascending=False)[["name", "position", "age", "ca", "pa"]].head(14)
    own_players_str = "\n".join(
        f"- {r['name']} ({r['position']}, {int(r['age'])} thn, CA {int(r['ca'])}, PA {int(r['pa'])})"
        for _, r in top_own.iterrows()
    )
    threats_str = ""
    if not opp_report["key_threats"].empty:
        threats_str = "\n".join(
            f"- {r['name']} ({r['position']}, {int(r['age'])} thn, CA {int(r['ca'])})"
            for _, r in opp_report["key_threats"].iterrows()
        )
    recent_str = ""
    if not opp_report["recent_df"].empty:
        recent_str = "\n".join(
            f"- {r['date']} ({r['venue']} vs {r['lawan']}): {r['skor']} {r['hasil']} [{r['kompetisi']}]"
            for _, r in opp_report["recent_df"].iterrows()
        )
    tactics_str = ", ".join(
        f"{t['name']} ({t['style']}, {t['mentality']})" for t in opp_report.get("opp_tactics", [])
    ) or "Tidak terbaca"

    return (
        f"Kamu adalah Asisten Manajer & Analis Taktik ahli Football Manager 27 (FM27). "
        f"Jawab dalam bahasa Indonesia yang ringkas, taktis, dan langsung bisa diterapkan di FM27 "
        f"(sebutkan formasi, role pemain, mentality, dan team/opposition instructions).\n\n"
        f"KLUB KITA: {club_name} (Rata-rata CA: {own_df['ca'].mean():.1f}, {len(own_df)} pemain)\n"
        f"Pemain utama kita:\n{own_players_str}\n\n"
        f"LAWAN: {opp_name} (Rata-rata CA: {opp_report['opp_avg_ca']:.1f})\n"
        f"Form 5 laga terakhir lawan: {opp_report['form_str']} (Gol {opp_report['gf5']} - Kebobolan {opp_report['ga5']})\n"
        f"5 pertandingan terakhir lawan:\n{recent_str or '- Tidak ada data'}\n"
        f"Taktik lawan: {tactics_str}\n"
        f"Pemain paling berbahaya lawan:\n{threats_str or '- Tidak ada data'}\n"
        f"Kekuatan lawan: {'; '.join(opp_report['strengths']) or '-'}\n"
        f"Kelemahan lawan: {'; '.join(opp_report['weaknesses']) or '-'}\n"
        f"Saran counter awal: {'; '.join(opp_report['counter_tips']) or '-'}\n"
        f"Saran rotasi: {opp_report['squad_advice']}\n"
    )


def _ask_tactical_ai(
    question: str,
    context_prompt: str,
    history: list[dict[str, str]],
    api_key: str,
    opp_report: dict[str, Any],
) -> str:
    """Kirim pertanyaan taktik ke Gemini API (atau fallback analisis lokal jika API Key belum diisi)."""
    if not api_key.strip():
        # Fallback pintar berbasis data lawan & skuad tanpa API Key
        q_low = question.lower()
        lines: list[str] = ["*(Mode Asisten Lokal — masukkan Gemini API Key gratis di sidebar untuk jawaban AI penuh)*\n"]
        if any(k in q_low for k in ["rotasi", "inti", "cadangan", "starter"]):
            lines.append(f"**Rekomendasi Skuad:** {opp_report['squad_advice']}")
        if any(k in q_low for k in ["bahaya", "matikan", "redam", "kunci", "pemain"]):
            if not opp_report["key_threats"].empty:
                top_t = opp_report["key_threats"].iloc[0]
                lines.append(
                    f"**Pemain Paling Berbahaya:** **{top_t['name']}** ({top_t['position']}, CA {int(top_t['ca'])}). "
                    f"Gunakan *Opposition Instructions*: **Tight Marking**, **Trigger Press: Always**, dan **Show onto Weaker Foot**."
                )
        if opp_report["weaknesses"]:
            lines.append("**Titik Lemah Lawan:**\n" + "\n".join(f"- {w}" for w in opp_report["weaknesses"][:3]))
        if opp_report["counter_tips"]:
            lines.append("**Saran Taktik Counter:**\n" + "\n".join(f"- {t}" for t in opp_report["counter_tips"][:3]))
        return "\n\n".join(lines)

    contents: list[dict[str, Any]] = []
    for msg in history[-6:]:
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})
    contents.append({"role": "user", "parts": [{"text": question}]})

    payload = {
        "system_instruction": {"parts": [{"text": context_prompt}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.65,
            "maxOutputTokens": 1500,
            "thinkingConfig": {"thinkingBudget": 0},
        },
    }

    last_err = ""
    for model_name in ("gemini-3-flash-preview", "gemini-3.1-flash-lite-preview", "gemini-flash-latest"):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key.strip()}"
        try:
            resp = requests.post(url, json=payload, timeout=25)
            if resp.status_code == 200:
                data = resp.json()
                candidates = data.get("candidates") or []
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts") or []
                    text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
                    if text:
                        return text
            last_err = f"HTTP {resp.status_code}: {resp.text[:180]}"
        except Exception as exc:
            last_err = str(exc)

    return f"Gagal menghubungi Gemini API ({last_err}). Pastikan API Key valid dan koneksi internet aktif."


AI_CHAT_HISTORY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_chat_history.json")


def _load_ai_chat_store() -> dict[str, list[dict[str, str]]]:
    """Muat semua riwayat chat AI tersimpan dari file JSON lokal."""
    if not os.path.isfile(AI_CHAT_HISTORY_FILE):
        return {}
    try:
        with open(AI_CHAT_HISTORY_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _save_ai_chat_store(store: dict[str, list[dict[str, str]]]) -> None:
    """Simpan riwayat chat AI ke file JSON lokal agar tidak hilang saat refresh atau ganti perangkat."""
    try:
        with open(AI_CHAT_HISTORY_FILE, "w", encoding="utf-8") as fh:
            json.dump(store, fh, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ==============================================================================
# SIDEBAR: SUMBER DATA & FILTER
# ==============================================================================
st.sidebar.title("FM27 Squad Analyzer")
st.sidebar.caption("fmsave · read-only")

input_mode = st.sidebar.radio(
    "Pilih Sumber Data",
    options=[
        "Baca File .fm (fmsave)",
        "Upload CSV (fmsave export)",
        "Data Demo (Simulasi)",
    ],
)

df_squad = pd.DataFrame()
club_label = "Skuad Demo FC"
active_save_path: str | None = None
active_club_uid: int | None = None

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
def _load_save_bundle_cached(save_path: str, club_uid: int | None, _mtime: float) -> dict[str, Any]:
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


save_bundle: dict[str, Any] = {}


def diagnose_own_recent_matches(
    recent_df: pd.DataFrame,
    season_stats_df: pd.DataFrame,
) -> dict[str, Any]:
    """Analisis otomatis kelemahan tim kita pada laga terakhir & daftar perbaikan taktik agar menang."""
    weaknesses: list[str] = []
    fixes: list[str] = []
    if recent_df.empty:
        return {"weaknesses": weaknesses, "fixes": fixes, "underperformers": pd.DataFrame(), "summary": {}}

    last5 = recent_df.head(5).copy()
    gf_tot = int(last5["gf"].sum()) if "gf" in last5.columns else 0
    ga_tot = int(last5["ga"].sum()) if "ga" in last5.columns else 0
    wins = int((last5["hasil"].astype(str).str.contains("M")).sum())
    draws = int((last5["hasil"].astype(str).str.contains("S")).sum())
    losses = int((last5["hasil"].astype(str).str.contains("K")).sum())
    form_str = " ".join(last5["hasil"].astype(str).tolist())

    has_stats = "shots" in last5.columns and last5["shots"].notna().any()
    stats_sub = last5[last5["shots"].notna()].copy() if has_stats else pd.DataFrame()

    avg_poss = float(stats_sub["poss"].mean()) if not stats_sub.empty else 0.0
    avg_shots = float(stats_sub["shots"].mean()) if not stats_sub.empty else 0.0
    avg_sot = float(stats_sub["sot"].mean()) if not stats_sub.empty else 0.0
    tot_xg = float(stats_sub["xg"].sum()) if not stats_sub.empty else 0.0
    avg_xg = float(stats_sub["xg"].mean()) if not stats_sub.empty else 0.0
    avg_pass = float(stats_sub["pass_acc"].mean()) if not stats_sub.empty else 0.0
    avg_cross_acc = float(stats_sub["cross_acc"].mean()) if not stats_sub.empty else 0.0
    avg_cross_att = float(stats_sub["cross_att"].mean()) if not stats_sub.empty else 0.0
    avg_tackle = float(stats_sub["tackle_acc"].mean()) if not stats_sub.empty else 0.0
    avg_header = float(stats_sub["header_acc"].mean()) if not stats_sub.empty else 0.0
    avg_outside = float(stats_sub["outside_box"].mean()) if not stats_sub.empty else 0.0
    avg_fouls = float(stats_sub["fouls"].mean()) if not stats_sub.empty else 0.0
    gf_stats = int(stats_sub["gf"].sum()) if not stats_sub.empty else gf_tot

    # 1. Diagnosis Pertahanan
    if ga_tot >= max(6, int(len(last5) * 1.4)):
        weaknesses.append(f"Pertahanan bocor: kebobolan **{ga_tot} gol** dalam {len(last5)} laga terakhir (rata-rata {ga_tot / len(last5):.1f}/laga).")
        fixes.append("**Perkuat transisi bertahan**: turunkan *Defensive Line* 1 tingkat ke *Standard*, dan pastikan ada 1 gelandang bertahan murni (*Anchor / DM Defend*).")

    # 2. Diagnosis Finishing vs xG
    if not stats_sub.empty:
        sot_ratio = (avg_sot / avg_shots * 100.0) if avg_shots > 0 else 0.0
        if gf_stats < tot_xg - 1.5:
            weaknesses.append(f"Finishing tumpul: baru cetak **{gf_stats} gol** padahal **xG {tot_xg:.2f}** (buang peluang {tot_xg - gf_stats:.1f} gol).")
            fixes.append("**Perbaiki penyelesaian akhir**: aktifkan *Work Ball Into Box*, fokuskan latihan mingguan ke *Chance Conversion*, dan mainkan penyerang dengan *Composure* & *Finishing* terbaik.")
        if avg_shots > 0 and sot_ratio < 38.0:
            weaknesses.append(f"Akurasi tembakan rendah: hanya **{sot_ratio:.0f}%** tembakan tepat sasaran ({avg_sot:.1f} dari {avg_shots:.1f}/laga).")
            if avg_outside >= avg_shots * 0.4:
                weaknesses.append(f"Terlalu banyak tembakan spekulasi dari luar kotak penalti (rata-rata **{avg_outside:.1f}/laga**).")
            fixes.append("**Kurangi tembakan jarak jauh**: matikan *Shoot on Sight*, aktifkan *Work Ball Into Box*, dan beri instruksi *Shoot Less Often* ke gelandang/sayap yang *Long Shots*-nya rendah.")
        if avg_xg < 1.15:
            weaknesses.append(f"Peluang bersih minim: rata-rata **xG hanya {avg_xg:.2f}/laga**.")
            fixes.append("**Tingkatkan kreativitas serangan**: naikkan *Mentality* ke **Positive**, aktifkan *Pass Into Space*, dan tambahkan 1 role kreatif (*Advanced Playmaker / Inside Forward Attack*).")
        if avg_pass > 0 and avg_pass < 82.0:
            weaknesses.append(f"Akurasi umpan kurang stabil (**{avg_pass:.1f}%**), bola terlalu cepat kembali ke lawan.")
            fixes.append("**Stabilkan penguasaan bola**: turunkan *Tempo* 1 tingkat dan pakai *Shorter Passing* dengan *Play Out of Defence*.")
        if avg_cross_att >= 14 and avg_cross_acc < 22.0:
            weaknesses.append(f"Umpan silang kurang efektif: rata-rata **{avg_cross_att:.0f} crossing/laga** tapi akurasi hanya **{avg_cross_acc:.0f}%**.")
            fixes.append("**Ubah tipe crossing**: ganti ke *Low Crosses* untuk striker cepat/pendek, atau kurangi crossing lewat *Work Ball Into Box*.")
        if avg_header > 0 and avg_header < 46.0:
            weaknesses.append(f"Kalah duel udara (**{avg_header:.0f}%** menang sundulan).")
            fixes.append("**Hindari bola-bola atas**: mainkan umpan bawah (*Shorter Passing / Low Crosses*) dan pasang bek dengan *Jumping Reach* tertinggi saat melawan tim fisik.")
        if avg_tackle > 0 and avg_tackle < 68.0:
            weaknesses.append(f"Efektivitas tekel rendah (**{avg_tackle:.0f}%** sukses).")
            fixes.append("**Rapikan pressing**: hindari *Get Stuck In* dan gunakan *Stay on Feet* agar bek tidak mudah dilewati.")
        if avg_fouls >= 13.0:
            weaknesses.append(f"Pelanggaran tinggi (rata-rata **{avg_fouls:.1f}/laga**), rawan kartu & gol bola mati lawan.")
            fixes.append("**Kurangi pelanggaran tidak perlu**: aktifkan *Stay on Feet* dan turunkan intensitas pressing pada pemain dengan *Dirtiness/Aggression* tinggi.")

    if not weaknesses:
        weaknesses.append(f"Performa {len(last5)} laga terakhir cukup solid ({wins}M {draws}S {losses}K, gol {gf_tot}-{ga_tot}).")
        fixes.append("**Pertahankan momentum**: jaga kebugaran lewat rotasi terukur di laga mudah dan pertahankan struktur taktik utama.")

    # 3. Pemain yang perlu dievaluasi (rating rendah / sering blunder / finishing di bawah xG)
    under_df = pd.DataFrame()
    if not season_stats_df.empty:
        st_overall = season_stats_df[season_stats_df["kind"] == "OVERALL"] if "kind" in season_stats_df.columns else season_stats_df
        if st_overall.empty:
            st_overall = season_stats_df
        flagged = st_overall[
            ((st_overall["apps"] >= 3) & (st_overall["avg_rating"] > 0) & (st_overall["avg_rating"] < 6.80))
            | (st_overall["mistakes"] >= 2)
            | ((st_overall["xg"] >= 2.0) & ((st_overall["goals"] - st_overall["xg"]) <= -1.5))
        ].copy()
        if not flagged.empty:
            def _flag_reason(r: pd.Series) -> str:
                rs: list[str] = []
                if r["apps"] >= 3 and 0 < r["avg_rating"] < 6.80:
                    rs.append(f"Rating rendah ({r['avg_rating']:.2f})")
                if r["mistakes"] >= 2:
                    rs.append(f"{int(r['mistakes'])} blunder berujung gol")
                if r["xg"] >= 2.0 and (r["goals"] - r["xg"]) <= -1.5:
                    rs.append(f"Finishing di bawah xG ({int(r['goals'])} gol / {r['xg']:.1f} xG)")
                return " · ".join(rs)
            flagged["catatan"] = flagged.apply(_flag_reason, axis=1)
            under_df = flagged.sort_values(["mistakes", "avg_rating"], ascending=[False, True])[
                ["name", "apps", "avg_rating", "goals", "xg", "mistakes", "catatan"]
            ]

    return {
        "weaknesses": weaknesses,
        "fixes": fixes,
        "underperformers": under_df,
        "summary": {
            "matches": len(last5),
            "form": form_str,
            "gf": gf_tot,
            "ga": ga_tot,
            "has_stats": not stats_sub.empty,
            "avg_poss": round(avg_poss, 1),
            "avg_shots": round(avg_shots, 1),
            "avg_sot": round(avg_sot, 1),
            "tot_xg": round(tot_xg, 2),
            "avg_pass": round(avg_pass, 1),
            "avg_tackle": round(avg_tackle, 1),
            "avg_header": round(avg_header, 1),
        },
    }


if input_mode == "Baca File .fm (fmsave)":
    if not FMSAVE_AVAILABLE:
        st.sidebar.error(
            "Library `fmsave` belum terpasang di environment ini.\n\n"
            "Jalankan: `pip install fmsave`"
        )
    else:
        default_fm_dir = _detect_default_fm_dir()
        local_path = st.sidebar.text_input(
            "Folder / file .fm lokal (opsional di cloud)",
            value=default_fm_dir,
            placeholder=r"C:\Users\Nama\Documents\Sports Interactive\Football Manager 27\games",
        )
        if st.sidebar.button("Refresh Save Terbaru", width="stretch"):
            st.cache_data.clear()
            st.rerun()
        uploaded_fm = st.sidebar.file_uploader("Upload file .fm (disarankan untuk Cloud / HP)", type=["fm"])

        cleaned_path = local_path.strip().strip('"').strip("'") if local_path else ""
        target_path = None
        if uploaded_fm is not None:
            upload_sig = (uploaded_fm.name, uploaded_fm.size)
            if st.session_state.get("_uploaded_fm_sig") != upload_sig or not os.path.isfile(
                st.session_state.get("_uploaded_fm_path", "")
            ):
                old_tmp = st.session_state.get("_uploaded_fm_path")
                if old_tmp and os.path.exists(old_tmp):
                    try:
                        os.remove(old_tmp)
                    except OSError:
                        pass
                with tempfile.NamedTemporaryFile(delete=False, suffix=".fm") as tmp:
                    tmp.write(uploaded_fm.getvalue())
                    st.session_state["_uploaded_fm_path"] = tmp.name
                    st.session_state["_uploaded_fm_sig"] = upload_sig
            target_path = st.session_state["_uploaded_fm_path"]
            active_save_path = target_path
        elif cleaned_path:
            if os.path.isfile(cleaned_path):
                target_path = cleaned_path
                active_save_path = cleaned_path
            elif os.path.isdir(cleaned_path):
                fm_files = sorted(
                    [f for f in os.listdir(cleaned_path) if f.lower().endswith(".fm")],
                    key=lambda f: os.path.getmtime(os.path.join(cleaned_path, f)),
                    reverse=True,
                )
                if fm_files:
                    chosen_fm = st.sidebar.selectbox("Pilih File Save (.fm) di Folder", fm_files)
                    target_path = os.path.join(cleaned_path, chosen_fm)
                    active_save_path = target_path
                else:
                    st.sidebar.warning("Tidak ada file `.fm` di dalam folder tersebut.")
            else:
                st.sidebar.warning("File atau folder tidak ditemukan di path tersebut. Pastikan path sudah benar.")

        if target_path:
            try:
                file_mtime = os.path.getmtime(target_path) if os.path.exists(target_path) else 0.0
                with st.spinner("Membaca save FM27 (1x baca cepat)..."):
                    save_bundle = _load_save_bundle_cached(target_path, None, file_mtime)
                df_squad = save_bundle["df_squad"]
                clubs = save_bundle["clubs"]
                if clubs:
                    club_names = {c["name"]: c["club_uid"] for c in clubs}
                    selected_club = st.sidebar.selectbox("Pilih Klub yang Dikelola", list(club_names.keys()))
                    active_club_uid = club_names[selected_club] if selected_club else clubs[0]["club_uid"]
                    if selected_club and club_names[selected_club] != clubs[0]["club_uid"]:
                        save_bundle = _load_save_bundle_cached(target_path, club_names[selected_club], file_mtime)
                        df_squad = save_bundle["df_squad"]
                    club_label = selected_club
            except Exception as exc:
                st.sidebar.error(f"Gagal membaca file save: {exc}")

elif input_mode == "Upload CSV (fmsave export)":
    st.sidebar.code(
        'fmsave export "career.fm" players --managed-club -o squad.csv',
        language="bash",
    )
    uploaded_csv = st.sidebar.file_uploader("Upload file squad.csv", type=["csv"])
    if uploaded_csv is not None:
        raw = pd.read_csv(uploaded_csv)
        df_squad = normalize_csv_dataframe(raw)
        club_label = uploaded_csv.name.replace(".csv", "")

else:
    df_squad = build_demo_squad()


# ==============================================================================
# HALAMAN UTAMA
# ==============================================================================
if df_squad.empty:
    st.markdown(
        f"""
        <div class="fm-hero">
            <div class="fm-hero-title">FM27 Squad Analyzer</div>
            <div class="fm-pills">
                <span class="fm-pill">Read-Only</span>
                <span class="fm-pill">fmsave</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.info(
        "Pilih file `.fm`, upload `squad.csv` hasil export `fmsave`, atau pilih **Data Demo** "
        "di sidebar sebelah kiri untuk mulai menganalisis skuad."
    )
    st.stop()

# Pengaturan Chat AI (Gemini) — otomatis dari secrets/env tanpa tampilkan input di sidebar
server_gemini_key = ""
try:
    server_gemini_key = str(st.secrets.get("GEMINI_API_KEY", ""))
except Exception:
    server_gemini_key = ""
if not server_gemini_key:
    server_gemini_key = os.environ.get("GEMINI_API_KEY", "")

gemini_api_key = server_gemini_key.strip()
if not gemini_api_key:
    st.sidebar.divider()
    with st.sidebar.expander("🤖 Chat AI Taktik (Gemini)", expanded=False):
        gemini_api_key = st.text_input(
            "Gemini API Key (opsional)",
            value="",
            type="password",
            placeholder="AIza...",
            help="Dapatkan API Key gratis di aistudio.google.com/apikey. Tanpa API Key tetap jalan dalam mode Asisten Lokal.",
        ).strip()
        if gemini_api_key:
            st.caption("🟢 Mode AI Penuh (Gemini) aktif.")
        else:
            st.caption("🟡 Mode Asisten Lokal aktif.")

# Filter Sidebar
st.sidebar.divider()
st.sidebar.subheader("Filter Skuad")

df_base = df_squad.copy()
has_team_slot = "team_slot" in df_squad.columns and df_squad["team_slot"].notna().any()
active_team_badge = "Semua Tim"
if has_team_slot:
    only_first_team = st.sidebar.checkbox(
        "Hanya Tim Utama",
        value=True,
        help="Menampilkan hanya pemain tim utama (team_slot == 0) dan menyembunyikan tim cadangan/U21/U19.",
    )
    if only_first_team:
        df_base = df_squad[df_squad["team_slot"] == 0].copy()
        active_team_badge = "Tim Utama"
    else:
        team_options = sorted(df_squad["team"].unique().tolist())
        selected_teams = st.sidebar.multiselect("Pilih Tim", team_options, default=team_options)
        df_base = df_squad[df_squad["team"].isin(selected_teams)].copy()
        active_team_badge = f"{len(selected_teams)} Tim Dipilih"

if df_base.empty:
    st.warning("Tidak ada pemain pada pilihan tim saat ini. Coba matikan filter 'Hanya Tim Utama' di sidebar.")
    st.stop()

pos_options = sorted(df_base["pos_group"].unique().tolist(), key=lambda g: POS_GROUP_ORDER.get(g, 9))
selected_pos = st.sidebar.multiselect("Lini Posisi", pos_options, default=pos_options)
age_min, age_max = int(df_base["age"].min()), int(df_base["age"].max())
slider_min = min(14, age_min)
slider_max = max(45, age_max)
if slider_min >= slider_max:
    slider_max = slider_min + 1
age_range = st.sidebar.slider(
    "Rentang Usia",
    min_value=slider_min,
    max_value=slider_max,
    value=(age_min, age_max),
)

df_filtered = df_base[
    (df_base["pos_group"].isin(selected_pos))
    & (df_base["age"] >= age_range[0])
    & (df_base["age"] <= age_range[1])
].copy()

if df_filtered.empty:
    st.warning("Tidak ada pemain yang cocok dengan filter saat ini.")
    st.stop()

df_filtered["tier"] = df_filtered["ca"].apply(_tier_badge)
df_filtered["teknis"] = _compute_pillar_score(df_filtered, TECH_ATTRS)
df_filtered["mental"] = _compute_pillar_score(df_filtered, MENTAL_ATTRS)
df_filtered["fisik"] = _compute_pillar_score(df_filtered, PHYS_ATTRS)

avg_age = df_filtered["age"].mean()
avg_ca = df_filtered["ca"].mean()
avg_pa = df_filtered["pa"].mean()
avg_headroom = max(0.0, avg_pa - avg_ca)
total_wage = df_filtered["wage_pw"].sum()
age_profile = "Skuad Muda" if avg_age < 23.5 else ("Usia Emas" if avg_age <= 27.5 else "Skuad Senior")

# Hero Header
st.markdown(
    f"""
    <div class="fm-hero">
        <div class="fm-hero-title">{club_label}</div>
        <div class="fm-pills">
            <span class="fm-pill fm-pill-green">{active_team_badge}</span>
            <span class="fm-pill">{len(df_filtered)} Pemain</span>
            <span class="fm-pill">{age_profile} · {avg_age:.1f} thn</span>
            <span class="fm-pill">Tier: {_tier_badge(int(round(avg_ca)))}</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# KPI Row
k1, k2, k3, k4 = st.columns(4)
k1.metric("Skuad Aktif", f"{len(df_filtered)}", f"Rata-rata usia {avg_age:.1f} thn")
k2.metric("Rata-rata CA", f"{avg_ca:.0f} / 200", f"Tertinggi {int(df_filtered['ca'].max())}")
k3.metric("Rata-rata PA", f"{avg_pa:.0f} / 200", f"+{avg_headroom:.0f} ruang tumbuh")
k4.metric("Gaji / Minggu", _format_money(total_wage), f"Rata-rata {_format_money(total_wage / len(df_filtered))}")

tab_overview, tab_depth, tab_roles, tab_tactics, tab_perf, tab_match, tab_transfer, tab_contracts, tab_table = st.tabs(
    [
        "Peta Skuad",
        "Kedalaman",
        "Role Fit",
        "Taktik & XI",
        "Performa & Hidden",
        "Match & Lawan",
        "Transfer",
        "Wonderkid & Gaji",
        "Profil Pemain",
    ]
)

# ------------------------------------------------------------------------------
# TAB 1: PETA SKUAD & POTENSI
# ------------------------------------------------------------------------------
with tab_overview:
    col_left, col_right = st.columns([3, 2])

    with col_left:
        fig_scatter = px.scatter(
            df_filtered,
            x="age",
            y="ca",
            size=df_filtered["pa"].clip(lower=1),
            color="pos_group",
            color_discrete_map=POS_COLORS,
            hover_name="name",
            hover_data={"ca": True, "pa": True, "headroom": True, "position": True, "tier": True},
            title="Peta Usia vs Kualitas (Ukuran Bola = Potensi)",
            labels={"age": "Usia", "ca": "Current Ability (CA)", "pos_group": "Lini"},
        )
        fig_scatter.add_vrect(
            x0=24,
            x1=28,
            fillcolor="rgba(16, 185, 129, 0.08)",
            line_width=0,
            annotation_text="Zona Prima (24–28)",
            annotation_position="top left",
            annotation_font_size=11,
        )
        fig_scatter.add_hline(
            y=avg_ca,
            line_dash="dot",
            line_color="rgba(148, 163, 184, 0.55)",
            annotation_text=f"Rata-rata CA ({avg_ca:.0f})",
            annotation_position="bottom right",
            annotation_font_size=11,
        )
        fig_scatter.update_traces(marker=dict(line=dict(width=1, color="rgba(255,255,255,0.45)")))
        st.plotly_chart(_style_plotly(fig_scatter, height=430), width="stretch", config=PLOTLY_CONFIG)

    with col_right:
        age_bins = pd.cut(
            df_filtered["age"],
            bins=[0, 20, 24, 28, 99],
            labels=["Youth (<=20)", "Developing (21-24)", "Prime (25-28)", "Veteran (29+)"],
        )
        age_dist = age_bins.value_counts().sort_index().reset_index()
        age_dist.columns = ["Kategori Usia", "Jumlah"]
        fig_age = px.pie(
            age_dist,
            names="Kategori Usia",
            values="Jumlah",
            hole=0.55,
            color="Kategori Usia",
            color_discrete_map=AGE_COLORS,
            title="Struktur Usia Skuad",
        )
        fig_age.update_traces(textposition="inside", textinfo="percent+value", textfont=dict(color="#ffffff", size=12))
        st.plotly_chart(_style_plotly(fig_age, height=320), width="stretch", config=PLOTLY_CONFIG)

        top_star = df_filtered.sort_values("ca", ascending=False).iloc[0]
        wk_pool = df_filtered[df_filtered["age"] <= 21]
        sc1, sc2 = st.columns(2)
        with sc1:
            st.markdown(
                f"""
                <div class="fm-card">
                    <div class="fm-card-label">Pemain Terbaik</div>
                    <div class="fm-card-value">{top_star['name']}</div>
                    <div class="fm-card-sub">{top_star['position']} • CA {int(top_star['ca'])} • {int(top_star['age'])} thn</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with sc2:
            if not wk_pool.empty:
                top_wk = wk_pool.sort_values(["pa", "headroom"], ascending=False).iloc[0]
                st.markdown(
                    f"""
                    <div class="fm-card">
                        <div class="fm-card-label">Wonderkid Utama</div>
                        <div class="fm-card-value">{top_wk['name']}</div>
                        <div class="fm-card-sub">{top_wk['position']} • PA {int(top_wk['pa'])} (+{int(top_wk['headroom'])})</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
            else:
                top_headroom = df_filtered.sort_values("headroom", ascending=False).iloc[0]
                st.markdown(
                    f"""
                    <div class="fm-card">
                        <div class="fm-card-label">Potensi Tumbuh Tertinggi</div>
                        <div class="fm-card-value">{top_headroom['name']}</div>
                        <div class="fm-card-sub">{top_headroom['position']} • PA {int(top_headroom['pa'])} (+{int(top_headroom['headroom'])})</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

# ------------------------------------------------------------------------------
# TAB 2: KEDALAMAN LINI
# ------------------------------------------------------------------------------
with tab_depth:
    depth_df = (
        df_filtered.groupby("pos_group", as_index=False)
        .agg(
            jumlah=("name", "count"),
            rata_ca=("ca", "mean"),
            ca_tertinggi=("ca", "max"),
            rata_pa=("pa", "mean"),
        )
    )
    order_map = {"GK": 0, "DF": 1, "MF": 2, "FW": 3, "Lainnya": 4}
    depth_df["sort_order"] = depth_df["pos_group"].map(order_map).fillna(9)
    depth_df = depth_df.sort_values("sort_order").drop(columns=["sort_order"])
    depth_df["rata_ca"] = depth_df["rata_ca"].round(1)
    depth_df["rata_pa"] = depth_df["rata_pa"].round(1)

    line_names = {"GK": "Kiper (GK)", "DF": "Bek (DF)", "MF": "Gelandang (MF)", "FW": "Penyerang (FW)", "Lainnya": "Lainnya"}
    card_cols = st.columns(len(depth_df))
    for col, (_, r) in zip(card_cols, depth_df.iterrows()):
        pg = r["pos_group"]
        cnt = int(r["jumlah"])
        status_icon = "Kuat" if cnt >= 5 else ("Cukup" if cnt >= 3 else "Tipis")
        best_in_line = df_filtered[df_filtered["pos_group"] == pg].sort_values("ca", ascending=False).iloc[0]
        with col:
            st.markdown(
                f"""
                <div class="fm-card">
                    <div class="fm-card-label">{line_names.get(pg, pg)} • {status_icon}</div>
                    <div class="fm-card-value">{cnt} Pemain</div>
                    <div class="fm-card-sub">Rata-rata CA <b>{r['rata_ca']:.0f}</b> • PA <b>{r['rata_pa']:.0f}</b><br/>Andalan: {best_in_line['name']} ({int(best_in_line['ca'])})</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    c_d1, c_d2 = st.columns([3, 2])
    with c_d1:
        depth_melt = depth_df.melt(
            id_vars=["pos_group"],
            value_vars=["rata_ca", "rata_pa"],
            var_name="Metrik",
            value_name="Skor",
        )
        depth_melt["Metrik"] = depth_melt["Metrik"].map({"rata_ca": "Rata-rata CA", "rata_pa": "Rata-rata PA"})
        fig_depth = px.bar(
            depth_melt,
            x="pos_group",
            y="Skor",
            color="Metrik",
            barmode="group",
            text_auto=".0f",
            color_discrete_map={"Rata-rata CA": "#10b981", "Rata-rata PA": "#38bdf8"},
            title="Perbandingan Kualitas Sekarang (CA) vs Potensi (PA) per Lini",
            labels={"pos_group": "Lini", "Skor": "Ability (0–200)"},
        )
        fig_depth.update_traces(textposition="outside", textfont=dict(color="#f8fafc", size=12))
        fig_depth.update_yaxes(range=[0, max(205, float(depth_melt["Skor"].max()) + 22)])
        st.plotly_chart(_style_plotly(fig_depth, height=370), width="stretch", config=PLOTLY_CONFIG)

    with c_d2:
        st.subheader("Ringkasan Visual per Lini")
        st.dataframe(
            depth_df,
            width="stretch",
            hide_index=True,
            column_config={
                "pos_group": st.column_config.TextColumn("Lini"),
                "jumlah": st.column_config.NumberColumn("Pemain", format="%d"),
                "rata_ca": st.column_config.ProgressColumn("Rata-rata CA", min_value=0, max_value=200, format="%.0f"),
                "rata_pa": st.column_config.ProgressColumn("Rata-rata PA", min_value=0, max_value=200, format="%.0f"),
                "ca_tertinggi": st.column_config.NumberColumn("CA Tertinggi", format="%d"),
            },
        )

        thin_lines = depth_df[depth_df["jumlah"] <= 2]["pos_group"].tolist()
        if thin_lines:
            st.warning(f"Lini dengan kedalaman tipis (<= 2 pemain): **{', '.join(thin_lines)}**.")
        else:
            st.success("Semua lini memiliki kedalaman opsi yang aman (> 2 pemain).")

# ------------------------------------------------------------------------------
# TAB 3: ROLE FIT & RADAR ATTRIBUT
# ------------------------------------------------------------------------------
with tab_roles:
    c_r1, c_r2 = st.columns([2, 3])

    with c_r1:
        selected_role = st.selectbox("Pilih Role Taktik", list(ROLE_PROFILES.keys()))
        match_role_pos = st.checkbox(
            "Sesuaikan dengan posisi pemain",
            value=True,
            help="Hanya menampilkan pemain yang posisinya sesuai dengan role taktik yang dipilih.",
        )
        if match_role_pos:
            df_role_pool = df_filtered[
                df_filtered["position"].apply(lambda p: _position_matches_role(p, selected_role))
            ].copy()
        else:
            df_role_pool = df_filtered.copy()

        if df_role_pool.empty:
            st.info(
                f"Tidak ada pemain dengan posisi yang cocok untuk **{selected_role}** "
                "(matikan centang 'Sesuaikan dengan posisi pemain' untuk melihat semua pemain)."
            )
            df_role = pd.DataFrame(columns=["name", "position", "age", "ca", "role_fit_%"])
        else:
            df_role = df_role_pool[["name", "position", "age", "ca"]].copy()
            df_role["role_fit_%"] = compute_role_fit(df_role_pool, selected_role)
            df_role = df_role.sort_values("role_fit_%", ascending=False).head(10)

            best_fit = df_role.iloc[0]
            st.markdown(
                f"""
                <div class="fm-card">
                    <div class="fm-card-label">Rekomendasi Terbaik — {selected_role}</div>
                    <div class="fm-card-value">{best_fit['name']} ({best_fit['role_fit_%']:.1f}%)</div>
                    <div class="fm-card-sub">Posisi: {best_fit['position']} • Usia {int(best_fit['age'])} thn • CA {int(best_fit['ca'])}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            st.dataframe(
                df_role,
                width="stretch",
                hide_index=True,
                column_config={
                    "name": st.column_config.TextColumn("Pemain"),
                    "position": st.column_config.TextColumn("Posisi"),
                    "age": st.column_config.NumberColumn("Usia", format="%d"),
                    "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                    "role_fit_%": st.column_config.ProgressColumn("Role Fit", min_value=0, max_value=100, format="%.1f%%"),
                },
            )

    with c_r2:
        st.subheader("Perbandingan Radar Atribut")
        player_choices = df_role["name"].tolist() if not df_role.empty else df_filtered["name"].tolist()
        default_players = player_choices[:2] if len(player_choices) >= 2 else player_choices
        compared = st.multiselect(
            "Pilih 1–3 Pemain untuk Dibandingkan",
            player_choices,
            default=default_players,
            max_selections=3,
            key=f"radar_players_{selected_role}_{match_role_pos}",
        )

        role_attrs = [a for a in ROLE_PROFILES[selected_role].keys() if a in df_filtered.columns]
        radar_palette = ["#10b981", "#38bdf8", "#f59e0b"]
        if compared and role_attrs:
            fig_radar = go.Figure()
            cmp_table_data: dict[str, list[Any]] = {
                "Atribut": [a.replace("_", " ").title() for a in role_attrs]
            }
            player_vals_map: dict[str, list[int]] = {}
            for pname in compared:
                prow = df_filtered[df_filtered["name"] == pname].iloc[0]
                vals = [
                    0 if pd.isna(v := pd.to_numeric(prow.get(a, 0), errors="coerce")) else int(v)
                    for a in role_attrs
                ]
                player_vals_map[pname] = vals
                cmp_table_data[pname] = vals

            # Label atribut dengan angka perbandingan berwarna di bawah nama atribut
            theta_labels: list[str] = []
            for i_attr, attr in enumerate(role_attrs):
                attr_title = attr.replace("_", " ").title()
                val_parts = [
                    f"<span style='color:{radar_palette[idx % len(radar_palette)]}'><b>{player_vals_map[pname][i_attr]}</b></span>"
                    for idx, pname in enumerate(compared)
                ]
                theta_labels.append(f"{attr_title}<br>{'·'.join(val_parts)}")

            for idx, pname in enumerate(compared):
                vals = player_vals_map[pname]
                color = radar_palette[idx % len(radar_palette)]
                fig_radar.add_trace(
                    go.Scatterpolar(
                        r=vals + [vals[0]],
                        theta=theta_labels + [theta_labels[0]],
                        mode="lines+markers",
                        fill="toself",
                        line=dict(color=color, width=2.2),
                        opacity=0.72,
                        name=pname,
                        customdata=[a.replace("_", " ").title() for a in role_attrs] + [role_attrs[0].replace("_", " ").title()],
                        hovertemplate="<b>%{fullData.name}</b><br>%{customdata}: <b>%{r}</b>/20<extra></extra>",
                    )
                )
            fig_radar.update_layout(
                polar=dict(
                    domain=dict(x=[0.12, 0.88], y=[0.06, 0.94]),
                    bgcolor="rgba(0,0,0,0)",
                    radialaxis=dict(
                        visible=True,
                        range=[0, 20],
                        showticklabels=False,
                        showline=False,
                        ticks="",
                        gridcolor="rgba(148,163,184,0.20)",
                    ),
                    angularaxis=dict(
                        gridcolor="rgba(148,163,184,0.20)",
                        tickfont=dict(size=10),
                    ),
                ),
                title=f"Radar Atribut Kunci — {selected_role}",
            )
            fig_radar = _style_plotly(fig_radar, height=450)
            fig_radar.update_layout(margin=dict(l=76, r=76, t=54, b=82))
            st.plotly_chart(fig_radar, width="stretch", config=PLOTLY_CONFIG)

            # Tabel perbandingan HTML ringkas & responsif agar semua kolom angka selalu tampil di HP maupun PC
            header_cells = ["<th style='text-align:left;padding:8px 10px;'>Atribut</th>"]
            for idx, pname in enumerate(compared):
                color = radar_palette[idx % len(radar_palette)]
                short_p = pname.split()[-1] if len(pname) > 12 else pname
                header_cells.append(
                    f"<th style='text-align:center;padding:8px 6px;color:{color};'>{short_p}</th>"
                )
            if len(compared) >= 2:
                header_cells.append("<th style='text-align:right;padding:8px 10px;'>Unggul</th>")

            body_rows: list[str] = []
            for i_attr, attr in enumerate(role_attrs):
                attr_title = attr.replace("_", " ").title()
                scores = {p: player_vals_map[p][i_attr] for p in compared}
                max_v = max(scores.values())
                cells = [f"<td style='padding:7px 10px;text-align:left;'>{attr_title}</td>"]
                for idx, pname in enumerate(compared):
                    val = scores[pname]
                    color = radar_palette[idx % len(radar_palette)]
                    style = f"font-weight:700;color:{color};" if (len(compared) >= 2 and val == max_v) else "opacity:0.88;"
                    cells.append(f"<td style='padding:7px 6px;text-align:center;{style}'>{val}</td>")
                if len(compared) >= 2:
                    top_ps = [p.split()[-1] for p, v in scores.items() if v == max_v]
                    win_txt = "Seri" if len(top_ps) > 1 else f"🏆 {top_ps[0]}"
                    cells.append(f"<td style='padding:7px 10px;text-align:right;white-space:nowrap;'>{win_txt}</td>")
                body_rows.append(
                    f"<tr style='border-top:1px solid rgba(148,163,184,0.16);'>{''.join(cells)}</tr>"
                )

            st.markdown(
                f"""
                <div style="overflow-x:auto;border:1px solid rgba(148,163,184,0.22);border-radius:10px;background:rgba(148,163,184,0.05);margin-top:0.25rem;">
                    <table style="width:100%;border-collapse:collapse;font-size:0.86rem;">
                        <thead>
                            <tr style="background:rgba(148,163,184,0.10);">{''.join(header_cells)}</tr>
                        </thead>
                        <tbody>{''.join(body_rows)}</tbody>
                    </table>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            st.info("Pilih minimal 1 pemain (dan pastikan kolom atribut tersedia) untuk melihat radar.")

# ------------------------------------------------------------------------------
# TAB 4: TAKTIK, FORMASI & BEST XI
# ------------------------------------------------------------------------------
with tab_tactics:
    # Hitung Best XI Tim Inti terlebih dahulu sebagai acuan
    main_form_rows: list[dict[str, Any]] = []
    for fname in FORMATIONS:
        _, ca_tmp, nat_tmp = select_best_xi(df_filtered, fname)
        score_form = round((ca_tmp / 200.0) * 65.0 + (nat_tmp / 11.0) * 35.0, 1)
        main_form_rows.append({"formasi": fname, "skor_%": score_form, "rata_ca_xi": round(ca_tmp, 1), "natural": f"{nat_tmp}/11"})
    main_form_rank_df = pd.DataFrame(main_form_rows).sort_values("skor_%", ascending=False).reset_index(drop=True)
    main_best_formation = main_form_rank_df.iloc[0]["formasi"]
    main_xi_df, main_xi_avg_ca, _ = select_best_xi(df_filtered, main_best_formation)
    main_xi_names = set(main_xi_df["name"].tolist()) if not main_xi_df.empty else set()

    tm_col1, tm_col2 = st.columns([2, 1.5])
    with tm_col1:
        tactic_mode = st.radio(
            "Mode Skuad",
            options=["Tim Inti (Best XI)", "Tim Rotasi (Second XI)"],
            horizontal=True,
            key="tactic_squad_mode",
        )
    with tm_col2:
        include_youth_rot = False
        if tactic_mode == "Tim Rotasi (Second XI)" and len(df_squad) > len(df_filtered):
            include_youth_rot = st.checkbox(
                "Sertakan pelapis dari U21/Cadangan",
                value=False,
                help="Mengambil pemain di luar Tim Utama jika stok pelapis di Tim Utama kurang dari 11 orang.",
            )

    is_rotation = tactic_mode == "Tim Rotasi (Second XI)"
    if is_rotation:
        base_rot_source = df_squad if include_youth_rot else df_filtered
        tactic_pool = base_rot_source[~base_rot_source["name"].isin(main_xi_names)].copy()
        squad_mode_label = "Tim Rotasi (Second XI)"
    else:
        tactic_pool = df_filtered.copy()
        squad_mode_label = "Tim Inti (Best XI)"

    if tactic_pool.empty:
        st.info(
            "Belum ada pemain tersisa untuk membentuk **Tim Rotasi** di luar 11 pemain inti. "
            "Coba aktifkan **'Sertakan pelapis dari U21/Cadangan'** atau matikan filter 'Hanya Tim Utama' di sidebar."
        )
    else:
        if is_rotation and len(tactic_pool) < 11:
            st.warning(
                f"Stok pemain rotasi saat ini hanya **{len(tactic_pool)} pemain** (kurang dari 11). "
                "Aktifkan **'Sertakan pelapis dari U21/Cadangan'** jika ingin melengkapi 11 pemain rotasi."
            )

        # Evaluasi semua formasi & gaya main untuk pool aktif (Inti atau Rotasi)
        form_summary_rows: list[dict[str, Any]] = []
        for fname in FORMATIONS:
            xi_tmp, ca_tmp, nat_tmp = select_best_xi(tactic_pool, fname)
            slots_filled = len(xi_tmp)
            score_form = round((ca_tmp / 200.0) * 65.0 + (nat_tmp / 11.0) * 35.0, 1)
            form_summary_rows.append(
                {
                    "formasi": fname,
                    "skor_%": score_form,
                    "rata_ca_xi": round(ca_tmp, 1),
                    "natural": f"{nat_tmp}/{slots_filled}",
                }
            )
        form_rank_df = pd.DataFrame(form_summary_rows).sort_values("skor_%", ascending=False).reset_index(drop=True)
        best_formation = form_rank_df.iloc[0]["formasi"]

        style_rank_df = evaluate_tactical_styles(tactic_pool)
        best_style = style_rank_df.iloc[0]

        # Kartu Rekomendasi Taktik Utama
        tc1, tc2 = st.columns(2)
        with tc1:
            rot_delta_text = ""
            if is_rotation and main_xi_avg_ca > 0:
                diff_ca = form_rank_df.iloc[0]["rata_ca_xi"] - main_xi_avg_ca
                rot_delta_text = f" • Selisih vs Inti: <b>{diff_ca:+.1f} CA</b>"
            st.markdown(
                f"""
                <div class="fm-card">
                    <div class="fm-card-label">Formasi Paling Cocok — {squad_mode_label}</div>
                    <div class="fm-card-value">{best_formation} ({form_rank_df.iloc[0]['skor_%']:.1f}%)</div>
                    <div class="fm-card-sub">Rata-rata CA XI: <b>{form_rank_df.iloc[0]['rata_ca_xi']:.0f}</b> • Posisi Natural: <b>{form_rank_df.iloc[0]['natural']}</b>{rot_delta_text}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with tc2:
            st.markdown(
                f"""
                <div class="fm-card">
                    <div class="fm-card-label">Gaya Main Paling Cocok — {squad_mode_label}</div>
                    <div class="fm-card-value">{best_style['gaya_main']} ({best_style['kecocokan_%']:.1f}%)</div>
                    <div class="fm-card-sub">Mentality: <b>{best_style['mentality']}</b><br/>{best_style['instruksi']}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        # Pilih Formasi + Lapangan Visual + Daftar Starting XI
        chosen_formation = st.selectbox(
            f"Pilih Formasi untuk {squad_mode_label}",
            options=list(FORMATIONS.keys()),
            index=list(FORMATIONS.keys()).index(best_formation),
            key=f"chosen_formation_{is_rotation}",
        )
        xi_df, xi_avg_ca, xi_nat = select_best_xi(tactic_pool, chosen_formation)

        p_col1, p_col2 = st.columns([3, 2])
        with p_col1:
            pitch_title = f"{squad_mode_label} — {chosen_formation}"
            st.plotly_chart(build_pitch_figure(xi_df, pitch_title), width="stretch", config=PLOTLY_CONFIG)

        with p_col2:
            st.subheader(f"{squad_mode_label} — {chosen_formation}")
            st.caption(f"Rata-rata CA: **{xi_avg_ca:.1f}** • Posisi Natural: **{xi_nat}/{len(xi_df)}**")
            st.dataframe(
                xi_df[["slot", "name", "position", "ca", "status"]],
                width="stretch",
                hide_index=True,
                column_config={
                    "slot": st.column_config.TextColumn("Slot"),
                    "name": st.column_config.TextColumn("Pemain"),
                    "position": st.column_config.TextColumn("Posisi Asli"),
                    "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                    "status": st.column_config.TextColumn("Fit"),
                },
            )

            out_of_pos = xi_df[xi_df["status"].str.startswith("⚠️")]["slot"].tolist() if not xi_df.empty else []
            if is_rotation and out_of_pos:
                st.warning(f"Slot pelapis yang terpaksa *out of position*: **{', '.join(out_of_pos)}** — pertimbangkan beli/pinjam pelapis.")

            # Sisa cadangan di luar XI yang ditampilkan
            xi_names = set(xi_df["name"].tolist()) if not xi_df.empty else set()
            bench_df = tactic_pool[~tactic_pool["name"].isin(xi_names)].sort_values("ca", ascending=False).head(7)
            if not bench_df.empty:
                bench_label = "Sisa Pemain Rotasi" if is_rotation else "Cadangan Utama"
                with st.expander(f"{bench_label} ({len(bench_df)} pemain)"):
                    st.dataframe(
                        bench_df[["name", "position", "age", "ca", "pa"]],
                        width="stretch",
                        hide_index=True,
                        column_config={
                            "name": st.column_config.TextColumn("Pemain"),
                            "position": st.column_config.TextColumn("Posisi"),
                            "age": st.column_config.NumberColumn("Usia", format="%d"),
                            "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                            "pa": st.column_config.ProgressColumn("PA", min_value=0, max_value=200, format="%d"),
                        },
                    )

        st.divider()
        st_col1, st_col2 = st.columns(2)
        with st_col1:
            st.subheader(f"Perbandingan Formasi — {squad_mode_label}")
            st.dataframe(
                form_rank_df,
                width="stretch",
                hide_index=True,
                column_config={
                    "formasi": st.column_config.TextColumn("Formasi"),
                    "skor_%": st.column_config.ProgressColumn("Skor Fit", min_value=0, max_value=100, format="%.1f%%"),
                    "rata_ca_xi": st.column_config.NumberColumn("Rata-rata CA XI", format="%.1f"),
                    "natural": st.column_config.TextColumn("Natural"),
                },
            )
        with st_col2:
            st.subheader(f"Kecocokan Gaya Main — {squad_mode_label}")
            st.dataframe(
                style_rank_df[["gaya_main", "kecocokan_%", "mentality"]],
                width="stretch",
                hide_index=True,
                column_config={
                    "gaya_main": st.column_config.TextColumn("Gaya Main"),
                    "kecocokan_%": st.column_config.ProgressColumn("Kecocokan", min_value=0, max_value=100, format="%.1f%%"),
                    "mentality": st.column_config.TextColumn("Mentality"),
                },
            )

    # Taktik Tersimpan di Save .fm (jika file .fm lokal dimuat)
    if active_save_path:
        st.divider()
        st.subheader("Taktik Aktif di Save FM27")
        try:
            saved_tactics = save_bundle.get("saved_tactics", []) if save_bundle else extract_saved_tactics_from_fmsave(active_save_path, active_club_uid)
            if not saved_tactics:
                st.info("Belum ada data taktik tim utama yang terbaca dari save `.fm` ini.")
            else:
                for idx_t, tac in enumerate(saved_tactics, start=1):
                    with st.expander(
                        f"Taktik {idx_t}: {tac['name']} — {tac['style_name']} ({tac['mentality']})",
                        expanded=(idx_t == 1),
                    ):
                        if tac["slots"]:
                            st.dataframe(
                                pd.DataFrame(tac["slots"]),
                                width="stretch",
                                hide_index=True,
                                column_config={
                                    "slot": st.column_config.TextColumn("Slot"),
                                    "in_possession_pos": st.column_config.TextColumn("Posisi (In Possession)"),
                                    "in_possession_role": st.column_config.TextColumn("Role (In Possession)"),
                                    "out_of_possession_pos": st.column_config.TextColumn("Posisi (Out of Possession)"),
                                    "out_of_possession_role": st.column_config.TextColumn("Role (Out of Possession)"),
                                },
                            )
                        else:
                            st.caption("Detail slot posisi belum tersedia pada taktik ini.")
        except Exception as exc:
            st.warning(f"Gagal membaca taktik dari save: {exc}")

# ------------------------------------------------------------------------------
# TAB 5: PERFORMA MUSIM & HIDDEN ATTRIBUTES
# ------------------------------------------------------------------------------
with tab_perf:
    sub_hidden, sub_stats = st.tabs(["Hidden Attributes", "Statistik Performa Musim"])

    with sub_hidden:
        hidden_cols = ["consistency", "important_matches", "injury_proneness", "versatility", "dirtiness"]
        has_hidden = any(c in df_filtered.columns and (pd.to_numeric(df_filtered[c], errors="coerce").fillna(0) > 0).any() for c in hidden_cols)
        if not has_hidden:
            st.info(
                "Kolom hidden attributes (`consistency`, `important_matches`, `injury_proneness`) tidak tersedia pada data ini. "
                "Gunakan file `.fm` langsung atau mode Data Demo."
            )
        else:
            hdf = df_filtered.copy()
            for hc in hidden_cols:
                if hc not in hdf.columns:
                    hdf[hc] = 0
                hdf[hc] = pd.to_numeric(hdf[hc], errors="coerce").fillna(0).astype(int)
            hdf["karakter"] = hdf.apply(_hidden_profile_badge, axis=1)

            big_game_cnt = int((hdf["important_matches"] >= 14).sum())
            consistent_cnt = int((hdf["consistency"] >= 14).sum())
            injury_prone_cnt = int((hdf["injury_proneness"] >= 13).sum())
            versatile_cnt = int((hdf["versatility"] >= 15).sum())

            hk1, hk2, hk3, hk4 = st.columns(4)
            hk1.metric("Big-Game Players", f"{big_game_cnt}", "Important Matches >= 14")
            hk2.metric("Sangat Konsisten", f"{consistent_cnt}", "Consistency >= 14")
            hk3.metric("Rawan Cedera", f"{injury_prone_cnt}", "Injury Proneness >= 13")
            hk4.metric("Serba Bisa", f"{versatile_cnt}", "Versatility >= 15")

            hc_left, hc_right = st.columns([2, 3])
            with hc_left:
                fig_hidden = px.scatter(
                    hdf,
                    x="consistency",
                    y="important_matches",
                    size=hdf["ca"].clip(lower=1),
                    color="pos_group",
                    color_discrete_map=POS_COLORS,
                    hover_name="name",
                    hover_data={"ca": True, "injury_proneness": True, "versatility": True, "karakter": True},
                    title="Peta Mental Laga Besar (Consistency vs Important Matches)",
                    labels={"consistency": "Consistency (1–20)", "important_matches": "Important Matches (1–20)", "pos_group": "Lini"},
                )
                fig_hidden.add_vrect(x0=13.5, x1=20.5, fillcolor="rgba(16, 185, 129, 0.07)", line_width=0)
                fig_hidden.add_hrect(y0=13.5, y1=20.5, fillcolor="rgba(16, 185, 129, 0.07)", line_width=0)
                fig_hidden.update_xaxes(range=[1, 20.5])
                fig_hidden.update_yaxes(range=[1, 20.5])
                st.plotly_chart(_style_plotly(fig_hidden, height=410), width="stretch", config=PLOTLY_CONFIG)

            with hc_right:
                st.subheader("Profil Hidden Attributes Skuad")
                st.dataframe(
                    hdf.sort_values(["important_matches", "consistency"], ascending=False)[
                        ["name", "position", "karakter", "consistency", "important_matches", "injury_proneness", "versatility", "dirtiness"]
                    ],
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "name": st.column_config.TextColumn("Pemain"),
                        "position": st.column_config.TextColumn("Posisi"),
                        "karakter": st.column_config.TextColumn("Karakter"),
                        "consistency": st.column_config.ProgressColumn("Konsisten", min_value=0, max_value=20, format="%d"),
                        "important_matches": st.column_config.ProgressColumn("Laga Besar", min_value=0, max_value=20, format="%d"),
                        "injury_proneness": st.column_config.ProgressColumn("Rawan Cedera", min_value=0, max_value=20, format="%d"),
                        "versatility": st.column_config.ProgressColumn("Versatility", min_value=0, max_value=20, format="%d"),
                        "dirtiness": st.column_config.ProgressColumn("Agresif", min_value=0, max_value=20, format="%d"),
                    },
                )

    with sub_stats:
        kind_options = {
            "Semua Kompetisi (OVERALL)": "OVERALL",
            "Liga (LEAGUE)": "LEAGUE",
            "Piala Domestik (CUP)": "CUP",
            "Kontinental (CONTINENTAL)": "CONTINENTAL",
        }
        chosen_kind_label = st.selectbox("Cakupan Kompetisi", list(kind_options.keys()), key="season_stats_kind")
        chosen_kind = kind_options[chosen_kind_label]

        if active_save_path:
            all_st = save_bundle.get("season_stats_all", pd.DataFrame()) if save_bundle else pd.DataFrame()
            if not all_st.empty:
                stats_df = (
                    all_st[all_st["kind"] == chosen_kind].sort_values(["avg_rating", "goals"], ascending=False).reset_index(drop=True)
                    if chosen_kind != "ALL"
                    else all_st.sort_values(["avg_rating", "goals"], ascending=False).reset_index(drop=True)
                )
            else:
                stats_df = pd.DataFrame()
        elif input_mode == "Data Demo (Simulasi)":
            stats_df = build_demo_season_stats()
        else:
            stats_df = pd.DataFrame()

        if stats_df.empty:
            st.info(
                "Belum ada data statistik performa musim yang tersedia (pastikan file `.fm` lokal dimuat "
                "dan musim sudah berjalan)."
            )
        else:
            top_scorer = stats_df.sort_values(["goals", "avg_rating"], ascending=False).iloc[0]
            top_assister = stats_df.sort_values(["assists", "avg_rating"], ascending=False).iloc[0]
            top_rated = stats_df.sort_values("avg_rating", ascending=False).iloc[0]
            total_goals = int(stats_df["goals"].sum())
            total_xg = float(stats_df["xg"].sum())

            sk1, sk2, sk3, sk4 = st.columns(4)
            sk1.metric("Top Skor", f"{top_scorer['name']}", f"{int(top_scorer['goals'])} gol (xG {top_scorer['xg']:.1f})")
            sk2.metric("Top Assist", f"{top_assister['name']}", f"{int(top_assister['assists'])} assist (xA {top_assister['xa']:.1f})")
            sk3.metric("Rating Tertinggi", f"{top_rated['name']}", f"Rating {top_rated['avg_rating']:.2f} ({int(top_rated['potm'])} POTM)")
            sk4.metric("Produktivitas Tim", f"{total_goals} Gol", f"Total xG {total_xg:.1f} ({total_goals - total_xg:+.1f})")

            sc_left, sc_right = st.columns([2, 3])
            with sc_left:
                xg_top = stats_df[(stats_df["goals"] > 0) | (stats_df["xg"] >= 1.0)].sort_values("goals", ascending=False).head(8)
                if not xg_top.empty:
                    xg_melt = xg_top.melt(id_vars=["name"], value_vars=["goals", "xg"], var_name="Metrik", value_name="Nilai")
                    xg_melt["Metrik"] = xg_melt["Metrik"].map({"goals": "Gol Aktual", "xg": "Expected Goals (xG)"})
                    fig_xg = px.bar(
                        xg_melt,
                        x="Nilai",
                        y="name",
                        color="Metrik",
                        barmode="group",
                        orientation="h",
                        color_discrete_map={"Gol Aktual": "#10b981", "Expected Goals (xG)": "#38bdf8"},
                        title="Ketajaman Finishing: Gol Aktual vs xG",
                        labels={"Nilai": "Jumlah", "name": ""},
                    )
                    st.plotly_chart(_style_plotly(fig_xg, height=390), width="stretch", config=PLOTLY_CONFIG)
                else:
                    st.info("Belum ada data gol / xG untuk ditampilkan.")

            with sc_right:
                st.subheader("Tabel Performa Musim")
                st.dataframe(
                    stats_df[["name", "apps", "minutes", "avg_rating", "goals", "xg", "assists", "xa", "potm", "mistakes"]],
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "name": st.column_config.TextColumn("Pemain"),
                        "apps": st.column_config.NumberColumn("Main", format="%d"),
                        "minutes": st.column_config.NumberColumn("Menit", format="%d"),
                        "avg_rating": st.column_config.ProgressColumn("Rating", min_value=5.5, max_value=8.5, format="%.2f"),
                        "goals": st.column_config.NumberColumn("Gol", format="%d"),
                        "xg": st.column_config.NumberColumn("xG", format="%.1f"),
                        "assists": st.column_config.NumberColumn("Ast", format="%d"),
                        "xa": st.column_config.NumberColumn("xA", format="%.1f"),
                        "potm": st.column_config.NumberColumn("POTM", format="%d"),
                        "mistakes": st.column_config.NumberColumn("Blunder", format="%d"),
                    },
                )

# ------------------------------------------------------------------------------
# TAB 6: JADWAL, KLASEMEN & ANALISIS LAWAN (NEXT MATCH SCOUT)
# ------------------------------------------------------------------------------
with tab_match:
    if not active_save_path:
        st.info(
            "Fitur **Klasemen Liga, Jadwal Pertandingan, dan Analisis Lawan (Next Match)** membaca data langsung dari "
            "file `.fm` lokal kamu. Masukkan path folder/file `.fm` di sidebar untuk mengaktifkannya."
        )
    else:
        lf_data = save_bundle.get("lf_data") if save_bundle else extract_league_and_fixtures_from_fmsave(active_save_path, active_club_uid)
        if lf_data.get("fixtures_warning"):
            st.warning(
                "Sebagian data jadwal/klasemen belum terbaca karena FM27 baru saja update ke build baru yang belum didukung penuh `fmsave 0.18.1`. "
                "Fitur skuad, taktik, performa musim, transfer, scout lawan, duel 2 formasi, dan Chat AI tetap aktif normal."
            )
        league_df = lf_data["league_df"]
        upcoming_df = lf_data["upcoming_df"]
        recent_own_df = lf_data["recent_own_df"]
        club_map = lf_data["club_map"]

        sub_opp, sub_self, sub_league = st.tabs(["Analisis Lawan (Next Match)", "Evaluasi Tim Kita", "Klasemen & Jadwal"])

        with sub_opp:
            # Deteksi lawan pertandingan berikutnya secara otomatis
            next_match = upcoming_df.iloc[0] if not upcoming_df.empty else None
            opp_names = list(club_map.keys())
            default_opp_idx = 0
            if next_match is not None and next_match["opponent"] in opp_names:
                default_opp_idx = opp_names.index(next_match["opponent"])

            if not opp_names:
                st.info("Belum ada daftar klub lawan yang terbaca dari jadwal/klasemen save `.fm` ini.")
            else:
                om1, om2 = st.columns([2, 3])
                with om1:
                    selected_opp_name = st.selectbox(
                        "Pilih Lawan untuk Dianalisis (Default: Next Match)",
                        options=opp_names,
                        index=default_opp_idx,
                        key="opp_scout_select",
                    )
                with om2:
                    if next_match is not None and selected_opp_name == next_match["opponent"]:
                        st.markdown(
                            f"""
                            <div class="fm-card">
                                <div class="fm-card-label">Next Match · {next_match['competition']}</div>
                                <div class="fm-card-value">{club_label} vs {next_match['opponent']}</div>
                                <div class="fm-card-sub">{next_match['date']} • {next_match['venue']}</div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    else:
                        st.markdown(
                            f"""
                            <div class="fm-card">
                                <div class="fm-card-label">Scout Lawan</div>
                                <div class="fm-card-value">{club_label} vs {selected_opp_name}</div>
                                <div class="fm-card-sub">Perbandingan skuad, performa 5 laga terakhir & titik lemah lawan</div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                # Hitung rata-rata CA per lini kita sebagai pembanding
                own_line_ca_pairs = tuple(
                    (pg, round(float(df_filtered[df_filtered["pos_group"] == pg]["ca"].mean()), 1))
                    if not df_filtered[df_filtered["pos_group"] == pg].empty
                    else (pg, 0.0)
                    for pg in ["GK", "DF", "MF", "FW"]
                )
                opp_uid = club_map[selected_opp_name]
                opp_cache_key = f"loaded_opp_{active_save_path}_{opp_uid}"
                load_opp_btn = st.button(
                    f"Analisis Lawan: {selected_opp_name}",
                    key=f"btn_load_opp_{opp_uid}",
                    type="primary",
                )
                if load_opp_btn:
                    st.session_state[opp_cache_key] = True

                opp_report = None
                if st.session_state.get(opp_cache_key):
                    with st.spinner(f"Menganalisis kekuatan & kelemahan {selected_opp_name}..."):
                        opp_report = analyze_opponent_from_fmsave(active_save_path, opp_uid, float(avg_ca), own_line_ca_pairs)
                else:
                    st.info(
                        f"Klik **Analisis Lawan: {selected_opp_name}** di atas untuk memuat laporan lawan, duel 2 formasi, dan Chat AI "
                        "(dibuat on-demand agar loading awal aplikasi tetap cepat saat FM27 sedang berjalan)."
                    )

                if opp_report:
                    # KPI Ringkas Lawan
                    ok1, ok2, ok3, ok4 = st.columns(4)
                    ok1.metric("Form 5 Laga Terakhir", opp_report["form_str"])
                    ok2.metric("Gol / Kebobolan (5 Laga)", f"{opp_report['gf5']} - {opp_report['ga5']}", f"Selisih {opp_report['gf5'] - opp_report['ga5']:+d}")
                    ok3.metric("Rata-rata CA Lawan", f"{opp_report['opp_avg_ca']:.0f}", f"vs Kita {avg_ca:.0f} ({avg_ca - opp_report['opp_avg_ca']:+.0f})")
                    tac_summary = opp_report["opp_tactics"][0]["style"] if opp_report["opp_tactics"] else "Tidak terbaca"
                    ok4.metric("Gaya Taktik Lawan", tac_summary)

                    st.info(f"**Saran Pemilihan Skuad:** {opp_report['squad_advice']}")

                    # Baris 1: 5 Laga Terakhir Lawan + Perbandingan Lini Kita vs Lawan
                    oc1, oc2 = st.columns([3, 2])
                    with oc1:
                        st.subheader(f"5 Pertandingan Terakhir {selected_opp_name}")
                        if opp_report["recent_df"].empty:
                            st.caption("Belum ada riwayat pertandingan terbaru lawan di save ini.")
                        else:
                            st.dataframe(
                                opp_report["recent_df"],
                                width="stretch",
                                hide_index=True,
                                column_config={
                                    "date": st.column_config.TextColumn("Tanggal"),
                                    "venue": st.column_config.TextColumn("Venue"),
                                    "lawan": st.column_config.TextColumn("Lawan"),
                                    "skor": st.column_config.TextColumn("Skor"),
                                    "hasil": st.column_config.TextColumn("Hasil"),
                                    "kompetisi": st.column_config.TextColumn("Kompetisi"),
                                },
                            )
                    with oc2:
                        own_lmap = dict(own_line_ca_pairs)
                        opp_lmap = opp_report["opp_line_ca"]
                        cmp_rows = []
                        for pg in ["GK", "DF", "MF", "FW"]:
                            cmp_rows.append({"Lini": pg, "Tim": club_label, "CA": own_lmap.get(pg, 0.0)})
                            cmp_rows.append({"Lini": pg, "Tim": selected_opp_name, "CA": opp_lmap.get(pg, 0.0)})
                        fig_cmp = px.bar(
                            pd.DataFrame(cmp_rows),
                            x="Lini",
                            y="CA",
                            color="Tim",
                            barmode="group",
                            text_auto=".0f",
                            color_discrete_map={club_label: "#10b981", selected_opp_name: "#f43f5e"},
                            title="Perbandingan Kualitas Lini (Kita vs Lawan)",
                        )
                        fig_cmp.update_traces(textposition="outside", textfont=dict(color="#f8fafc", size=12))
                        fig_cmp.update_yaxes(range=[0, 205])
                        st.plotly_chart(_style_plotly(fig_cmp, height=350), width="stretch", config=PLOTLY_CONFIG)

                    # Baris 2: Kelemahan, Kekuatan, & Saran Taktik Counter
                    wc1, wc2 = st.columns(2)
                    with wc1:
                        st.subheader("Kelemahan Lawan")
                        if opp_report["weaknesses"]:
                            for w in opp_report["weaknesses"]:
                                st.markdown(f"- {w}")
                        else:
                            st.caption("Tidak terdeteksi kelemahan mencolok dari data atribut/form.")

                        st.subheader("Rekomendasi Taktik Counter")
                        for tip in opp_report["counter_tips"]:
                            st.markdown(f"- {tip}")

                    with wc2:
                        st.subheader("Kekuatan & Pemain Berbahaya")
                        if opp_report["strengths"]:
                            for s_txt in opp_report["strengths"]:
                                st.markdown(f"- {s_txt}")
                        if not opp_report["key_threats"].empty:
                            st.dataframe(
                                opp_report["key_threats"],
                                width="stretch",
                                hide_index=True,
                                column_config={
                                    "name": st.column_config.TextColumn("Pemain Berbahaya"),
                                    "position": st.column_config.TextColumn("Posisi"),
                                    "age": st.column_config.NumberColumn("Usia", format="%d"),
                                    "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                                    "pa": st.column_config.ProgressColumn("PA", min_value=0, max_value=200, format="%d"),
                                },
                            )

                    # Baris 2.5: Duel 2 Formasi Head-to-Head (Kita vs Lawan)
                    opp_squad_full = opp_report.get("opp_squad_df", pd.DataFrame())
                    if not opp_squad_full.empty:
                        st.divider()
                        st.subheader(f"Simulasi Duel 2 Formasi — {club_label} vs {selected_opp_name}")
                        default_own_f = _pick_best_formation_for_df(df_filtered)
                        default_opp_f = _pick_best_formation_for_df(opp_squad_full)

                        df_c1, df_c2 = st.columns(2)
                        with df_c1:
                            duel_own_form = st.selectbox(
                                f"Formasi {club_label} (Kita)",
                                options=list(FORMATIONS.keys()),
                                index=list(FORMATIONS.keys()).index(default_own_f),
                                key=f"duel_own_f_{selected_opp_name}",
                            )
                        with df_c2:
                            duel_opp_form = st.selectbox(
                                f"Formasi {selected_opp_name} (Lawan)",
                                options=list(FORMATIONS.keys()),
                                index=list(FORMATIONS.keys()).index(default_opp_f),
                                key=f"duel_opp_f_{selected_opp_name}",
                            )

                        duel_own_xi, _, _ = select_best_xi(df_filtered, duel_own_form)
                        duel_opp_xi, _, _ = select_best_xi(opp_squad_full, duel_opp_form)
                        duel_res = evaluate_formation_duel(
                            duel_own_xi, duel_own_form, duel_opp_xi, duel_opp_form, club_label, selected_opp_name
                        )

                        # Kartu Prediksi & Visual Bar Persentase Keunggulan
                        st.markdown(
                            f"""
                            <div class="fm-card">
                                <div class="fm-card-label">Prediksi Keunggulan Pertandingan · {duel_own_form} vs {duel_opp_form}</div>
                                <div class="fm-card-value">{duel_res['verdict']}</div>
                                <div class="fm-card-sub">
                                    Rata-rata CA Starting XI: <b>{club_label} {duel_res['own_avg_ca']}</b> vs <b>{selected_opp_name} {duel_res['opp_avg_ca']}</b><br/>
                                    {duel_res['tac_note']}
                                </div>
                                <div style="margin-top:0.65rem;display:flex;height:14px;border-radius:999px;overflow:hidden;border:1px solid rgba(148,163,184,0.28);">
                                    <div style="width:{duel_res['own_pct']}%;background:#10b981;"></div>
                                    <div style="width:{duel_res['opp_pct']}%;background:#f43f5e;"></div>
                                </div>
                                <div style="display:flex;justify-content:space-between;font-size:0.78rem;margin-top:0.25rem;opacity:0.9;">
                                    <span style="color:#34d399;font-weight:700;">{club_label} {duel_res['own_pct']}%</span>
                                    <span style="color:#fb7185;font-weight:700;">{duel_res['opp_pct']}% {selected_opp_name}</span>
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )

                        dp_col1, dp_col2 = st.columns([3, 2])
                        with dp_col1:
                            fig_duel = build_duel_pitch_figure(
                                duel_own_xi, club_label, duel_own_form, duel_opp_xi, selected_opp_name, duel_opp_form
                            )
                            st.plotly_chart(fig_duel, width="stretch", config=PLOTLY_CONFIG)
                        with dp_col2:
                            st.subheader("Duel Kunci per Sektor")
                            st.dataframe(
                                pd.DataFrame(duel_res["sectors"]),
                                width="stretch",
                                hide_index=True,
                                column_config={
                                    "Duel Sektor": st.column_config.TextColumn("Sektor"),
                                    "Kita": st.column_config.NumberColumn(club_label, format="%.1f"),
                                    "Lawan": st.column_config.NumberColumn(selected_opp_name, format="%.1f"),
                                    "Unggul": st.column_config.TextColumn("Unggul"),
                                },
                            )
                            with st.expander(f"Susunan XI {selected_opp_name} ({duel_opp_form})"):
                                st.dataframe(
                                    duel_opp_xi[["slot", "name", "position", "ca"]],
                                    width="stretch",
                                    hide_index=True,
                                    column_config={
                                        "slot": st.column_config.TextColumn("Slot"),
                                        "name": st.column_config.TextColumn("Pemain Lawan"),
                                        "position": st.column_config.TextColumn("Posisi"),
                                        "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                                    },
                                )

                    # Baris 3: Chat AI Asisten Manajer khusus pertandingan ini
                    st.divider()
                    st.subheader(f"Asisten Taktik AI — {club_label} vs {selected_opp_name}")
                    st.caption(
                        "Tanyakan strategi counter, opposition instructions, formasi, atau pilihan starter khusus menghadapi lawan ini."
                    )

                    chat_store = _load_ai_chat_store()
                    match_chat_id = f"{club_label} vs {selected_opp_name}"
                    chat_key = f"ai_chat_{club_label}_{selected_opp_name}"
                    if chat_key not in st.session_state:
                        st.session_state[chat_key] = list(chat_store.get(match_chat_id, []))

                    # Tombol pertanyaan cepat (ramah HP)
                    quick_prompts = [
                        f"Taktik & instruksi terbaik untuk mengalahkan {selected_opp_name}?",
                        f"Bagaimana cara meredam pemain paling berbahaya {selected_opp_name}?",
                        f"Haruskah pakai Tim Inti atau Tim Rotasi lawan {selected_opp_name}?",
                        f"Siapa 3 pemain kunci kita yang wajib starter lawan {selected_opp_name}?",
                    ]
                    qp_cols = st.columns(2)
                    clicked_prompt = None
                    for i_q, qp in enumerate(quick_prompts):
                        with qp_cols[i_q % 2]:
                            if st.button(qp, key=f"qp_{chat_key}_{i_q}", width="stretch"):
                                clicked_prompt = qp

                    # Tampilkan riwayat percakapan laga ini
                    for msg in st.session_state[chat_key]:
                        with st.chat_message(msg["role"]):
                            if msg.get("time"):
                                st.caption(msg["time"])
                            st.markdown(msg["content"])

                    with st.form(key=f"ai_form_{chat_key}", clear_on_submit=True):
                        f_c1, f_c2 = st.columns([5, 1])
                        with f_c1:
                            user_q = st.text_input(
                                "Tanya Asisten AI...",
                                placeholder=f"Contoh: Bagaimana cara eksploitasi kelemahan {selected_opp_name}?",
                                label_visibility="collapsed",
                            )
                        with f_c2:
                            send_clicked = st.form_submit_button("Kirim", width="stretch")

                    final_q = clicked_prompt or (user_q.strip() if send_clicked and user_q.strip() else None)
                    if final_q:
                        now_str = datetime.now().strftime("%d/%m %H:%M")
                        st.session_state[chat_key].append({"role": "user", "content": final_q, "time": now_str})
                        ctx_prompt = _build_match_ai_context(club_label, df_filtered, selected_opp_name, opp_report)
                        with st.spinner("Asisten AI sedang menyusun analisis taktik..."):
                            ai_reply = _ask_tactical_ai(
                                final_q, ctx_prompt, st.session_state[chat_key][:-1], gemini_api_key, opp_report
                            )
                        st.session_state[chat_key].append({"role": "assistant", "content": ai_reply, "time": now_str})
                        chat_store[match_chat_id] = st.session_state[chat_key]
                        _save_ai_chat_store(chat_store)
                        st.rerun()

                    act_c1, act_c2 = st.columns([1, 2])
                    with act_c1:
                        if st.session_state[chat_key]:
                            if st.button("Hapus Chat Laga Ini", key=f"clear_{chat_key}"):
                                st.session_state[chat_key] = []
                                chat_store.pop(match_chat_id, None)
                                _save_ai_chat_store(chat_store)
                                st.rerun()

                    # Viewer Riwayat Chat AI untuk semua lawan sebelumnya (selalu tampil)
                    saved_matches = [m_id for m_id, msgs in chat_store.items() if msgs]
                    with st.expander(f"Riwayat Chat Tersimpan ({len(saved_matches)} laga)"):
                        if not saved_matches:
                            st.caption("Belum ada riwayat chat tersimpan. Kirim pertanyaan di atas untuk mulai menyimpan riwayat otomatis.")
                        else:
                            for m_id in reversed(saved_matches):
                                msgs = chat_store[m_id]
                                st.markdown(f"**⚽ {m_id}** ({len(msgs) // 2} tanya-jawab)")
                                for m in msgs:
                                    role_lbl = "Kamu" if m["role"] == "user" else "🤖 Asisten AI"
                                    ts_lbl = f" • {m['time']}" if m.get("time") else ""
                                    st.markdown(f"**{role_lbl}{ts_lbl}:** {m['content']}")
                                st.divider()
                            if st.button("Hapus Semua Riwayat Chat", key=f"clear_all_hist_{chat_key}"):
                                for m_id in saved_matches:
                                    chat_store.pop(m_id, None)
                                _save_ai_chat_store(chat_store)
                                st.session_state[chat_key] = []
                                st.rerun()

        with sub_self:
            st.subheader(f"Evaluasi Performa & Kelemahan {club_label} (Laga Terakhir)")
            if recent_own_df.empty:
                st.info("Belum ada riwayat pertandingan terakhir yang dimainkan pada save `.fm` ini.")
            else:
                all_st_self = save_bundle.get("season_stats_all", pd.DataFrame()) if save_bundle else pd.DataFrame()
                self_diag = diagnose_own_recent_matches(recent_own_df, all_st_self)
                sm = self_diag["summary"]

                ek1, ek2, ek3, ek4 = st.columns(4)
                ek1.metric(f"Form {sm['matches']} Laga", sm["form"], f"Gol {sm['gf']} - {sm['ga']} ({sm['gf'] - sm['ga']:+d})")
                if sm["has_stats"]:
                    ek2.metric("Penguasaan & Umpan", f"{sm['avg_poss']:.0f}%", f"Akurasi umpan {sm['avg_pass']:.1f}%")
                    ek3.metric("Tembakan & xG", f"{sm['avg_shots']:.1f}/laga", f"On Target {sm['avg_sot']:.1f} · xG {sm['tot_xg']:.1f}")
                    ek4.metric("Duel Tekel & Udara", f"{sm['avg_tackle']:.0f}% tekel", f"Menang udara {sm['avg_header']:.0f}%")
                else:
                    ek2.metric("Rata-rata Gol", f"{sm['gf'] / max(1, sm['matches']):.2f}/laga")
                    ek3.metric("Rata-rata Kebobolan", f"{sm['ga'] / max(1, sm['matches']):.2f}/laga")
                    ek4.metric("Detail Match Stats", "Belum tersedia", "Mainkan laga untuk detail xG")

                ec1, ec2 = st.columns(2)
                with ec1:
                    st.subheader("Kelemahan Kita di Laga Terakhir")
                    for w_item in self_diag["weaknesses"]:
                        st.markdown(f"- {w_item}")
                with ec2:
                    st.subheader("Yang Harus Dibenahi Biar Menang")
                    for f_item in self_diag["fixes"]:
                        st.markdown(f"- {f_item}")

                st.divider()
                st.subheader("Detail Statistik Laga Terakhir Kita")
                disp_cols = ["date", "venue", "opponent", "skor", "hasil", "competition"]
                if sm["has_stats"]:
                    disp_cols += ["poss", "shots", "sot", "xg", "pass_acc", "tackle_acc", "header_acc"]
                st.dataframe(
                    recent_own_df[[c for c in disp_cols if c in recent_own_df.columns]].head(8),
                    width="stretch",
                    hide_index=True,
                    column_config={
                        "date": st.column_config.TextColumn("Tanggal"),
                        "venue": st.column_config.TextColumn("Venue"),
                        "opponent": st.column_config.TextColumn("Lawan"),
                        "skor": st.column_config.TextColumn("Skor"),
                        "hasil": st.column_config.TextColumn("Hasil"),
                        "competition": st.column_config.TextColumn("Kompetisi"),
                        "poss": st.column_config.NumberColumn("Poss %", format="%d%%"),
                        "shots": st.column_config.NumberColumn("Shot", format="%d"),
                        "sot": st.column_config.NumberColumn("OnT", format="%d"),
                        "xg": st.column_config.NumberColumn("xG", format="%.2f"),
                        "pass_acc": st.column_config.NumberColumn("Pass %", format="%.1f%%"),
                        "tackle_acc": st.column_config.NumberColumn("Tekel %", format="%.0f%%"),
                        "header_acc": st.column_config.NumberColumn("Udara %", format="%.0f%%"),
                    },
                )

                if not self_diag["underperformers"].empty:
                    st.subheader("Pemain yang Perlu Dievaluasi / Dirotasi")
                    st.dataframe(
                        self_diag["underperformers"],
                        width="stretch",
                        hide_index=True,
                        column_config={
                            "name": st.column_config.TextColumn("Pemain"),
                            "apps": st.column_config.NumberColumn("Main", format="%d"),
                            "avg_rating": st.column_config.ProgressColumn("Rating", min_value=5.5, max_value=8.5, format="%.2f"),
                            "goals": st.column_config.NumberColumn("Gol", format="%d"),
                            "xg": st.column_config.NumberColumn("xG", format="%.1f"),
                            "mistakes": st.column_config.NumberColumn("Blunder", format="%d"),
                            "catatan": st.column_config.TextColumn("Catatan Evaluasi"),
                        },
                    )

                # Chat AI Interaktif khusus Evaluasi Tim Kita (dengan riwayat tersimpan permanen)
                st.divider()
                st.subheader(f"Asisten Evaluasi AI — {club_label}")
                st.caption(
                    "Diskusikan kelemahan tim dari laga terakhir, penyesuaian instruksi taktik, latihan mingguan, atau rotasi pemain."
                )

                self_chat_store = _load_ai_chat_store()
                self_chat_id = f"Evaluasi {club_label}"
                self_chat_key = f"ai_self_chat_{club_label}"
                if self_chat_key not in st.session_state:
                    st.session_state[self_chat_key] = list(self_chat_store.get(self_chat_id, []))

                self_quick_prompts = [
                    f"Apa kelemahan utama {club_label} di laga terakhir dan cara memperbaikinya?",
                    "Instruksi taktik apa yang harus diubah agar finishing kita lebih tajam?",
                    "Bagaimana cara membuat lini belakang kita lebih sulit kebobolan?",
                    "Siapa pemain yang sebaiknya dirotasi atau dicadangkan berdasarkan performa terakhir?",
                ]
                sq_cols = st.columns(2)
                self_clicked_q = None
                for i_sq, sqp in enumerate(self_quick_prompts):
                    with sq_cols[i_sq % 2]:
                        if st.button(sqp, key=f"sqp_{self_chat_key}_{i_sq}", width="stretch"):
                            self_clicked_q = sqp

                for msg in st.session_state[self_chat_key]:
                    with st.chat_message(msg["role"]):
                        if msg.get("time"):
                            st.caption(msg["time"])
                        st.markdown(msg["content"])

                with st.form(key=f"ai_self_form_{self_chat_key}", clear_on_submit=True):
                    sf_c1, sf_c2 = st.columns([5, 1])
                    with sf_c1:
                        self_user_q = st.text_input(
                            "Tanya Asisten Evaluasi AI...",
                            placeholder=f"Contoh: Kenapa {club_label} sering buang peluang di 5 laga terakhir?",
                            label_visibility="collapsed",
                        )
                    with sf_c2:
                        self_send_clicked = st.form_submit_button("Kirim", width="stretch")

                final_self_q = self_clicked_q or (self_user_q.strip() if self_send_clicked and self_user_q.strip() else None)
                if final_self_q:
                    now_str_s = datetime.now().strftime("%d/%m %H:%M")
                    st.session_state[self_chat_key].append({"role": "user", "content": final_self_q, "time": now_str_s})
                    under_summary = ""
                    if not self_diag["underperformers"].empty:
                        under_summary = "\nPemain perlu evaluasi:\n" + "\n".join(
                            f"- {r['name']} (Main {int(r['apps'])}, Rating {r['avg_rating']:.2f}, Gol {int(r['goals'])}/xG {r['xg']:.1f}, Blunder {int(r['mistakes'])}): {r['catatan']}"
                            for _, r in self_diag["underperformers"].head(6).iterrows()
                        )
                    recent_matches_txt = "\n".join(
                        f"- {r['date']} ({r['venue']} vs {r['opponent']}): {r['skor']} [{r['hasil']}] ({r['competition']})"
                        for _, r in recent_own_df.head(5).iterrows()
                    )
                    self_ctx = (
                        f"Kamu Asisten Manajer & Analis Taktik FM27 untuk klub {club_label}. Jawab dalam bahasa Indonesia yang ringkas, tajam, dan langsung bisa diterapkan di FM27.\n\n"
                        f"RINGKASAN {sm['matches']} LAGA TERAKHIR {club_label}:\n"
                        f"- Form: {sm['form']} (Gol {sm['gf']} - Kebobolan {sm['ga']})\n"
                        f"- Statistik rata-rata: Poss {sm['avg_poss']}%, Shot {sm['avg_shots']}/laga, On Target {sm['avg_sot']}/laga, "
                        f"xG total {sm['tot_xg']}, Pass {sm['avg_pass']}%, Tekel {sm['avg_tackle']}%, Udara {sm['avg_header']}%\n"
                        f"- Detail laga terakhir:\n{recent_matches_txt}\n"
                        f"- Kelemahan terdeteksi: {'; '.join(self_diag['weaknesses'])}\n"
                        f"- Saran awal: {'; '.join(self_diag['fixes'])}{under_summary}\n"
                    )
                    with st.spinner("Asisten AI sedang menyusun evaluasi tim..."):
                        ai_self_reply = _ask_tactical_ai(
                            final_self_q,
                            self_ctx,
                            st.session_state[self_chat_key][:-1],
                            gemini_api_key,
                            {"squad_advice": "", "key_threats": pd.DataFrame(), "weaknesses": self_diag["weaknesses"], "counter_tips": self_diag["fixes"]},
                        )
                    st.session_state[self_chat_key].append({"role": "assistant", "content": ai_self_reply, "time": now_str_s})
                    self_chat_store[self_chat_id] = st.session_state[self_chat_key]
                    _save_ai_chat_store(self_chat_store)
                    st.rerun()

                if st.session_state[self_chat_key]:
                    if st.button("Hapus Chat Evaluasi", key=f"clear_{self_chat_key}"):
                        st.session_state[self_chat_key] = []
                        self_chat_store.pop(self_chat_id, None)
                        _save_ai_chat_store(self_chat_store)
                        st.rerun()

        with sub_league:
            lc1, lc2 = st.columns([3, 2])
            with lc1:
                avail_tables = lf_data.get("league_tables") or {}
                if avail_tables:
                    table_names = list(avail_tables.keys())
                    selected_tbl_name = (
                        st.selectbox("Pilih Klasemen Kompetisi", table_names, index=0, key="select_league_table")
                        if len(table_names) > 1
                        else table_names[0]
                    )
                    active_tbl_df = avail_tables[selected_tbl_name]["df"]
                    is_uefa_tbl = bool(avail_tables[selected_tbl_name].get("is_uefa", False))
                else:
                    selected_tbl_name = lf_data["league_name"] or "Liga"
                    active_tbl_df = league_df
                    is_uefa_tbl = False

                st.subheader(f"Klasemen — {selected_tbl_name}")
                if active_tbl_df.empty:
                    st.info("Klasemen liga belum terbaca dari save `.fm` ini.")
                else:
                    total_clubs = len(active_tbl_df)
                    rel_cutoff = total_clubs - 3 if total_clubs >= 16 else total_clubs - 2

                    tbl_rows_html: list[str] = []
                    for _, lr in active_tbl_df.iterrows():
                        pos_n = int(lr["pos"])
                        c_name = str(lr["club"])
                        is_own = (c_name == club_label) or (lr.get("club_uid") == active_club_uid)

                        if is_uefa_tbl:
                            if 1 <= pos_n <= 8:
                                badge = "<span style='background:rgba(56,189,248,0.18);color:#38bdf8;border:1px solid rgba(56,189,248,0.45);padding:1px 6px;border-radius:6px;font-size:0.72rem;font-weight:700;'>R16</span>"
                                border_color = "#38bdf8"
                            elif 9 <= pos_n <= 24:
                                badge = "<span style='background:rgba(251,146,60,0.18);color:#fb923c;border:1px solid rgba(251,146,60,0.45);padding:1px 6px;border-radius:6px;font-size:0.72rem;font-weight:700;'>PO</span>"
                                border_color = "#fb923c"
                            else:
                                badge = "<span style='background:rgba(244,63,94,0.20);color:#fb7185;border:1px solid rgba(244,63,94,0.5);padding:1px 6px;border-radius:6px;font-size:0.72rem;font-weight:700;'>OUT</span>"
                                border_color = "#f43f5e"
                        else:
                            if pos_n == 1:
                                badge = "<span style='background:rgba(245,158,11,0.22);color:#fbbf24;border:1px solid rgba(245,158,11,0.5);padding:1px 6px;border-radius:6px;font-size:0.72rem;font-weight:700;'>C</span>"
                                border_color = "#fbbf24"
                            elif 2 <= pos_n <= 4:
                                badge = "<span style='background:rgba(56,189,248,0.18);color:#38bdf8;border:1px solid rgba(56,189,248,0.45);padding:1px 6px;border-radius:6px;font-size:0.72rem;font-weight:700;'>UCL</span>"
                                border_color = "#38bdf8"
                            elif pos_n == 5:
                                badge = "<span style='background:rgba(251,146,60,0.18);color:#fb923c;border:1px solid rgba(251,146,60,0.45);padding:1px 6px;border-radius:6px;font-size:0.72rem;font-weight:700;'>UEL</span>"
                                border_color = "#fb923c"
                            elif pos_n == 6:
                                badge = "<span style='background:rgba(52,211,153,0.18);color:#34d399;border:1px solid rgba(52,211,153,0.45);padding:1px 6px;border-radius:6px;font-size:0.72rem;font-weight:700;'>UECL</span>"
                                border_color = "#34d399"
                            elif pos_n > rel_cutoff:
                                badge = "<span style='background:rgba(244,63,94,0.20);color:#fb7185;border:1px solid rgba(244,63,94,0.5);padding:1px 6px;border-radius:6px;font-size:0.72rem;font-weight:700;'>R</span>"
                                border_color = "#f43f5e"
                            else:
                                badge = ""
                                border_color = "transparent"

                        row_bg = "background:rgba(16,185,129,0.14);font-weight:700;" if is_own else ""
                        gd_val = int(lr["gd"])
                        gd_str = f"+{gd_val}" if gd_val > 0 else str(gd_val)
                        tbl_rows_html.append(
                            f"<tr style='border-top:1px solid rgba(148,163,184,0.14);border-left:3px solid {border_color};{row_bg}'>"
                            f"<td style='padding:6px 6px;text-align:center;width:32px;'>{pos_n}</td>"
                            f"<td style='padding:6px 4px;text-align:center;width:48px;'>{badge}</td>"
                            f"<td style='padding:6px 8px;text-align:left;white-space:nowrap;'>{c_name}</td>"
                            f"<td style='padding:6px 6px;text-align:center;'>{int(lr['played'])}</td>"
                            f"<td style='padding:6px 6px;text-align:center;'>{int(lr['won'])}</td>"
                            f"<td style='padding:6px 6px;text-align:center;'>{int(lr['drawn'])}</td>"
                            f"<td style='padding:6px 6px;text-align:center;'>{int(lr['lost'])}</td>"
                            f"<td style='padding:6px 6px;text-align:center;'>{int(lr['gf'])}</td>"
                            f"<td style='padding:6px 6px;text-align:center;'>{int(lr['ga'])}</td>"
                            f"<td style='padding:6px 6px;text-align:center;'>{gd_str}</td>"
                            f"<td style='padding:6px 8px;text-align:center;font-weight:700;'>{int(lr['points'])}</td>"
                            f"</tr>"
                        )

                    legend_html = (
                        """
                        <span><b style="color:#38bdf8;">R16</b> Lolos Otomatis 16 Besar (1–8)</span>
                        <span><b style="color:#fb923c;">PO</b> Play-off Knockout (9–24)</span>
                        <span><b style="color:#fb7185;">OUT</b> Tersingkir (25–36)</span>
                        """
                        if is_uefa_tbl
                        else """
                        <span><b style="color:#fbbf24;">C</b> Juara / Puncak</span>
                        <span><b style="color:#38bdf8;">UCL</b> Champions League</span>
                        <span><b style="color:#fb923c;">UEL</b> Europa League</span>
                        <span><b style="color:#34d399;">UECL</b> Conference League</span>
                        <span><b style="color:#fb7185;">R</b> Degradasi</span>
                        """
                    )

                    st.markdown(
                        f"""
                        <div style="overflow-x:auto;border:1px solid rgba(148,163,184,0.22);border-radius:12px;background:rgba(148,163,184,0.04);">
                            <table style="width:100%;border-collapse:collapse;font-size:0.84rem;user-select:none;">
                                <thead>
                                    <tr style="background:rgba(148,163,184,0.10);color:#cbd5e1;">
                                        <th style="padding:8px 6px;text-align:center;">#</th>
                                        <th style="padding:8px 4px;text-align:center;">Zona</th>
                                        <th style="padding:8px 8px;text-align:left;">Klub</th>
                                        <th style="padding:8px 6px;text-align:center;">M</th>
                                        <th style="padding:8px 6px;text-align:center;">Mng</th>
                                        <th style="padding:8px 6px;text-align:center;">Seri</th>
                                        <th style="padding:8px 6px;text-align:center;">Klh</th>
                                        <th style="padding:8px 6px;text-align:center;">GM</th>
                                        <th style="padding:8px 6px;text-align:center;">GK</th>
                                        <th style="padding:8px 6px;text-align:center;">SG</th>
                                        <th style="padding:8px 8px;text-align:center;">Poin</th>
                                    </tr>
                                </thead>
                                <tbody>{''.join(tbl_rows_html)}</tbody>
                            </table>
                        </div>
                        <div style="margin-top:0.55rem;font-size:0.78rem;opacity:0.85;display:flex;flex-wrap:wrap;gap:0.65rem;">
                            {legend_html}
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
            with lc2:
                all_comp_names = sorted(
                    set(
                        (upcoming_df["competition"].tolist() if not upcoming_df.empty else [])
                        + (recent_own_df["competition"].tolist() if not recent_own_df.empty else [])
                    )
                )
                comp_filter = st.selectbox(
                    "Filter Kompetisi (Jadwal & Hasil)",
                    options=["Semua Kompetisi"] + all_comp_names,
                    key="schedule_comp_filter",
                )

                st.subheader("Jadwal & Rencana Rotasi Skuad")
                up_view = upcoming_df if comp_filter == "Semua Kompetisi" or upcoming_df.empty else upcoming_df[upcoming_df["competition"] == comp_filter]
                if up_view.empty:
                    st.info("Tidak ada jadwal pertandingan mendatang pada kompetisi ini.")
                else:
                    if "skuad_plan" in up_view.columns:
                        n_full = int((up_view["skuad_plan"] == "Full Tim").sum())
                        n_ringan = int((up_view["skuad_plan"] == "Rotasi Ringan").sum())
                        n_rot = int(up_view["skuad_plan"].isin(["Bisa Rotasi", "Rotasi Penuh"]).sum())
                        st.caption(f"Full Tim: **{n_full}** laga · Rotasi Ringan: **{n_ringan}** laga · Bisa Rotasi: **{n_rot}** laga")

                    up_rows_html: list[str] = []
                    for _, ur in up_view.iterrows():
                        plan_txt = str(ur.get("skuad_plan", "Full Tim"))
                        if plan_txt == "Full Tim":
                            p_badge = "<span style='background:rgba(244,63,94,0.18);color:#fb7185;border:1px solid rgba(244,63,94,0.45);padding:2px 6px;border-radius:4px;font-size:0.72rem;font-weight:700;white-space:nowrap;'>Full Tim</span>"
                        elif plan_txt == "Rotasi Ringan":
                            p_badge = "<span style='background:rgba(245,158,11,0.18);color:#fbbf24;border:1px solid rgba(245,158,11,0.45);padding:2px 6px;border-radius:4px;font-size:0.72rem;font-weight:700;white-space:nowrap;'>Rotasi Ringan</span>"
                        else:
                            p_badge = f"<span style='background:rgba(16,185,129,0.18);color:#34d399;border:1px solid rgba(16,185,129,0.45);padding:2px 6px;border-radius:4px;font-size:0.72rem;font-weight:700;white-space:nowrap;'>{plan_txt}</span>"

                        jeda_v = str(ur.get("jeda", "-"))
                        alasan_v = str(ur.get("alasan_plan", ""))
                        up_rows_html.append(
                            f"<tr style='border-top:1px solid rgba(148,163,184,0.14);' title='{alasan_v}'>"
                            f"<td style='padding:7px 6px;white-space:nowrap;font-size:0.80rem;color:#94a3b8;'>{ur['date']}<br><span style='font-size:0.70rem;'>Jeda: {jeda_v}</span></td>"
                            f"<td style='padding:7px 6px;'><b>{ur['opponent']}</b><br><span style='font-size:0.73rem;color:#94a3b8;'>{ur['venue']} · {ur['competition']}</span></td>"
                            f"<td style='padding:7px 6px;text-align:right;'>{p_badge}<br><span style='font-size:0.70rem;color:#94a3b8;'>{alasan_v}</span></td>"
                            f"</tr>"
                        )

                    st.markdown(
                        f"""
                        <div style="overflow-x:auto;border:1px solid rgba(148,163,184,0.22);border-radius:10px;background:rgba(148,163,184,0.04);">
                            <table style="width:100%;border-collapse:collapse;font-size:0.83rem;user-select:none;">
                                <thead>
                                    <tr style="background:rgba(148,163,184,0.10);color:#cbd5e1;">
                                        <th style="padding:8px 6px;text-align:left;">Tanggal</th>
                                        <th style="padding:8px 6px;text-align:left;">Pertandingan</th>
                                        <th style="padding:8px 6px;text-align:right;">Rekomendasi Skuad</th>
                                    </tr>
                                </thead>
                                <tbody>{''.join(up_rows_html)}</tbody>
                            </table>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                rec_view = recent_own_df if comp_filter == "Semua Kompetisi" or recent_own_df.empty else recent_own_df[recent_own_df["competition"] == comp_filter]
                if not rec_view.empty:
                    st.subheader("Hasil Terakhir Kita")
                    st.dataframe(
                        rec_view[["date", "venue", "opponent", "skor", "hasil", "competition"]],
                        width="stretch",
                        hide_index=True,
                        column_config={
                            "date": st.column_config.TextColumn("Tanggal"),
                            "venue": st.column_config.TextColumn("Venue"),
                            "opponent": st.column_config.TextColumn("Lawan"),
                            "skor": st.column_config.TextColumn("Skor"),
                            "hasil": st.column_config.TextColumn("Hasil"),
                            "competition": st.column_config.TextColumn("Kompetisi"),
                        },
                    )

# ------------------------------------------------------------------------------
# TAB 7: REKOMENDASI TRANSFER (BELI, PINJAM MASUK, PINJAMKAN KELUAR, JUAL)
# ------------------------------------------------------------------------------
with tab_transfer:
    transfer_plan = analyze_transfer_recommendations(df_filtered)
    buy_needs = transfer_plan["buy_needs"]
    loan_in_needs = transfer_plan["loan_in_needs"]
    loan_out_df = transfer_plan["loan_out_df"]
    sell_df = transfer_plan["sell_df"]

    sell_value_total = float(sell_df["market_value"].sum()) if not sell_df.empty else 0.0
    sell_wage_total = float(sell_df["wage_pw"].sum()) if not sell_df.empty else 0.0

    tk1, tk2, tk3, tk4 = st.columns(4)
    tk1.metric("Prioritas Belanja", f"{len(buy_needs)} lini", "Berdasarkan kedalaman & CA")
    tk2.metric("Layak Dipinjamkan", f"{len(loan_out_df)} pemain", "Muda butuh menit bermain")
    tk3.metric("Kandidat Jual", f"{len(sell_df)} pemain", f"Hemat {_format_money(sell_wage_total)}/mgg")
    tk4.metric("Potensi Dana Jual", _format_money(sell_value_total), "Estimasi nilai pasar")

    sub_buy, sub_loan_in, sub_loan_out, sub_sell = st.tabs(
        [
            "Beli Pemain",
            "Pinjam Masuk (Loan In)",
            "Pinjamkan Keluar (Loan Out)",
            "Jual Pemain",
        ]
    )

    with sub_buy:
        if buy_needs:
            st.subheader("Prioritas Posisi yang Perlu Direkrut")
            b_cols = st.columns(min(len(buy_needs), 4))
            for idx, item in enumerate(buy_needs):
                with b_cols[idx % len(b_cols)]:
                    st.markdown(
                        f"""
                        <div class="fm-card">
                            <div class="fm-card-label">{item['urgensi']} • {item['aksi']}</div>
                            <div class="fm-card-value">{item['lini']}</div>
                            <div class="fm-card-sub">Target CA minimal <b>{item['target_ca']}</b><br/>{item['alasan']}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
        else:
            st.success("Struktur skuad saat ini sudah sangat solid di semua lini! Kamu hanya perlu belanja oportunis untuk pemain kelas dunia.")

        st.divider()
        st.subheader("Cari Target Beli dari Save FM27")
        if active_save_path:
            default_buy_pos = buy_needs[0]["pos_group"] if buy_needs else "FW"
            bf1, bf2, bf3, bf4 = st.columns(4)
            with bf1:
                buy_pos = st.selectbox(
                    "Lini Target",
                    ["GK", "DF", "MF", "FW"],
                    index=["GK", "DF", "MF", "FW"].index(default_buy_pos),
                    key="buy_scan_pos",
                )
            with bf2:
                buy_min_ca = st.slider(
                    "Minimal CA",
                    min_value=80,
                    max_value=190,
                    value=int(min(180, max(100, round(avg_ca - 5)))),
                    key="buy_scan_ca",
                )
            with bf3:
                buy_max_age = st.slider("Usia Maksimal", min_value=17, max_value=35, value=26, key="buy_scan_age")
            with bf4:
                buy_max_budget = st.number_input(
                    "Budget Maks (£ Juta, 0 = bebas)",
                    min_value=0.0,
                    max_value=300.0,
                    value=60.0,
                    step=5.0,
                    key="buy_scan_budget",
                )

            if st.button("Scan Target Beli", key="btn_scan_buy"):
                with st.spinner("Mencari pemain terbaik di database save FM27..."):
                    df_buy_targets = scan_market_targets_from_fmsave(
                        active_save_path, active_club_uid, buy_pos, buy_min_ca, buy_max_age, buy_max_budget, mode="buy"
                    )
                if df_buy_targets.empty:
                    st.info("Tidak ditemukan target yang cocok. Coba turunkan Minimal CA atau naikkan Budget.")
                else:
                    df_buy_targets = df_buy_targets.copy()
                    df_buy_targets["harga"] = df_buy_targets["market_value"].apply(_format_money)
                    df_buy_targets["gaji"] = df_buy_targets["wage_pw"].apply(_format_money)
                    st.dataframe(
                        df_buy_targets[["name", "club", "position", "age", "ca", "pa", "harga", "gaji", "contract_expires"]],
                        width="stretch",
                        hide_index=True,
                        column_config={
                            "name": st.column_config.TextColumn("Pemain"),
                            "club": st.column_config.TextColumn("Klub Asal"),
                            "position": st.column_config.TextColumn("Posisi"),
                            "age": st.column_config.NumberColumn("Usia", format="%d"),
                            "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                            "pa": st.column_config.ProgressColumn("PA", min_value=0, max_value=200, format="%d"),
                            "harga": st.column_config.TextColumn("Est. Nilai"),
                            "gaji": st.column_config.TextColumn("Gaji/mgg"),
                            "contract_expires": st.column_config.TextColumn("Kontrak"),
                        },
                    )
        else:
            st.info(
                "Masukkan **path lokal file `.fm`** di sidebar untuk mengaktifkan pencarian target pemain nyata "
                "dari seluruh klub di save FM27 kamu."
            )

    with sub_loan_in:
        if loan_in_needs:
            st.subheader("Lini yang Cocok Ditambal via Pinjaman (Loan In)")
            st.dataframe(
                pd.DataFrame(loan_in_needs)[["lini", "stok", "ideal", "target_ca", "alasan"]],
                width="stretch",
                hide_index=True,
                column_config={
                    "lini": st.column_config.TextColumn("Lini"),
                    "stok": st.column_config.NumberColumn("Stok Saat Ini", format="%d"),
                    "ideal": st.column_config.NumberColumn("Minimal Ideal", format="%d"),
                    "target_ca": st.column_config.ProgressColumn("Target CA", min_value=0, max_value=200, format="%d"),
                    "alasan": st.column_config.TextColumn("Alasan"),
                },
            )
        else:
            st.success("Semua lini sudah memenuhi jumlah minimal — pinjam masuk bersifat opsional untuk pelapis sementara.")

        st.divider()
        st.subheader("Cari Kandidat Pinjam Masuk dari Save FM27")
        if active_save_path:
            default_loan_pos = loan_in_needs[0]["pos_group"] if loan_in_needs else "DF"
            lf1, lf2, lf3 = st.columns(3)
            with lf1:
                loan_pos = st.selectbox(
                    "Lini yang Dicari",
                    ["GK", "DF", "MF", "FW"],
                    index=["GK", "DF", "MF", "FW"].index(default_loan_pos),
                    key="loan_scan_pos",
                )
            with lf2:
                loan_min_ca = st.slider(
                    "Minimal CA",
                    min_value=80,
                    max_value=180,
                    value=int(min(170, max(95, round(avg_ca - 10)))),
                    key="loan_scan_ca",
                )
            with lf3:
                loan_max_age = st.slider("Usia Maksimal", min_value=18, max_value=30, value=23, key="loan_scan_age")

            if st.button("Scan Kandidat Pinjam Masuk", key="btn_scan_loan"):
                with st.spinner("Mencari kandidat pinjam masuk di database save FM27..."):
                    df_loan_targets = scan_market_targets_from_fmsave(
                        active_save_path, active_club_uid, loan_pos, loan_min_ca, loan_max_age, 0.0, mode="loan_in"
                    )
                if df_loan_targets.empty:
                    st.info("Tidak ditemukan kandidat pinjam masuk dengan filter tersebut.")
                else:
                    df_loan_targets = df_loan_targets.copy()
                    df_loan_targets["gaji"] = df_loan_targets["wage_pw"].apply(_format_money)
                    st.dataframe(
                        df_loan_targets[["name", "club", "position", "age", "ca", "pa", "headroom", "gaji"]],
                        width="stretch",
                        hide_index=True,
                        column_config={
                            "name": st.column_config.TextColumn("Pemain"),
                            "club": st.column_config.TextColumn("Klub Asal"),
                            "position": st.column_config.TextColumn("Posisi"),
                            "age": st.column_config.NumberColumn("Usia", format="%d"),
                            "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                            "pa": st.column_config.ProgressColumn("PA", min_value=0, max_value=200, format="%d"),
                            "headroom": st.column_config.NumberColumn("Ruang Tumbuh", format="+%d"),
                            "gaji": st.column_config.TextColumn("Gaji/mgg"),
                        },
                    )
        else:
            st.info(
                "Masukkan **path lokal file `.fm`** di sidebar untuk mencari kandidat pemain pinjaman nyata dari save FM27 kamu."
            )

    with sub_loan_out:
        st.subheader("Pemain Muda Disarankan Dipinjamkan (Loan Out)")
        if loan_out_df.empty:
            st.info("Tidak ada pemain muda yang mendesak untuk dipinjamkan pada filter skuad saat ini.")
        else:
            st.dataframe(
                loan_out_df,
                width="stretch",
                hide_index=True,
                column_config={
                    "name": st.column_config.TextColumn("Pemain"),
                    "position": st.column_config.TextColumn("Posisi"),
                    "age": st.column_config.NumberColumn("Usia", format="%d"),
                    "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                    "pa": st.column_config.ProgressColumn("PA", min_value=0, max_value=200, format="%d"),
                    "headroom": st.column_config.NumberColumn("Potensi Naik", format="+%d"),
                    "alasan": st.column_config.TextColumn("Alasan Rekomendasi"),
                },
            )

    with sub_sell:
        st.subheader("Kandidat Pemain untuk Dijual / Dilepas")
        if sell_df.empty:
            st.success("Tidak ada pemain yang terdeteksi sebagai kandidat jual mendesak — komposisi gaji & kualitas skuad seimbang.")
        else:
            sell_view = sell_df.copy()
            sell_view["nilai_pasar"] = sell_view["market_value"].apply(_format_money)
            sell_view["gaji_mgg"] = sell_view["wage_pw"].apply(_format_money)
            st.dataframe(
                sell_view[["prioritas", "name", "position", "age", "ca", "pa", "nilai_pasar", "gaji_mgg", "contract_expires", "alasan"]],
                width="stretch",
                hide_index=True,
                column_config={
                    "prioritas": st.column_config.TextColumn("Prioritas"),
                    "name": st.column_config.TextColumn("Pemain"),
                    "position": st.column_config.TextColumn("Posisi"),
                    "age": st.column_config.NumberColumn("Usia", format="%d"),
                    "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                    "pa": st.column_config.ProgressColumn("PA", min_value=0, max_value=200, format="%d"),
                    "nilai_pasar": st.column_config.TextColumn("Est. Nilai"),
                    "gaji_mgg": st.column_config.TextColumn("Gaji/mgg"),
                    "contract_expires": st.column_config.TextColumn("Kontrak"),
                    "alasan": st.column_config.TextColumn("Alasan Rekomendasi"),
                },
            )

# ------------------------------------------------------------------------------
# TAB 5: WONDERKID & GAJI
# ------------------------------------------------------------------------------
with tab_contracts:
    cw1, cw2 = st.columns(2)

    with cw1:
        st.subheader("Wonderkid & Potensi Berkembang (Usia <= 21)")
        wonderkids = df_filtered[df_filtered["age"] <= 21].sort_values(["pa", "headroom"], ascending=False).copy()
        if wonderkids.empty:
            st.info("Tidak ada pemain berusia <= 21 tahun pada filter saat ini.")
        else:
            wonderkids["potensi"] = wonderkids["pa"].apply(_wonderkid_badge)
            st.dataframe(
                wonderkids[["name", "position", "age", "potensi", "ca", "pa", "headroom"]],
                width="stretch",
                hide_index=True,
                column_config={
                    "name": st.column_config.TextColumn("Pemain"),
                    "position": st.column_config.TextColumn("Posisi"),
                    "age": st.column_config.NumberColumn("Usia", format="%d"),
                    "potensi": st.column_config.TextColumn("Potensi"),
                    "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                    "pa": st.column_config.ProgressColumn("PA", min_value=0, max_value=200, format="%d"),
                    "headroom": st.column_config.NumberColumn("Ruang Tumbuh", format="+%d"),
                },
            )

    with cw2:
        st.subheader("Top 10 Beban Gaji Mingguan")
        wage_df = df_filtered.sort_values("wage_pw", ascending=False)[
            ["name", "position", "pos_group", "age", "ca", "wage_pw", "contract_expires"]
        ].head(10).copy()
        wage_df["gaji_label"] = wage_df["wage_pw"].apply(_format_money)

        fig_wage = px.bar(
            wage_df.sort_values("wage_pw", ascending=True),
            x="wage_pw",
            y="name",
            orientation="h",
            color="pos_group",
            color_discrete_map=POS_COLORS,
            text="gaji_label",
            hover_data={"position": True, "ca": True, "contract_expires": True, "wage_pw": False},
            labels={"wage_pw": "Gaji / Minggu", "name": "", "pos_group": "Lini"},
        )
        fig_wage.update_traces(textposition="outside", textfont=dict(color="#f8fafc", size=11))
        st.plotly_chart(_style_plotly(fig_wage, height=400), width="stretch", config=PLOTLY_CONFIG)

        with st.expander("Lihat detail kontrak & gaji"):
            st.dataframe(
                wage_df[["name", "position", "ca", "gaji_label", "contract_expires"]],
                width="stretch",
                hide_index=True,
                column_config={
                    "name": st.column_config.TextColumn("Pemain"),
                    "position": st.column_config.TextColumn("Posisi"),
                    "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                    "gaji_label": st.column_config.TextColumn("Gaji / Minggu"),
                    "contract_expires": st.column_config.TextColumn("Akhir Kontrak"),
                },
            )

# ------------------------------------------------------------------------------
# TAB 5: PROFIL PEMAIN (RINGKAS & VISUAL) + DOWNLOAD
# ------------------------------------------------------------------------------
with tab_table:
    t_col1, t_col2, t_col3 = st.columns([2, 1.3, 1.3])
    with t_col1:
        search_q = st.text_input("Cari nama pemain atau posisi", placeholder="Contoh: Palmer, GK, ST...")
    with t_col2:
        sort_by = st.selectbox(
            "Urutkan",
            options=["Posisi (GK → ST)", "CA Tertinggi", "PA Tertinggi", "Usia Termuda", "Gaji Tertinggi"],
            index=0,
        )
    with t_col3:
        st.write("")
        show_raw_attrs = st.checkbox("Tampilkan semua atribut mentah (46 kolom)", value=False)

    table_df = df_filtered.copy()
    if search_q.strip():
        q = search_q.strip().lower()
        table_df = table_df[
            table_df["name"].str.lower().str.contains(q, na=False)
            | table_df["position"].str.lower().str.contains(q, na=False)
        ]

    if sort_by == "Posisi (GK → ST)":
        table_df["_pos_rank"] = table_df["position"].apply(_position_sort_key)
        table_df = table_df.sort_values(["_pos_rank", "ca"], ascending=[True, False]).drop(columns=["_pos_rank"])
    elif sort_by == "CA Tertinggi":
        table_df = table_df.sort_values("ca", ascending=False)
    elif sort_by == "PA Tertinggi":
        table_df = table_df.sort_values("pa", ascending=False)
    elif sort_by == "Usia Termuda":
        table_df = table_df.sort_values(["age", "pa"], ascending=[True, False])
    elif sort_by == "Gaji Tertinggi":
        table_df = table_df.sort_values("wage_pw", ascending=False)

    if show_raw_attrs:
        st.dataframe(table_df, width="stretch", hide_index=True)
    else:
        table_df["gaji_mgg"] = table_df["wage_pw"].apply(_format_money)
        summary_cols = [
            "name", "position", "tier", "age", "ca", "pa",
            "teknis", "mental", "fisik", "gaji_mgg", "contract_expires",
        ]
        st.dataframe(
            table_df[summary_cols],
            width="stretch",
            hide_index=True,
            column_config={
                "name": st.column_config.TextColumn("Pemain"),
                "position": st.column_config.TextColumn("Posisi"),
                "tier": st.column_config.TextColumn("Level"),
                "age": st.column_config.NumberColumn("Usia", format="%d"),
                "ca": st.column_config.ProgressColumn("CA", min_value=0, max_value=200, format="%d"),
                "pa": st.column_config.ProgressColumn("PA", min_value=0, max_value=200, format="%d"),
                "teknis": st.column_config.ProgressColumn("Teknis", min_value=0, max_value=20, format="%.1f"),
                "mental": st.column_config.ProgressColumn("Mental", min_value=0, max_value=20, format="%.1f"),
                "fisik": st.column_config.ProgressColumn("Fisik", min_value=0, max_value=20, format="%.1f"),
                "gaji_mgg": st.column_config.TextColumn("Gaji/mgg"),
                "contract_expires": st.column_config.TextColumn("Kontrak"),
            },
        )

    csv_bytes = table_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Download Hasil Analisis (CSV)",
        data=csv_bytes,
        file_name="fm27_squad_analysis.csv",
        mime="text/csv",
    )