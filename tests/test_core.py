"""
tests/test_core.py
==================
Hull ve Hydrostatics birim testleri.
"""

import pytest
import numpy as np
from shipstab.core.hull import Hull
from shipstab.core.hydrostatics import Hydrostatics


# ------------------------------------------------------------------
# Basit dikdörtgen prizma tekne (analitik çözüm mümkün)
# ------------------------------------------------------------------
# L=100m, B=16m (yarı 8m), D=10m
# Düz keel, düz bordalar — tüm WL'de aynı form
def make_box_hull(L=100.0, half_B=8.0, D=10.0):
    """
    Dikdörtgen prizma tekne.
    Analitik değerler:
        Aw(T)      = L * 2*half_B = 100 * 16 = 1600 m²
        V(T)       = L * 2*half_B * T = 1600 * T  m³
        KB(T)      = T / 2
        I_L(T)     = L * (2*half_B)³ / 12 = 100 * 4096 / 12 = 34133.33 m⁴
        BM(T)      = I_L / V = 34133.33 / (1600*T)
    """
    stations = [0.0, L / 4, L / 2, 3 * L / 4, L]
    waterlines = [0.0, D / 4, D / 2, 3 * D / 4, D]

    offsets = {}
    for st in stations:
        offsets[st] = {wl: half_B for wl in waterlines}

    return Hull(offsets, LBP=L)


@pytest.fixture
def box_hull():
    return make_box_hull()


@pytest.fixture
def box_hydro(box_hull):
    h = Hydrostatics(box_hull)
    h.generate_table(draft_min=1.0, draft_max=8.0, step=1.0)
    return h


# ------------------------------------------------------------------
# Hull Testleri
# ------------------------------------------------------------------

class TestHull:

    def test_waterplane_area(self, box_hull):
        """Dikdörtgen teknede Aw = L * B."""
        L, B = 100.0, 16.0
        Aw = box_hull.waterplane_area(draft=5.0)
        assert abs(Aw - L * B) < 50.0, f"Aw={Aw:.2f}, beklenen≈{L*B}"

    def test_volume_of_displacement(self, box_hull):
        """Dikdörtgen teknede V = L * B * T."""
        L, B, T = 100.0, 16.0, 4.0
        V = box_hull.volume_of_displacement(T)
        expected = L * B * T
        assert abs(V - expected) / expected < 0.05, (
            f"V={V:.2f}, beklenen≈{expected:.2f}"
        )

    def test_KB(self, box_hull):
        """Dikdörtgen teknede KB = T/2."""
        T = 5.0
        KB = box_hull.KB(T)
        assert abs(KB - T / 2) < 0.3, f"KB={KB:.4f}, beklenen≈{T/2:.4f}"

    def test_LCB_symmetric(self, box_hull):
        """Simetrik teknede LCB = L/2."""
        LCB = box_hull.LCB(draft=5.0)
        L = box_hull.LBP
        assert abs(LCB - L / 2) < 2.0, f"LCB={LCB:.3f}, beklenen≈{L/2:.3f}"

    def test_Cb_box(self, box_hull):
        """Dikdörtgen prizma: Cb ≈ 1."""
        Cb = box_hull.Cb(draft=5.0)
        assert 0.92 <= Cb <= 1.01, f"Cb={Cb:.4f}, dikdörtgen için ~1.0 beklenir"

    def test_repr(self, box_hull):
        r = repr(box_hull)
        assert "Hull" in r
        assert "LBP" in r

    def test_invalid_offsets(self):
        with pytest.raises(ValueError):
            Hull({})


# ------------------------------------------------------------------
# Hydrostatics Testleri
# ------------------------------------------------------------------

class TestHydrostatics:

    def test_table_keys(self, box_hydro):
        """Tablo doğru draft değerlerini içermeli."""
        expected_drafts = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0]
        for d in expected_drafts:
            assert d in box_hydro._table, f"Draft {d} tabloda yok"

    def test_displacement_increases_with_draft(self, box_hydro):
        """Deplasman draft arttıkça artmalı."""
        d1 = box_hydro.displacement(3.0)
        d2 = box_hydro.displacement(5.0)
        assert d2 > d1, "Deplasman draft ile artmalı"

    def test_KM_positive(self, box_hydro):
        """KM her zaman pozitif olmalı."""
        for d in [2.0, 4.0, 6.0]:
            KM = box_hydro.KM(d)
            assert KM > 0, f"KM={KM:.4f} @ draft={d}m"

    def test_TPC_positive(self, box_hydro):
        """TPC pozitif olmalı."""
        TPC = box_hydro.TPC(5.0)
        assert TPC > 0

    def test_draft_from_displacement_roundtrip(self, box_hydro):
        """Deplasmandan draft hesabı tutarlı olmalı."""
        original_draft = 4.0
        disp = box_hydro.displacement(original_draft)
        recovered_draft = box_hydro.draft_from_displacement(disp)
        assert abs(recovered_draft - original_draft) < 0.05, (
            f"Geri alınan draft={recovered_draft:.4f}, beklenen={original_draft}"
        )

    def test_at_draft_keys(self, box_hydro):
        """at_draft() tüm anahtar alanları içermeli."""
        result = box_hydro.at_draft(5.0)
        required_keys = [
            "draft", "Displacement", "Volume", "KB", "BM",
            "KM", "TPC", "MTC", "LCB", "LCF", "Cb", "Cw"
        ]
        for key in required_keys:
            assert key in result, f"'{key}' sonuçta yok"

    def test_invalid_draft(self, box_hydro):
        """Sıfır veya negatif draft hata vermeli."""
        with pytest.raises(ValueError):
            box_hydro.at_draft(0.0)
        with pytest.raises(ValueError):
            box_hydro.at_draft(-1.0)

    def test_interpolate_unknown_param(self, box_hydro):
        """Bilinmeyen parametre KeyError vermeli."""
        with pytest.raises(KeyError):
            box_hydro.interpolate("XYZ_UNKNOWN", 5.0)
