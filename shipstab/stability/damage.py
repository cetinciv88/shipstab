"""
shipstab.stability.damage
=========================
Hasar Stabilitesi Hesaplamaları

İki yöntem desteklenmektedir:

1. Lost Buoyancy Method (Kayıp Kaldırma Kuvveti Yöntemi)
   - Hasarlı bölme devre dışı bırakılır
   - Sağlam teknenin geri kalan kısmıyla denge kurulur
   - IMO MARPOL Ek I (tanker), SOLAS Bölüm II-1

2. Added Weight Method (Ağırlık Ekleme Yöntemi)
   - Hasarlı bölmeye su dolduğu varsayılır
   - Dolu bölmenin ağırlık ve momenti mevcut yükleme durumuna eklenir
   - Daha muhafazakâr sonuç üretir

Hasar Varsayımları
------------------
    - Tek bölme veya bitişik çift bölme hasarı
    - Hasarlı bölme tamamen deniz suyu ile dolu (permeability = μ)
    - Boyuna ve enine boyut belirtilir
"""

from __future__ import annotations
import numpy as np
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple
from scipy import integrate

if TYPE_CHECKING:
    from shipstab.vessel import Vessel


@dataclass
class DamageCase:
    """
    Hasar senaryosunu tanımlar.

    Attributes
    ----------
    name          : str           — Senaryo adı (örn. "DB_PORT_FLOOD")
    compartments  : list[str]     — Hasarlı bölme isimleri
    permeability  : float         — Geçirgenlik (μ), 0–1 arası
    method        : str           — "lost_buoyancy" veya "added_weight"
    """
    name          : str
    compartments  : List[str]
    permeability  : float = 0.95  # deniz suyu için tipik değer
    method        : str = "added_weight"

    def __post_init__(self):
        if not 0 < self.permeability <= 1.0:
            raise ValueError(f"Geçirgenlik 0–1 arasında olmalıdır: {self.permeability}")
        if self.method not in ("lost_buoyancy", "added_weight"):
            raise ValueError(f"Geçersiz yöntem: {self.method}")


@dataclass
class CompartmentGeometry:
    """
    Tekne bölmesi geometrisi.

    Attributes
    ----------
    name     : str   — Bölme adı
    x_aft    : float — Kıç koordinatı (m)
    x_fwd    : float — Baş koordinatı (m)
    y_port   : float — İskele yarı-genişliği (m, merkez hattan)
    y_stbd   : float — Sancak yarı-genişliği (m, merkez hattan)
    z_bottom : float — Alt yüzey yüksekliği (m, köşeden)
    z_top    : float — Üst yüzey yüksekliği (m, köşeden)
    """
    name     : str
    x_aft    : float
    x_fwd    : float
    y_port   : float
    y_stbd   : float
    z_bottom : float
    z_top    : float

    @property
    def volume(self) -> float:
        """Bölmenin toplam hacmi (m³)."""
        L = self.x_fwd - self.x_aft
        B = self.y_port + self.y_stbd
        H = self.z_top - self.z_bottom
        return L * B * H

    @property
    def centroid_x(self) -> float:
        return (self.x_aft + self.x_fwd) / 2.0

    @property
    def centroid_y(self) -> float:
        return (self.y_stbd - self.y_port) / 2.0  # pozitif → sancak

    @property
    def centroid_z(self) -> float:
        return (self.z_bottom + self.z_top) / 2.0

    @property
    def waterplane_area(self) -> float:
        """Bölmenin su hattı alanı (dikdörtgen varsayım)."""
        L = self.x_fwd - self.x_aft
        B = self.y_port + self.y_stbd
        return L * B

    @property
    def inertia_L(self) -> float:
        """Boyuna atalet momenti (merkez hat etrafında) m⁴."""
        L = self.x_fwd - self.x_aft
        B = self.y_port + self.y_stbd
        return L * B**3 / 12.0


