"""
tests/test_stability.py
========================
IntactStability, IMOCriteria ve DamageStability testleri.
"""

import pytest
import numpy as np
from shipstab.core.hull import Hull
from shipstab.core.hydrostatics import Hydrostatics
from shipstab.vessel import Vessel
from shipstab.stability.intact import IntactStability
from shipstab.stability.criteria import IMOCriteria
from shipstab.stability.damage import (
    DamageStability, DamageCase, CompartmentGeometry
)


# ------------------------------------------------------------------
# Ortak Fixture: Gerçekçi bir gemi
# ------------------------------------------------------------------

def make_realistic_hull():
    """
    Yaklaşık 100m, geniş karınlı bir kargo gemisi.
    Simetrik, 5 istasyon, 6 su hattı.
    """
    offsets = {
        0.0:   {0.0: 0.0, 1.5: 1.8, 3.0: 3.2, 5.0: 4.5, 7.0: 5.2, 9.0: 5.5},
        25.0:  {0.0: 0.8, 1.5: 4.2, 3.0: 6.0, 5.0: 7.0, 7.0: 7.5, 9.0: 7.8},
        50.0:  {0.0: 1.0, 1.5: 4.8, 3.0: 6.8, 5.0: 7.8, 7.0: 8.1, 9.0: 8.2},
        75.0:  {0.0: 0.8, 1.5: 4.2, 3.0: 6.0, 5.0: 7.0, 7.0: 7.5, 9.0: 7.8},
        100.0: {0.0: 0.0, 1.5: 1.8, 3.0: 3.2, 5.0: 4.5, 7.0: 5.2, 9.0: 5.5},
    }
    return Hull(offsets, LBP=100.0)


@pytest.fixture(scope="module")
def vessel():
    hull = make_realistic_hull()
    v = Vessel("Test Vessel", hull)
    v.prepare_hydrostatics(draft_min=1.0, draft_max=8.5, step=0.5)
    v.set_draft(5.5)
    v.set_KG(6.2, FSC=0.12)
    v.set_LCG(50.0)
    return v


@pytest.fixture(scope="module")
def intact_st(vessel):
    return IntactStability(vessel)


# ------------------------------------------------------------------
# IntactStability Testleri
# ------------------------------------------------------------------

class TestIntactStability:

    def test_GM_positive(self, vessel):
        """GM pozitif olmalı (iyi yüklenmiş gemi)."""
        assert vessel.GM > 0.15, f"GM={vessel.GM:.4f} < 0.15m (minimum IMO)"

    def test_GZ_zero_at_zero_heel(self, intact_st):
        """0° yatma açısında GZ = 0 olmalı."""
        gz = intact_st.GZ_at_angle(0.0)
        assert abs(gz) < 1e-6, f"GZ(0°) = {gz:.6f}, sıfır olmalı"

    def test_GZ_positive_small_angles(self, intact_st):
        """Küçük açılarda GZ pozitif olmalı."""
        for angle in [5, 10, 15, 20]:
            gz = intact_st.GZ_at_angle(angle)
            assert gz > 0, f"GZ({angle}°) = {gz:.4f} < 0"

    def test_GZ_negative_large_angles(self, intact_st):
        """AVS ötesinde GZ negatif olmalı."""
        avs = intact_st.angle_of_vanishing_stability()
        if avs < 89.0:
            gz = intact_st.GZ_at_angle(min(avs + 5.0, 89.0))
            assert gz <= 0, f"AVS({avs:.1f}°) sonrasında GZ>0: {gz:.4f}"
        else:
            # GM çok yüksekse AVS 90°'ye yakın, 89.9°'de 0 döner
            gz = intact_st.GZ_at_angle(89.9)
            assert gz == 0.0, f"89.9°'de GZ={gz}"

    def test_GZ_curve_length(self, intact_st):
        """GZ eğrisi 19 nokta içermeli (0'dan 90'a 5'er derece)."""
        angles, gz = intact_st.GZ_curve()
        assert len(angles) == len(gz) == 19

    def test_dynamic_area_positive(self, intact_st):
        """0→30° dinamik alan pozitif olmalı."""
        area = intact_st.dynamic_stability_area(0, 30)
        assert area > 0, f"e(0→30°) = {area:.5f}"

    def test_area_monotone(self, intact_st):
        """e(0→40°) ≥ e(0→30°) olmalı."""
        e30 = intact_st.dynamic_stability_area(0, 30)
        e40 = intact_st.dynamic_stability_area(0, 40)
        assert e40 >= e30, "e(0→40°) < e(0→30°): tutarsız"

    def test_angle_of_maximum_GZ(self, intact_st):
        """GZmax açısı 0° ile 90° arasında olmalı."""
        angle, gz_max = intact_st.angle_of_maximum_GZ()
        assert 0 < angle < 90
        assert gz_max > 0

    def test_vanishing_stability_angle(self, intact_st):
        """AVS 0° ile 90° arasında olmalı."""
        avs = intact_st.angle_of_vanishing_stability()
        assert 0 < avs <= 90

    def test_summary_keys(self, intact_st):
        """Özet dict beklenen anahtarları içermeli."""
        s = intact_st.summary()
        required = [
            "GM", "GZ_max", "angle_GZ_max_deg",
            "angle_vanishing_deg", "e_0_30", "e_0_40", "e_30_40"
        ]
        for k in required:
            assert k in s, f"'{k}' özette yok"

    def test_FSC_effect(self):
        """Serbest yüzey düzeltmesi GM'yi düşürmeli."""
        hull = make_realistic_hull()
        v_no_fsc = Vessel("NoFSC", hull)
        v_no_fsc.prepare_hydrostatics(draft_min=1.0, draft_max=8.5, step=0.5)
        v_no_fsc.set_draft(5.5)
        v_no_fsc.set_KG(6.2, FSC=0.0)

        v_fsc = Vessel("WithFSC", hull)
        v_fsc.prepare_hydrostatics(draft_min=1.0, draft_max=8.5, step=0.5)
        v_fsc.set_draft(5.5)
        v_fsc.set_KG(6.2, FSC=0.25)

        gm_no_fsc = IntactStability(v_no_fsc).GM
        gm_fsc    = IntactStability(v_fsc).GM

        assert gm_fsc < gm_no_fsc, "FSC GM'yi düşürmeli"


