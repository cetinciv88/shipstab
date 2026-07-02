"""
shipstab.loading.cargo
======================
Kargo öğeleri ve yük ağırlık merkezleri.

Desteklenen Kargo Türleri
--------------------------
    GENERAL      : Genel kargo
    CONTAINER    : Konteyner
    BULK         : Dökme kargo
    VEHICLE      : Araç
    HEAVY_LIFT   : Ağır kaldırma
    PASSENGER    : Yolcu (ağırlık etkisi)
    CREW         : Mürettebat
    PROVISION    : Erzak
"""

from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class CargoType(Enum):
    GENERAL    = "general"
    CONTAINER  = "container"
    BULK       = "bulk"
    VEHICLE    = "vehicle"
    HEAVY_LIFT = "heavy_lift"
    PASSENGER  = "passenger"
    CREW       = "crew"
    PROVISION  = "provision"
    CUSTOM     = "custom"


@dataclass
class CargoItem:
    """
    Tek bir kargo öğesi.

    Parameters
    ----------
    name : str
        Öğe adı / kimliği.
    mass : float
        Kütle (t).
    lcg : float
        Boyuna ağırlık merkezi — kıçtan (m).
    tcg : float
        Enine ağırlık merkezi — merkez hattan (m), + sancak.
    vcg : float
        Düşey ağırlık merkezi — köşeden (m).
    cargo_type : CargoType
        Kargo türü.
    description : str, optional
        Serbest metin açıklama.
    """
    name        : str
    mass        : float
    lcg         : float
    tcg         : float = 0.0
    vcg         : float = 0.0
    cargo_type  : CargoType = CargoType.GENERAL
    description : str = ""

    def __post_init__(self):
        if self.mass < 0:
            raise ValueError(f"Kütle negatif olamaz: {self.mass}")

    # ------------------------------------------------------------------
    # Statik Momentler
    # ------------------------------------------------------------------

    def moment_vertical(self) -> float:
        """Düşey moment (t·m) = mass × VCG"""
        return self.mass * self.vcg

    def moment_longitudinal(self, ref_x: float = 0.0) -> float:
        """Boyuna moment (t·m) referans noktasına göre."""
        return self.mass * (self.lcg - ref_x)

    def moment_transverse(self) -> float:
        """Enine moment (t·m) = mass × TCG"""
        return self.mass * self.tcg

    # ------------------------------------------------------------------
    # Yardımcılar
    # ------------------------------------------------------------------

    def summary(self) -> dict:
        return {
            "name"       : self.name,
            "type"       : self.cargo_type.value,
            "mass_t"     : round(self.mass, 3),
            "lcg_m"      : round(self.lcg, 3),
            "tcg_m"      : round(self.tcg, 3),
            "vcg_m"      : round(self.vcg, 3),
        }

    def __repr__(self) -> str:
        return (
            f"CargoItem({self.name!r}, "
            f"mass={self.mass:.1f}t, "
            f"lcg={self.lcg:.2f}m, "
            f"vcg={self.vcg:.2f}m)"
        )


@dataclass
class ContainerStack:
    """
    Konteyner dizisi kolaylık sınıfı.

    Parameters
    ----------
    name       : str
        Dizi adı (örn. "BAY_01_P")
    bay        : str
        Bay kodu
    row        : str
        Row kodu
    teu_count  : int
        TEU sayısı
    mass_per_teu : float
        TEU başına ortalama brüt ağırlık (t)
    lcg, tcg, vcg : float
        Dizinin ağırlık merkezleri (m)
    """
    name         : str
    bay          : str
    row          : str
    teu_count    : int
    mass_per_teu : float
    lcg          : float
    tcg          : float = 0.0
    vcg          : float = 0.0

    def to_cargo_item(self) -> CargoItem:
        """ContainerStack nesnesini CargoItem'e çevirir."""
        return CargoItem(
            name       = self.name,
            mass       = self.teu_count * self.mass_per_teu,
            lcg        = self.lcg,
            tcg        = self.tcg,
            vcg        = self.vcg,
            cargo_type = CargoType.CONTAINER,
            description= f"Bay {self.bay}, Row {self.row}, {self.teu_count} TEU",
        )
