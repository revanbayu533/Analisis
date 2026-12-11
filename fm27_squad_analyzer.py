"""
FM 27 Squad Analyzer (berbasis fmsave)
=====================================
Aplikasi dashboard interaktif untuk menganalisis skuad Football Manager 27
menggunakan library `fmsave` (baca file `.fm` langsung) atau file CSV hasil
export dari `fmsave`.

Cara menjalankan di komputer lokal:
1. Pastikan Python 3.12+ terpasang.
2. Install dependensi:
   pip install -r requirements.txt
3. Jalankan aplikasi:
   streamlit run fm27_squad_analyzer.py
"""

from __future__ import annotations

import os
import tempfile
from typing import Any

import pandas as pd
import streamlit as st

from fm27.config import (
    APP_CSS,
    MENTAL_ATTRS,
    PHYS_ATTRS,
    POS_GROUP_ORDER,
    TECH_ATTRS,
    _compute_pillar_score,
    _format_money,
    _tier_badge,
)
from fm27.data_loader import (
    FMSAVE_AVAILABLE,
    _detect_default_fm_dir,
    _load_save_bundle_cached,
    build_demo_squad,
    normalize_csv_dataframe,
)
from fm27.tabs.match_tab import render_match_tab
from fm27.tabs.performance_tab import render_performance_tab
from fm27.tabs.squad_tabs import (
    render_contracts_tab,
    render_depth_tab,
    render_overview_tab,
    render_roles_tab,
    render_table_tab,
)
from fm27.tabs.tactics_tab import render_tactics_tab
from fm27.tabs.transfer_tab import render_transfer_tab

# ==============================================================================
# KONFIGURASI HALAMAN & TEMA
# ==============================================================================
st.set_page_config(
    page_title="FM27 Squad Analyzer",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="auto",
)
st.markdown(APP_CSS, unsafe_allow_html=True)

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


save_bundle: dict[str, Any] = {}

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

with tab_overview:
    render_overview_tab(df_filtered, avg_ca)

with tab_depth:
    render_depth_tab(df_filtered)

with tab_roles:
    render_roles_tab(df_filtered)

with tab_tactics:
    render_tactics_tab(df_filtered, df_squad, active_save_path, save_bundle)

with tab_perf:
    render_performance_tab(df_filtered, active_save_path, input_mode, save_bundle)

with tab_match:
    render_match_tab(
        df_filtered,
        club_label,
        active_save_path,
        active_club_uid,
        avg_ca,
        save_bundle,
        gemini_api_key,
    )

with tab_transfer:
    render_transfer_tab(df_filtered, active_save_path, active_club_uid, avg_ca)

with tab_contracts:
    render_contracts_tab(df_filtered)

with tab_table:
    render_table_tab(df_filtered)
