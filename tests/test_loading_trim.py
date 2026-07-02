"""
tests/test_loading_trim.py
==========================
Tank, CargoItem, LoadCase ve TrimCalculator testleri.
"""

import pytest
from shipstab.loading.tank import Tank, TankType
from shipstab.loading.cargo import CargoItem, CargoType, ContainerStack
from shipstab.loading.loadcase import LoadCase, LightShipData
from shipstab.core.hull import Hull
from shipstab.vessel import Vessel
from shipstab.trim.trim import TrimCalculator


# ------------------------------------------------------------------
# Tank Testleri
# ------------------------------------------------------------------

class TestTank:

    def make_tank(self, fill=0.75, tank_type=TankType.BALLAST):
        return Tank(
            name="BW_DB_PORT",
            length=15.0, breadth=8.0, height=2.0,
            fill_ratio=fill,
            lcg=30.0, tcg=-4.0, vcg=1.0,
            tank_type=tank_type,
        )

    def test_total_volume(self):
        t = self.make_tank()
        assert abs(t.total_volume - 15 * 8 * 2) < 1e-6

    def test_current_volume(self):
        t = self.make_tank(fill=0.5)
        assert abs(t.current_volume - t.total_volume * 0.5) < 1e-6

    def test_mass(self):
        t = self.make_tank(fill=1.0)
        expected = t.total_volume * t.density
        assert abs(t.mass - expected) < 0.1

    def test_fsc_active_partial(self):
        """Kısmen dolu tankta FSC aktif olmalı."""
        t = self.make_tank(fill=0.65)
        assert t.is_fsc_active is True

    def test_fsc_inactive_full(self):
        """Tam dolu tankta FSC pasif olmalı."""
        t = self.make_tank(fill=1.0)
        assert t.is_fsc_active is False

    def test_fsc_inactive_empty(self):
        """Boş tankta FSC pasif olmalı."""
        t = self.make_tank(fill=0.0)
        assert t.is_fsc_active is False

    def test_fsc_inactive_void(self):
        """VOID tipinde FSC pasif olmalı."""
        t = self.make_tank(fill=0.5, tank_type=TankType.VOID)
        assert t.is_fsc_active is False

    def test_FSM_formula(self):
        """FSM = rho * l * b³ / 12 olmalı."""
        t = self.make_tank(fill=0.5)
        expected = t.density * (t.length * t.breadth ** 3 / 12)
        assert abs(t.free_surface_moment - expected) < 0.1

    def test_virtual_rise_of_G(self):
        """GG' = FSM / Delta olmalı."""
        t = self.make_tank(fill=0.5)
        Delta = 5000.0
        gg = t.virtual_rise_of_G(Delta)
        assert abs(gg - t.free_surface_moment / Delta) < 1e-8

    def test_fill_to(self):
        """fill_to() doluluk oranını değiştirmeli."""
        t = self.make_tank(fill=0.5)
        t.fill_to(0.80)
        assert abs(t.fill_ratio - 0.80) < 1e-6

    def test_fill_to_out_of_range(self):
        """Sınır dışı doluluk ValueError vermeli."""
        t = self.make_tank()
        with pytest.raises(ValueError):
            t.fill_to(1.5)
        with pytest.raises(ValueError):
            t.fill_to(-0.1)

    def test_invalid_fill_at_init(self):
        with pytest.raises(ValueError):
            Tank("X", 10, 5, 2, fill_ratio=1.2, lcg=0)

    def test_summary_keys(self):
        t = self.make_tank()
        s = t.summary()
        for k in ["name", "type", "fill_%", "mass_t", "FSM_tm"]:
            assert k in s

    def test_repr(self):
        t = self.make_tank()
        assert "Tank" in repr(t)


# ------------------------------------------------------------------
# CargoItem Testleri
# ------------------------------------------------------------------

class TestCargoItem:

    def test_mass_positive(self):
        c = CargoItem("Cargo A", mass=500.0, lcg=45.0, vcg=8.0)
        assert c.mass == 500.0

    def test_negative_mass_raises(self):
        with pytest.raises(ValueError):
            CargoItem("Bad", mass=-10.0, lcg=0, vcg=0)

    def test_moments(self):
        c = CargoItem("X", mass=200.0, lcg=60.0, tcg=2.0, vcg=9.0)
        assert abs(c.moment_vertical() - 200 * 9.0) < 1e-6
        assert abs(c.moment_transverse() - 200 * 2.0) < 1e-6
        assert abs(c.moment_longitudinal() - 200 * 60.0) < 1e-6

    def test_container_stack(self):
        cs = ContainerStack(
            name="BAY01_P", bay="01", row="P",
            teu_count=10, mass_per_teu=14.0,
            lcg=30.0, tcg=-4.5, vcg=12.0,
        )
        item = cs.to_cargo_item()
        assert abs(item.mass - 140.0) < 1e-6
        assert item.cargo_type == CargoType.CONTAINER


# ------------------------------------------------------------------
# LoadCase Testleri
# ------------------------------------------------------------------

