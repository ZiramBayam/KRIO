"""Visual and temperature comparison shared by compliance reports."""

from math import isfinite

visual_bad_min_remaining_pct = 75
visual_good_max_remaining_pct = 40


def discrepancy_note(
    freshness_class: str | None, low_confidence: bool | None, remaining_pct: float | None,
) -> str | None:
    if not freshness_class:
        return None
    if low_confidence:
        return "Hasil visual berkeyakinan rendah, belum dibandingkan dengan estimasi suhu."
    if remaining_pct is None or not isfinite(remaining_pct):
        return None
    freshness = freshness_class.lower()
    if freshness == "tidak_segar" and remaining_pct >= visual_bad_min_remaining_pct:
        return (
            "Hasil visual tidak sejalan dengan estimasi suhu. Suhu tampak terjaga, tetapi foto "
            "menunjukkan ikan kurang segar. Kedua angka ditampilkan apa adanya, jadi periksa ikan secara langsung."
        )
    if freshness in ("segar", "sangat_segar") and remaining_pct < visual_good_max_remaining_pct:
        return (
            "Estimasi suhu menunjukkan umur simpan tinggal sedikit, tetapi foto tampak segar. "
            "Kedua angka ditampilkan apa adanya, jadi periksa ikan secara langsung."
        )
    return None
