"""Tab Match & Lawan: Analisis Lawan, Duel 2 Formasi, Evaluasi Tim Kita, Klasemen & Jadwal."""

from __future__ import annotations

import os
from datetime import datetime
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from fm27.ai_assistant import (
    _ask_tactical_ai,
    _build_match_ai_context,
    _load_ai_chat_store,
    _save_ai_chat_store,
)
from fm27.analytics import (
    _pick_best_formation_for_df,
    diagnose_own_recent_matches,
    evaluate_formation_duel,
    select_best_xi,
)
from fm27.charts import _style_plotly, build_duel_pitch_figure
from fm27.config import FORMATIONS, PLOTLY_CONFIG
from fm27.data_loader import analyze_opponent_from_fmsave


def render_match_tab(
    df_filtered: pd.DataFrame,
    club_label: str,
    active_save_path: str | None,
    active_club_uid: int | None,
    avg_ca: float,
    save_bundle: dict[str, Any],
    gemini_api_key: str,
) -> None:
    if not active_save_path:
        st.info(
            "Fitur **Klasemen Liga, Jadwal Pertandingan, dan Analisis Lawan (Next Match)** membaca data langsung dari "
            "file `.fm` lokal kamu. Masukkan path folder/file `.fm` di sidebar untuk mengaktifkannya."
        )
    else:
        lf_data = save_bundle.get("lf_data") if save_bundle else {"league_name": "", "league_df": pd.DataFrame(), "upcoming_df": pd.DataFrame(), "recent_own_df": pd.DataFrame(), "club_map": {}}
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
                next_sig = f"{next_match['date']}_{next_match['opponent']}" if next_match is not None else "none"
                om1, om2 = st.columns([2, 3])
                with om1:
                    selected_opp_name = st.selectbox(
                        "Pilih Lawan untuk Dianalisis (Otomatis: Next Match)",
                        options=opp_names,
                        index=default_opp_idx,
                        key=f"opp_scout_select_{next_sig}",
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
                file_mtime = os.path.getmtime(active_save_path) if os.path.exists(active_save_path) else 0.0
                is_next_match_opp = next_match is not None and selected_opp_name == next_match["opponent"]
                opp_cache_key = f"loaded_opp_{active_save_path}_{opp_uid}_{file_mtime}"

                if not is_next_match_opp:
                    load_opp_btn = st.button(
                        f"Analisis Lawan: {selected_opp_name}",
                        key=f"btn_load_opp_{opp_uid}",
                        type="primary",
                    )
                    if load_opp_btn:
                        st.session_state[opp_cache_key] = True

                opp_report = None
                if is_next_match_opp or st.session_state.get(opp_cache_key):
                    with st.spinner(f"Menganalisis kekuatan & kelemahan {selected_opp_name}..."):
                        opp_report = analyze_opponent_from_fmsave(
                            active_save_path, opp_uid, float(avg_ca), own_line_ca_pairs, file_mtime=file_mtime
                        )
                else:
                    st.info(
                        f"Klik **Analisis Lawan: {selected_opp_name}** di atas untuk memuat laporan lawan, duel 2 formasi, dan Chat AI."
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
