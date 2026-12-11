"""Komponen visualisasi Plotly (styling, lapangan taktik, duel 2 formasi)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from fm27.config import POS_COLORS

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
