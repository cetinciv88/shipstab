"""
shipstab.loading.loadcase
=========================
Yükleme Durumu (Loading Condition)

Tüm ağırlıkları (gemi boş ağırlığı, kargo, tanklar, erzak, yakıt)
bir araya getirir; toplam deplasman, KG, LCG, TCG ve serbest
yüzey düzeltmesini hesaplar.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from shipstab.loading.tank import Tank
from shipstab.loading.cargo import CargoItem


@dataclass
class LightShipData:
    """
    Gemi boş ağırlığı (Lightship) verisi.

    Parameters
    ----------
    displacement : float  — Boş deplasman (t)
    lcg          : float  — Boyuna ağırlık merkezi (m, kıçtan)
    tcg          : float  — Enine ağırlık merkezi (m)
    vcg          : float  — Düşey ağırlık merkezi — KG_LS (m)
    """
    displacement : float
    lcg          : float
    tcg          : float = 0.0
    vcg          : float = 0.0


class LoadCase:
    """
    Bir yükleme durumunu tanımlar ve ağırlık toplamlarını hesaplar.

    Parameters
    ----------
    name       : str
        Yükleme durumunun adı (örn. "Departure — Full Load").
    lightship  : LightShipData
        Gemi boş ağırlığı verisi.

    Usage
    -----
    >>> lc = LoadCase("Full Load", lightship)
    >>> lc.add_tank(ballast_tank_ps)
    >>> lc.add_tank(fo_tank_sb)
    >>> lc.add_cargo(container_bay01)
    >>> summary = lc.calculate()
    >>> print(summary)
    """

    def __init__(self, name: str, lightship: LightShipData):
        self.name      = name
        self.lightship = lightship
        self._tanks    : List[Tank]      = []
        self._cargoes  : List[CargoItem] = []

    # ------------------------------------------------------------------
    # Ekleme Metotları
    # ------------------------------------------------------------------

    def add_tank(self, tank: Tank) -> "LoadCase":
        """Tank ekler. Fluent API desteği için self döner."""
        self._tanks.append(tank)
        return self

    def add_cargo(self, item: CargoItem) -> "LoadCase":
        """Kargo öğesi ekler."""
        self._cargoes.append(item)
        return self

    def add_tanks(self, tanks: List[Tank]) -> "LoadCase":
        """Birden fazla tank ekler."""
        for t in tanks:
            self.add_tank(t)
        return self

    def add_cargoes(self, items: List[CargoItem]) -> "LoadCase":
        """Birden fazla kargo öğesi ekler."""
        for c in items:
            self.add_cargo(c)
        return self

    def remove_tank(self, name: str) -> None:
        """Ada göre tank kaldırır."""
        self._tanks = [t for t in self._tanks if t.name != name]

    def remove_cargo(self, name: str) -> None:
        """Ada göre kargo kaldırır."""
        self._cargoes = [c for c in self._cargoes if c.name != name]

    # ------------------------------------------------------------------
    # Hesaplamalar
    # ------------------------------------------------------------------

    def calculate(self) -> Dict[str, float]:
        """
        Toplam deplasman, ağırlık merkezleri ve serbest yüzey düzeltmesini
        hesaplar.

        Returns
        -------
        dict
            Hesaplanan değerler.
        """
        ls = self.lightship

        # Başlangıç: boş gemi
        total_mass = ls.displacement
        sum_v_mom  = ls.displacement * ls.vcg   # Düşey moment
        sum_l_mom  = ls.displacement * ls.lcg   # Boyuna moment
        sum_t_mom  = ls.displacement * ls.tcg   # Enine moment
        total_FSM  = 0.0

        # Tanklar
        for tank in self._tanks:
            m = tank.mass
            total_mass += m
            sum_v_mom  += m * tank.vcg
            sum_l_mom  += m * tank.lcg
            sum_t_mom  += m * tank.tcg
            total_FSM  += tank.free_surface_moment

        # Kargolar
        for cargo in self._cargoes:
            m = cargo.mass
            total_mass += m
            sum_v_mom  += m * cargo.vcg
            sum_l_mom  += m * cargo.lcg
            sum_t_mom  += m * cargo.tcg

        if total_mass <= 0:
            raise ValueError("Toplam deplasman sıfır veya negatif.")

        KG_solid = sum_v_mom / total_mass
        LCG      = sum_l_mom / total_mass
        TCG      = sum_t_mom / total_mass
        FSC      = total_FSM / total_mass
        KG_corr  = KG_solid + FSC

        return {
            "name"               : self.name,
            "total_displacement" : round(total_mass, 3),
            "KG_solid"           : round(KG_solid, 4),
            "KG_corrected"       : round(KG_corr, 4),
            "LCG"                : round(LCG, 4),
            "TCG"                : round(TCG, 4),
            "total_FSM"          : round(total_FSM, 3),
            "FSC"                : round(FSC, 5),
            "lightship_disp"     : round(ls.displacement, 3),
            "tank_count"         : len(self._tanks),
            "cargo_count"        : len(self._cargoes),
        }

    @property
    def total_displacement(self) -> float:
        """Hızlı erişim: toplam deplasman."""
        return self.calculate()["total_displacement"]

    @property
    def KG(self) -> float:
        """Düzeltilmiş KG (FSC dahil)."""
        return self.calculate()["KG_corrected"]

    @property
    def LCG(self) -> float:
        """Boyuna ağırlık merkezi."""
        return self.calculate()["LCG"]

    @property
    def TCG(self) -> float:
        """Enine ağırlık merkezi."""
        return self.calculate()["TCG"]

    @property
    def free_surface_correction(self) -> float:
        """Toplam serbest yüzey düzeltmesi (m)."""
        return self.calculate()["FSC"]

    # ------------------------------------------------------------------
    # Tablolaştırma
    # ------------------------------------------------------------------

    def print_table(self) -> None:
        """Yükleme tablosunu konsola yazdırır."""
        calc = self.calculate()

        print("=" * 75)
        print(f"  YÜKLEME DURUMU: {self.name}")
        print("=" * 75)
        header = (
            f"  {'Kalem':<28} {'Kütle(t)':>10} "
            f"{'LCG(m)':>10} {'TCG(m)':>10} {'KG(m)':>10} {'FSM(t·m)':>10}"
        )
        print(header)
        print("-" * 75)

        # Boş gemi
        ls = self.lightship
        print(
            f"  {'Lightship':<28} {ls.displacement:>10.3f} "
            f"{ls.lcg:>10.3f} {ls.tcg:>10.3f} {ls.vcg:>10.3f} {'—':>10}"
        )

        # Tanklar
        if self._tanks:
            print(f"\n  {'--- TANKLAR ---'}")
            for t in self._tanks:
                fsm = t.free_surface_moment
                print(
                    f"  {t.name:<28} {t.mass:>10.3f} "
                    f"{t.lcg:>10.3f} {t.tcg:>10.3f} {t.vcg:>10.3f} {fsm:>10.3f}"
                )

        # Kargolar
        if self._cargoes:
            print(f"\n  {'--- KARGO ---'}")
            for c in self._cargoes:
                print(
                    f"  {c.name:<28} {c.mass:>10.3f} "
                    f"{c.lcg:>10.3f} {c.tcg:>10.3f} {c.vcg:>10.3f} {'—':>10}"
                )

        print("-" * 75)
        print(
            f"  {'TOPLAM':<28} {calc['total_displacement']:>10.3f} "
            f"{calc['LCG']:>10.3f} {calc['TCG']:>10.3f} "
            f"{calc['KG_solid']:>10.3f} {calc['total_FSM']:>10.3f}"
        )
        print(
            f"  {'KG (düzeltilmiş, FSC dahil)':<28} "
            f"{'':>10} {'':>10} {'':>10} "
            f"{calc['KG_corrected']:>10.4f} {'FSC='+str(round(calc['FSC'],4)+'m'):>10}"
        )
        print("=" * 75)

    def __repr__(self) -> str:
        try:
            calc = self.calculate()
            return (
                f"LoadCase({self.name!r}, "
                f"Δ={calc['total_displacement']:.1f}t, "
                f"KG={calc['KG_corrected']:.3f}m)"
            )
        except Exception:
            return f"LoadCase({self.name!r})"
