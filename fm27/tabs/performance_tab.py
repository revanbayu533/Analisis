"""Tab Performa & Hidden Attributes."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from fm27.charts import _style_plotly
from fm27.config import PLOTLY_CONFIG, POS_COLORS, _hidden_profile_badge
from fm27.data_loader import build_demo_season_stats


def render_performance_tab(
    df_filtered: pd.DataFrame,
    active_save_path: str | None,
    input_mode: str,
    save_bundle: dict[str, Any],
) -> None:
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