class DamageStability:
    """
    Hasar stabilitesi hesaplayıcı.

    Parameters
    ----------
    vessel : Vessel
        Sağlam gemi nesnesi.
    compartments : list[CompartmentGeometry]
        Tanımlı bölme listesi.
    """

    def __init__(
        self,
        vessel: "Vessel",
        compartments: Optional[List[CompartmentGeometry]] = None,
    ):
        self.vessel = vessel
        self.compartments: Dict[str, CompartmentGeometry] = {}
        if compartments:
            for c in compartments:
                self.add_compartment(c)

    def add_compartment(self, compartment: CompartmentGeometry) -> None:
        """Bölme ekler."""
        self.compartments[compartment.name] = compartment

    # ------------------------------------------------------------------
    # Added Weight Method
    # ------------------------------------------------------------------

    def analyse_added_weight(
        self,
        damage_case: DamageCase,
    ) -> Dict[str, float]:
        """
        Ağırlık ekleme yöntemiyle hasar analizini yapar.

        Hasarlı bölmelere dolacak suyun ağırlığı ve momenti hesaplanarak
        mevcut yükleme durumuna eklenir. Yeni denge trimi ve list bulunur.

        Parameters
        ----------
        damage_case : DamageCase

        Returns
        -------
        dict
            Yeni deplasman, trim, list ve GM değerleri.
        """
        vessel = self.vessel
        rho = vessel.hydrostatics.rho

        # Mevcut durum
        Delta_0 = vessel.hydrostatics.displacement(vessel.draft)
        KG_0    = vessel.KG
        LCG_0   = getattr(vessel, "LCG", vessel.hull.LCB(vessel.draft))

        # Hasarlı bölmelerde dolacak su
        added_mass   = 0.0
        added_moment_z = 0.0
        added_moment_x = 0.0
        added_moment_y = 0.0
        flood_FSM    = 0.0  # Serbest yüzey momenti

        for name in damage_case.compartments:
            if name not in self.compartments:
                raise KeyError(f"Bölme bulunamadı: '{name}'")
            comp = self.compartments[name]
            mu = damage_case.permeability

            # Doluluğa bağlı hacim
            vol_flooded = comp.volume * mu

            mass_water = vol_flooded * rho
            added_mass      += mass_water
            added_moment_z  += mass_water * comp.centroid_z
            added_moment_x  += mass_water * comp.centroid_x
            added_moment_y  += mass_water * comp.centroid_y

            # Serbest yüzey: kısmi dolu varsayımında FSM = rho * I * mu
            # Tam dolu ise serbest yüzey yok
            if mu < 1.0:
                flood_FSM += rho * comp.inertia_L * mu

        # Yeni deplasman
        Delta_new = Delta_0 + added_mass

        # Yeni KG (serbest yüzey öncesi)
        KG_new_solid = (Delta_0 * KG_0 + added_moment_z) / Delta_new

        # Serbest yüzey düzeltmesi
        FSC_damage = flood_FSM / Delta_new

        KG_new = KG_new_solid + FSC_damage

        # Yeni LCG
        LCG_new = (Delta_0 * LCG_0 + added_moment_x) / Delta_new

        # Yeni list açısı
        TCG_new = (0.0 * Delta_0 + added_moment_y) / Delta_new  # TCG değişimi

        # Yeni draftta hidrostatik değerleri al
        new_draft = vessel.hydrostatics.draft_from_displacement(Delta_new)
        hydro_new = vessel.hydrostatics.at_draft(new_draft)

        KM_new = hydro_new["KM"]
        GM_new = KM_new - KG_new

        # List açısı (küçük açı yaklaşımı)
        list_angle = float(np.degrees(np.arctan(
            TCG_new / GM_new
        ))) if GM_new != 0 else 0.0

        # Trim değişimi
        LCB_new = hydro_new["LCB"]
        BML_new = hydro_new["BML"]
        GML_new = BML_new - (KG_new - hydro_new["KB"])
        MTC_new = hydro_new["MTC"]

        trim_change = ((LCG_new - LCB_new) * Delta_new) / (
            100 * MTC_new
        ) if MTC_new != 0 else 0.0

        return {
            "method"          : "added_weight",
            "scenario"        : damage_case.name,
            "new_displacement": round(Delta_new, 3),
            "new_draft"       : round(new_draft, 4),
            "new_KG"          : round(KG_new, 4),
            "new_GM"          : round(GM_new, 4),
            "list_deg"        : round(list_angle, 3),
            "trim_change_m"   : round(trim_change, 4),
            "FSC_damage"      : round(FSC_damage, 4),
            "flooded_mass_t"  : round(added_mass, 3),
        }

    # ------------------------------------------------------------------
    # Lost Buoyancy Method (basitleştirilmiş)
    # ------------------------------------------------------------------

    def analyse_lost_buoyancy(
        self,
        damage_case: DamageCase,
    ) -> Dict[str, float]:
        """
        Kayıp kaldırma kuvveti yöntemiyle hasar analizini yapar.

        Hasarlı bölme tamamen deniz ile denge kurulmuş sayılır.
        Su hattı alanı ve atalet momenti bu bölme kadar azaltılır.
        Yeni denge noktası hesaplanır.

        Parameters
        ----------
        damage_case : DamageCase

        Returns
        -------
        dict
        """
        vessel = self.vessel
        rho    = vessel.hydrostatics.rho

        # Mevcut durum
        Delta_0   = vessel.hydrostatics.displacement(vessel.draft)
        hydro_int = vessel.hydrostatics.at_draft(vessel.draft)

        # Hasarlı bölmelerin su hattı alanı ve atalet momenti
        lost_Aw  = 0.0
        lost_I   = 0.0
        for name in damage_case.compartments:
            if name not in self.compartments:
                raise KeyError(f"Bölme bulunamadı: '{name}'")
            comp = self.compartments[name]
            mu = damage_case.permeability
            lost_Aw += comp.waterplane_area * mu
            lost_I  += comp.inertia_L * mu

        Aw_new = hydro_int["Aw"] - lost_Aw
        I_new  = (hydro_int["BM"] * hydro_int["Volume"]) - lost_I

        V_new  = hydro_int["Volume"]  # Lost buoyancy'de hacim değişmez
        KB_new = hydro_int["KB"]
        BM_new = I_new / V_new if V_new > 0 else 0.0
        KM_new = KB_new + BM_new
        GM_new = KM_new - vessel.KG

        # Yeni TPC
        TPC_new = (Aw_new * rho) / 100

        return {
            "method"      : "lost_buoyancy",
            "scenario"    : damage_case.name,
            "new_Aw"      : round(Aw_new, 3),
            "new_BM"      : round(BM_new, 4),
            "new_KM"      : round(KM_new, 4),
            "new_GM"      : round(GM_new, 4),
            "new_TPC"     : round(TPC_new, 4),
            "reduction_Aw": round(lost_Aw, 3),
        }

    def analyse(self, damage_case: DamageCase) -> Dict[str, float]:
        """
        Hasar senaryosunu belirtilen yöntemle analiz eder.
        """
        if damage_case.method == "added_weight":
            return self.analyse_added_weight(damage_case)
        else:
            return self.analyse_lost_buoyancy(damage_case)

    def __repr__(self) -> str:
        return (
            f"DamageStability("
            f"compartments={list(self.compartments.keys())})"
        )
