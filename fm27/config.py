"""Konfigurasi tema, palet warna, profil role/formasi, dan helper format."""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

APP_CSS = """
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
"""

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
