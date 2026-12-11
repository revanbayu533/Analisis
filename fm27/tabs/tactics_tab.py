"""Tab Taktik & Best XI (Tim Inti, Tim Rotasi, & Taktik Aktif di Save FM27)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from fm27.analytics import evaluate_tactical_styles, select_best_xi
from fm27.charts import build_pitch_figure
from fm27.config import FORMATIONS, PLOTLY_CONFIG


def render_tactics_tab(
    df_filtered: pd.DataFrame,
    df_squad: pd.DataFrame,
    active_save_path: str | None,
    save_bundle: dict[str, Any],
) -> None:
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
            saved_tactics = save_bundle.get("saved_tactics", []) if save_bundle else []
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
