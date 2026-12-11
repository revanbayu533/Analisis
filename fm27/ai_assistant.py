"""Integrasi Chat AI Taktik (Gemini API + fallback lokal) dan penyimpanan riwayat JSON."""

from __future__ import annotations

import json
import os
from typing import Any

import pandas as pd
import requests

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

AI_CHAT_HISTORY_FILE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "ai_chat_history.json",
)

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
