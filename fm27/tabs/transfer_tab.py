"""Tab Rekomendasi Transfer: Beli, Pinjam Masuk, Pinjamkan Keluar, & Jual."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from fm27.analytics import analyze_transfer_recommendations
from fm27.config import _format_money
from fm27.data_loader import scan_market_targets_from_fmsave


def render_transfer_tab(
    df_filtered: pd.DataFrame,
    active_save_path: str | None,
    active_club_uid: int | None,
    avg_ca: float,
) -> None:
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
