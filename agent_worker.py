"""Role-agent prompts for text deliverables; external media tools are separate dependencies."""
from agent_orchestrator import ROLE_LABELS


def build_role_worker_prompt(role_key, episode_title, instruction, prior_outputs=None):
    if role_key not in ROLE_LABELS:
        raise ValueError("Divisi tidak dikenal.")
    prior_outputs = prior_outputs or []
    context = "\n\n".join(
        f"[{item['role_key']}]\n{item['result']}" for item in prior_outputs
    ) or "Belum ada hasil divisi sebelumnya."
    return f"""Kamu bertugas sebagai {ROLE_LABELS[role_key]} dalam studio produksi video pendek berbahasa Indonesia.
Buat SATU dokumen kerja tertulis yang dapat ditinjau Owner berdasarkan instruksi di bawah. Ini adalah hasil teks/perencanaan saja. Jangan mengklaim telah membuat, merender, mengedit, merekam, atau menyimpan file media/3D/voice jika alat tersebut tidak benar-benar tersedia. Jika pekerjaan membutuhkan aplikasi/aset eksternal, tulis langkah dan dependensinya secara jelas.

Episode: {episode_title}
Instruksi divisi:
{instruction}

Hasil divisi lain yang sudah tersedia:
{context}

Aturan:
- Gunakan Bahasa Indonesia.
- Buat hasil konkret, terstruktur, dan dapat diperiksa.
- Jaga kesinambungan cerita dan karakter.
- Gunakan hanya aset musik, gambar, suara, dan materi yang memiliki izin.
- Jangan meniru suara atau rupa orang nyata.
- Jika kamu adalah QC Inspector, periksa hasil sebelumnya, sebutkan temuan dan status LULUS / PERLU REVISI. Jangan menyatakan QC lulus jika belum ada bukti yang cukup.
- Akhiri dengan bagian "Dependensi / pekerjaan manual".
- Maksimal 1200 kata."""


def validate_role_result(text):
    result = (text or "").strip()
    if len(result) < 40:
        raise ValueError("Hasil divisi terlalu pendek untuk disimpan.")
    if len(result) > 8000:
        result = result[:8000]
    return result