class TestLoadCase:

    def make_loadcase(self):
        ls = LightShipData(
            displacement=3000.0,
            lcg=50.0, tcg=0.0, vcg=6.5,
        )
        lc = LoadCase("Test Case", ls)

        lc.add_tank(Tank(
            "FO_1", 10, 6, 1.5, fill_ratio=0.85,
            lcg=20.0, tcg=-3.0, vcg=0.75,
            tank_type=TankType.FUEL_OIL,
        ))
        lc.add_tank(Tank(
            "BW_1", 12, 8, 2.0, fill_ratio=1.0,
            lcg=35.0, tcg=+4.0, vcg=1.0,
            tank_type=TankType.BALLAST,
        ))
        lc.add_cargo(CargoItem(
            "Hold 1", mass=800.0, lcg=45.0, vcg=8.5,
        ))
        return lc

    def test_total_displacement_increases(self):
        """Kargo ve tank eklenince deplasman artmalı."""
        lc   = self.make_loadcase()
        calc = lc.calculate()
        assert calc["total_displacement"] > 3000.0

    def test_KG_between_zero_and_max(self):
        """KG mantıklı aralıkta olmalı."""
        lc   = self.make_loadcase()
        calc = lc.calculate()
        assert 0 < calc["KG_corrected"] < 20

    def test_FSC_positive(self):
        """FSC kısmen dolu tank varsa pozitif olmalı."""
        lc   = self.make_loadcase()
        calc = lc.calculate()
        assert calc["FSC"] > 0, "Kısmen dolu FO tankı FSC üretmeli"

    def test_full_tank_no_fsc(self):
        """Tam dolu tank FSC üretmemeli."""
        ls = LightShipData(1000.0, 50.0, 0.0, 5.0)
        lc = LoadCase("NoFSC Test", ls)
        lc.add_tank(Tank(
            "FULL", 10, 6, 2, fill_ratio=1.0,
            lcg=50.0, vcg=1.0, tank_type=TankType.BALLAST,
        ))
        calc = lc.calculate()
        assert abs(calc["FSC"]) < 1e-6

    def test_remove_tank(self):
        """Tank kaldırma çalışmalı."""
        lc = self.make_loadcase()
        before = lc.calculate()["total_displacement"]
        lc.remove_tank("FO_1")
        after = lc.calculate()["total_displacement"]
        assert after < before

    def test_fluent_api(self):
        """add_tank ve add_cargo fluent API döndürmeli."""
        ls = LightShipData(1000.0, 50.0, 0.0, 5.0)
        lc = LoadCase("Chain", ls)
        result = (
            lc
            .add_tank(Tank("T1", 5, 4, 1.5, 0.5, 20.0))
            .add_cargo(CargoItem("C1", 100.0, 40.0))
        )
        assert result is lc


# ------------------------------------------------------------------
# TrimCalculator Testleri
# ------------------------------------------------------------------

def make_vessel_for_trim():
    offsets = {
        0.0:   {0.0: 0.0, 2.0: 3.5, 4.0: 5.5, 6.0: 6.8, 8.0: 7.0},
        25.0:  {0.0: 0.5, 2.0: 5.0, 4.0: 7.0, 6.0: 7.8, 8.0: 8.0},
        50.0:  {0.0: 0.5, 2.0: 5.2, 4.0: 7.2, 6.0: 8.0, 8.0: 8.2},
        75.0:  {0.0: 0.5, 2.0: 5.0, 4.0: 7.0, 6.0: 7.8, 8.0: 8.0},
        100.0: {0.0: 0.0, 2.0: 3.5, 4.0: 5.5, 6.0: 6.8, 8.0: 7.0},
    }
    hull = Hull(offsets, LBP=100.0)
    v = Vessel("TrimTest", hull)
    v.prepare_hydrostatics(draft_min=1.0, draft_max=7.5, step=0.5)
    v.set_draft(5.0)
    v.set_KG(6.0, FSC=0.08)
    v.set_LCG(50.0)
    return v


class TestTrimCalculator:

    @pytest.fixture
    def tc(self):
        return TrimCalculator(make_vessel_for_trim())

    def test_draughts_keys(self, tc):
        d = tc.draughts()
        for k in ["T_mean", "T_AP", "T_FP", "trim"]:
            assert k in d

    def test_even_keel_when_LCG_equals_LCB(self, tc):
        """LCG = LCB olduğunda trim ≈ 0 olmalı."""
        vessel = tc.vessel
        LCB = vessel.hull.LCB(vessel.draft)
        vessel.set_LCG(LCB)
        tc2 = TrimCalculator(vessel)
        trim = tc2.trim_value()
        assert abs(trim) < 0.5, f"LCG=LCB durumunda trim ≈ 0, hesaplanan={trim:.4f}"

    def test_list_angle_zero_when_TCG_zero(self, tc):
        """TCG=0 iken list açısı 0 olmalı."""
        angle = tc.list_angle(TCG=0.0)
        assert abs(angle) < 1e-6

    def test_list_angle_positive_stbd(self, tc):
        """Sancak TCG → pozitif list."""
        angle = tc.list_angle(TCG=+1.0)
        assert angle > 0

    def test_list_angle_negative_port(self, tc):
        """İskele TCG → negatif list."""
        angle = tc.list_angle(TCG=-1.0)
        assert angle < 0

    def test_trim_from_adding_mass_keys(self, tc):
        result = tc.trim_from_adding_mass(mass=100.0, lcg_mass=20.0)
        for k in ["d_T_mean", "d_trim", "new_T_AP", "new_T_FP"]:
            assert k in result

    def test_list_from_shifting_mass(self, tc):
        """Sancağa kütle kaydırınca list artmalı."""
        angle_before = tc.list_angle(TCG=0.0)
        angle_after  = tc.list_from_shifting_mass(mass=50.0, shift_distance=5.0)
        assert angle_after > angle_before
