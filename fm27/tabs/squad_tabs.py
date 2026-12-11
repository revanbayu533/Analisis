"""Tab analisis skuad: Peta Skuad, Kedalaman, Role Fit & Radar, Wonderkid & Gaji, Profil Pemain."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from fm27.analytics import compute_role_fit
from fm27.charts import _style_plotly
from fm27.config import (
    AGE_COLORS,
    PLOTLY_CONFIG,
    POS_COLORS,
    ROLE_PROFILES,
    _format_money,
    _position_matches_role,
    _position_sort_key,
    _wonderkid_badge,
)


def render_overview_tab(df_filtered: pd.DataFrame, avg_ca: float) -> None:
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


def render_depth_tab(df_filtered: pd.DataFrame) -> None:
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


def render_roles_tab(df_filtered: pd.DataFrame) -> None:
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


def render_contracts_tab(df_filtered: pd.DataFrame) -> None:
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


def render_table_tab(df_filtered: pd.DataFrame) -> None:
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
