"""
shipstab.loading.tank
=====================
Gemi tankları ve serbest yüzey etkisi (Free Surface Effect / FSE).

Serbest Yüzey Etkisi
--------------------
Kısmen dolu tanklardaki sıvı, gemi yatınca hareket ederek efektif ağırlık
merkezini yükseltir. Bu sanal yükselme:

    GG' = (ρ_sıvı / Δ) · i_tank

    i_tank = (l · b³) / 12    [dikdörtgen tank için]

Düzeltilmiş:
    KG_corrected = KG + Σ GG'_i

Tank Türleri
------------
    FUEL_OIL    : Yakıt
    DIESEL_OIL  : Motorin
    LUBE_OIL    : Yağ
    FRESH_WATER : Tatlı su
    BALLAST     : Balast
    CARGO_LIQUID: Sıvı kargo
    VOID        : Boş (fsc = 0)
    FIXED       : Sabit doluluk (fsc = 0)
"""

from __future__ import annotations
import numpy as np
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class TankType(Enum):
    FUEL_OIL     = "fuel_oil"
    DIESEL_OIL   = "diesel_oil"
    LUBE_OIL     = "lube_oil"
    FRESH_WATER  = "fresh_water"
    BALLAST      = "ballast"
    CARGO_LIQUID = "cargo_liquid"
    VOID         = "void"
    FIXED        = "fixed"


# Varsayılan yoğunluklar (t/m³)
DEFAULT_DENSITY: dict = {
    TankType.FUEL_OIL     : 0.900,
    TankType.DIESEL_OIL   : 0.840,
    TankType.LUBE_OIL     : 0.900,
    TankType.FRESH_WATER  : 1.000,
    TankType.BALLAST      : 1.025,
    TankType.CARGO_LIQUID : 1.025,
    TankType.VOID         : 0.000,
    TankType.FIXED        : 1.025,
}