# ------------------------------------------------------------------
# IMOCriteria Testleri
# ------------------------------------------------------------------

class TestIMOCriteria:

    def test_criteria_report_has_six_items(self, intact_st):
        """Temel kriter raporu 6 madde içermeli."""
        crit   = IMOCriteria(intact_st)
        report = crit.check_all()
        assert len(report.results) == 6

    def test_report_has_all_passed_flag(self, intact_st):
        """Raporda all_passed alanı olmalı."""
        crit   = IMOCriteria(intact_st)
        report = crit.check_all()
        assert hasattr(report, "all_passed")

    def test_to_dict_returns_dict(self, intact_st):
        """to_dict() dict döndürmeli."""
        crit   = IMOCriteria(intact_st)
        report = crit.check_all()
        d = report.to_dict()
        assert isinstance(d, dict)
        assert "GM0" in d

    def test_bad_ship_fails_criteria(self):
        """Kötü yüklenmiş gemi kriterleri geçememeli."""
        hull = make_realistic_hull()
        v = Vessel("BadShip", hull)
        v.prepare_hydrostatics(draft_min=1.0, draft_max=8.5, step=0.5)
        v.set_draft(5.5)
        v.set_KG(9.5, FSC=0.0)   # Çok yüksek KG

        st     = IntactStability(v)
        crit   = IMOCriteria(st)
        report = crit.check_all()

        assert not report.all_passed, (
            "Yüksek KG ile tüm kriterler geçilemez"
        )


# ------------------------------------------------------------------
# DamageStability Testleri
# ------------------------------------------------------------------

class TestDamageStability:

    @pytest.fixture
    def ds(self, vessel):
        ds = DamageStability(vessel)
        ds.add_compartment(CompartmentGeometry(
            name="HOLD_2",
            x_aft=30.0, x_fwd=55.0,
            y_port=5.0, y_stbd=5.0,
            z_bottom=1.0, z_top=7.0,
        ))
        ds.add_compartment(CompartmentGeometry(
            name="DB_PORT",
            x_aft=10.0, x_fwd=25.0,
            y_port=4.0, y_stbd=0.0,
            z_bottom=0.0, z_top=1.5,
        ))
        return ds

    def test_added_weight_returns_dict(self, ds):
        """Analiz sonucu dict döndürmeli."""
        case   = DamageCase("HOLD_2_FLOOD", ["HOLD_2"], permeability=0.60)
        result = ds.analyse_added_weight(case)
        assert isinstance(result, dict)

    def test_added_weight_keys(self, ds):
        """Sonuçta temel anahtarlar olmalı."""
        case   = DamageCase("HOLD_2_FLOOD", ["HOLD_2"], permeability=0.60)
        result = ds.analyse(case)
        for key in ["new_displacement", "new_draft", "new_KG", "new_GM"]:
            assert key in result, f"'{key}' sonuçta yok"

    def test_flooding_increases_displacement(self, ds, vessel):
        """Bölme su alınca deplasman artmalı."""
        case   = DamageCase("HOLD_2_FLOOD", ["HOLD_2"], permeability=0.60)
        result = ds.analyse(case)
        assert result["new_displacement"] > vessel.displacement

    def test_lost_buoyancy_returns_dict(self, ds):
        """Lost buoyancy yöntemi dict döndürmeli."""
        case   = DamageCase("DB_PORT_FLOOD", ["DB_PORT"],
                             permeability=0.95, method="lost_buoyancy")
        result = ds.analyse(case)
        assert isinstance(result, dict)
        assert "new_GM" in result

    def test_missing_compartment_raises(self, ds):
        """Tanımlanmamış bölme KeyError vermeli."""
        case = DamageCase("MISSING", ["NONEXISTENT"])
        with pytest.raises(KeyError):
            ds.analyse(case)

    def test_invalid_permeability(self):
        """Geçersiz geçirgenlik ValueError vermeli."""
        with pytest.raises(ValueError):
            DamageCase("X", ["Y"], permeability=1.5)
