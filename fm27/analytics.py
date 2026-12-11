"""Mesin analitik: Role Fit, Best XI, gaya main, duel formasi, transfer, & evaluasi tim."""

from __future__ import annotations

from typing import Any

import pandas as pd

from fm27.config import (
    FORMATION_TACTICAL_EDGE,
    FORMATIONS,
    ROLE_PROFILES,
    TACTICAL_STYLES,
)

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