class Tank:
    """
    Bir gemi tankını modelleyen sınıf.

    Parameters
    ----------
    name : str
        Tank adı (örn. "FO_DB_PORT_1")
    length : float
        Tank uzunluğu (m).
    breadth : float
        Tank eni (m).
    height : float
        Tank yüksekliği (m).
    fill_ratio : float
        Doluluk oranı, 0.0–1.0 (0 = boş, 1 = tam dolu).
    lcg : float
        Ağırlık merkezinin kıçtan mesafesi (m, LCG).
    tcg : float
        Ağırlık merkezinin merkez hattan mesafesi (m, + sancak, − iskele).
    vcg : float
        Ağırlık merkezinin köşeden yüksekliği (m, KG).
        Verilmezse tank dibinden yarı yükseklik olarak hesaplanır.
    tank_type : TankType
        Tank türü.
    density : float, optional
        Sıvı yoğunluğu (t/m³). Verilmezse TankType'a göre atanır.
    """

    def __init__(
        self,
        name        : str,
        length      : float,
        breadth     : float,
        height      : float,
        fill_ratio  : float,
        lcg         : float,
        tcg         : float = 0.0,
        vcg         : Optional[float] = None,
        tank_type   : TankType = TankType.BALLAST,
        density     : Optional[float] = None,
    ):
        self.name       = name
        self.length     = length
        self.breadth    = breadth
        self.height     = height
        self.tank_type  = tank_type
        self.lcg        = lcg
        self.tcg        = tcg

        # Doluluk oranı kontrolü
        if not 0.0 <= fill_ratio <= 1.0:
            raise ValueError(
                f"Doluluk oranı 0–1 arasında olmalıdır: {fill_ratio}"
            )
        self.fill_ratio = fill_ratio

        # Yoğunluk
        self.density = density if density is not None else DEFAULT_DENSITY.get(
            tank_type, 1.025
        )

        # VCG: verilmezse tank tabanından fill_ratio * height / 2
        self._vcg_base = vcg

    # ------------------------------------------------------------------
    # Hacim & Ağırlık
    # ------------------------------------------------------------------

    @property
    def total_volume(self) -> float:
        """Toplam tank hacmi (m³)."""
        return self.length * self.breadth * self.height

    @property
    def current_volume(self) -> float:
        """Mevcut dolulukta sıvı hacmi (m³)."""
        return self.total_volume * self.fill_ratio

    @property
    def mass(self) -> float:
        """Tanktaki sıvının kütlesi (t)."""
        return self.current_volume * self.density

    @property
    def vcg(self) -> float:
        """
        Sıvının ağırlık merkezinin köşeden yüksekliği (m).
        Eğer vcg_base verilmişse onu, verilmemişse doluluk merkezini kullanır.
        """
        if self._vcg_base is not None:
            return self._vcg_base
        # Dikdörtgen tank: sıvı kütlesinin merkezi
        # Eğer tank tabanından z_bottom verilmemişse sadece sıvı yarı yüksekliği
        return (self.height * self.fill_ratio) / 2.0

    # ------------------------------------------------------------------
    # Serbest Yüzey Momenti (FSM)
    # ------------------------------------------------------------------

    @property
    def is_fsc_active(self) -> bool:
        """Serbest yüzey düzeltmesi aktif mi?"""
        # Tam dolu veya boş ise yok; VOID ve FIXED tipinde de yok
        if self.tank_type in (TankType.VOID, TankType.FIXED):
            return False
        if self.fill_ratio <= 0.0 or self.fill_ratio >= 1.0:
            return False
        return True

    @property
    def second_moment_area(self) -> float:
        """
        Tankın enine atalet momenti (m⁴).
        Dikdörtgen kesit için: i = l · b³ / 12
        """
        return self.length * (self.breadth ** 3) / 12.0

    @property
    def free_surface_moment(self) -> float:
        """
        Serbest yüzey momenti FSM (t·m).

            FSM = ρ_sıvı · i_tank

        Sadece kısmen dolu tanklarda geçerlidir.
        """
        if not self.is_fsc_active:
            return 0.0
        return self.density * self.second_moment_area

    def virtual_rise_of_G(self, displacement: float) -> float:
        """
        Bu tankın neden olduğu sanal G yükselmesi (m).

            GG' = FSM / Δ

        Parameters
        ----------
        displacement : float
            Geminin toplam deplasmanı (t).

        Returns
        -------
        float
            Sanal G yükselmesi (m).
        """
        if displacement <= 0:
            raise ValueError("Deplasman pozitif olmalıdır.")
        return self.free_surface_moment / displacement

    # ------------------------------------------------------------------
    # Statik Momentler
    # ------------------------------------------------------------------

    def moment_about_keel(self) -> float:
        """Köşe etrafındaki düşey moment (t·m)."""
        return self.mass * self.vcg

    def moment_about_midship(self, midship_x: float = 0.0) -> float:
        """Orta gemi etrafındaki boyuna moment (t·m)."""
        return self.mass * (self.lcg - midship_x)

    def moment_about_centerline(self) -> float:
        """Merkez hat etrafındaki enine moment (t·m)."""
        return self.mass * self.tcg

    # ------------------------------------------------------------------
    # Doldurma / Boşaltma
    # ------------------------------------------------------------------

    def fill_to(self, ratio: float) -> "Tank":
        """Doluluk oranını ayarlar ve kendini döndürür (fluent API)."""
        if not 0.0 <= ratio <= 1.0:
            raise ValueError(f"Oran 0–1 arasında olmalıdır: {ratio}")
        self.fill_ratio = ratio
        return self

    def fill_by_mass(self, mass_t: float) -> "Tank":
        """Belirtilen kütle kadar sıvı ekler."""
        if self.density == 0:
            raise ValueError("Yoğunluk sıfır olan tanka kütle eklenemez.")
        vol = mass_t / self.density
        new_ratio = (self.current_volume + vol) / self.total_volume
        self.fill_to(min(new_ratio, 1.0))
        return self

    # ------------------------------------------------------------------
    # Raporlama
    # ------------------------------------------------------------------

    def summary(self) -> dict:
        """Tank özetini sözlük olarak döndürür."""
        return {
            "name"       : self.name,
            "type"       : self.tank_type.value,
            "fill_%"     : round(self.fill_ratio * 100, 1),
            "mass_t"     : round(self.mass, 3),
            "lcg_m"      : round(self.lcg, 3),
            "tcg_m"      : round(self.tcg, 3),
            "vcg_m"      : round(self.vcg, 3),
            "FSM_tm"     : round(self.free_surface_moment, 3),
            "fsc_active" : self.is_fsc_active,
        }

    def __repr__(self) -> str:
        return (
            f"Tank({self.name!r}, type={self.tank_type.value}, "
            f"fill={self.fill_ratio*100:.0f}%, "
            f"mass={self.mass:.1f}t, FSM={self.free_surface_moment:.2f}t·m)"
        )
