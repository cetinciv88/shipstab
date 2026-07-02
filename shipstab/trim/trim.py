"""
shipstab.trim.trim
==================
Trim ve List Hesaplamaları

Trim
----
Geminin boyuna dengesi. Baş ve kıç su çekimleri arasındaki fark.

    trim = T_F - T_A          (baş - kıç, pozitif = baş trimi)
    
    Trim değişimi = BG_L / GML  [radyan]
    
    BG_L = LCB - LCG          (kaldırma ve ağırlık merkezleri arası mesafe)

List
----
Geminin enine dengesi.

    tan(θ) = TCG / GM

    TCG = enine ağırlık merkezinin merkez hattan sapması
    GM  = enine metasantr yüksekliği

Draftların Ayrıştırılması
--------------------------
Ortalama draft + trim → T_A (kıç), T_F (baş)
    T_A = T_mean + (LCF / LBP) × trim
    T_F = T_mean - ((LBP - LCF) / LBP) × trim
"""

from __future__ import annotations
import numpy as np
from typing import TYPE_CHECKING, Dict, Optional, Tuple

if TYPE_CHECKING:
    from shipstab.vessel import Vessel


class TrimCalculator:
    """
    Trim ve list hesaplayıcı.

    Parameters
    ----------
    vessel : Vessel
    """

    def __init__(self, vessel: "Vessel"):
        self.vessel = vessel

    # ------------------------------------------------------------------
    # Trim
    # ------------------------------------------------------------------

    def trim_angle(self) -> float:
        """
        Trim açısını hesaplar (radyan).

            θ_trim = BG_L / GML

        Returns
        -------
        float
            Trim açısı (radyan).
        """
        vessel = self.vessel
        hydro  = vessel.hydrostatics.at_draft(vessel.draft)

        LCB = hydro["LCB"]
        LCG = getattr(vessel, "LCG", LCB)   # LCG tanımlanmamışsa LCB = LCG
        GML = hydro["KML"] - vessel.KG

        if GML == 0:
            return 0.0

        BG_L = LCG - LCB
        return BG_L / GML  # radyan (küçük açı)

    def trim_value(self) -> float:
        """
        Toplam trim miktarı (m).

            trim = θ_trim × LBP

        Returns
        -------
        float
            Trim (m), pozitif = baş trimi (T_F > T_A).
        """
        return self.trim_angle() * self.vessel.hull.LBP

    def draughts(self) -> Dict[str, float]:
        """
        Baş ve kıç su çekim değerlerini hesaplar.

        Returns
        -------
        dict
            {'T_mean', 'T_AP', 'T_FP', 'trim', 'trim_angle_deg'}
        """
        vessel = self.vessel
        hydro  = vessel.hydrostatics.at_draft(vessel.draft)

        LCF = hydro["LCF"]
        LBP = vessel.hull.LBP
        T_mean = vessel.draft
        trim   = self.trim_value()  # pozitif = baş trimi

        # Trimin kıç ve başa dağılımı
        # Kıç perpendiküleri x=0 (AP), baş x=LBP (FP)
        t_A = T_mean - (LCF / LBP) * trim           # AP drafti
        t_F = T_mean + (1.0 - LCF / LBP) * trim     # FP drafti

        return {
            "T_mean"         : round(T_mean, 4),
            "T_AP"           : round(t_A, 4),
            "T_FP"           : round(t_F, 4),
            "trim"           : round(trim, 4),
            "trim_angle_deg" : round(np.degrees(self.trim_angle()), 4),
        }

    def trim_from_adding_mass(
        self,
        mass: float,
        lcg_mass: float,
    ) -> Dict[str, float]:
        """
        Belirli bir konuma ağırlık eklendiğinde oluşacak trim değişimini hesaplar.

            δ_trim = (mass × BG_L) / (100 × MTC)

        Parameters
        ----------
        mass : float
            Eklenen ağırlık (t).
        lcg_mass : float
            Ağırlığın boyuna ağırlık merkezi (m, kıçtan).

        Returns
        -------
        dict
            Trim değişimi ve yeni kıç/baş draftları.
        """
        vessel = self.vessel
        hydro  = vessel.hydrostatics.at_draft(vessel.draft)
        MTC    = hydro["MTC"]
        LCF    = hydro["LCF"]
        LBP    = vessel.hull.LBP
        TPC    = hydro["TPC"]

        if MTC == 0:
            raise ValueError("MTC sıfır: trim hesabı yapılamıyor.")

        # Ortalama draft değişimi
        d_T_mean = mass / (100 * TPC)  # m (TPC t/cm olduğundan /100)

        # Trim değişimi (m)
        BG_L   = lcg_mass - LCF
        d_trim = (mass * BG_L) / (100 * MTC)

        # Draft değişimleri
        d_TA = d_T_mean - (LCF / LBP) * d_trim
        d_TF = d_T_mean + (1.0 - LCF / LBP) * d_trim

        current = self.draughts()
        return {
            "d_T_mean" : round(d_T_mean, 5),
            "d_trim"   : round(d_trim, 5),
            "d_TA"     : round(d_TA, 5),
            "d_TF"     : round(d_TF, 5),
            "new_T_AP" : round(current["T_AP"] + d_TA, 4),
            "new_T_FP" : round(current["T_FP"] + d_TF, 4),
        }

    # ------------------------------------------------------------------
    # List
    # ------------------------------------------------------------------

    def list_angle(
        self,
        TCG: Optional[float] = None,
        GM: Optional[float] = None,
    ) -> float:
        """
        Enine dengesizlikten kaynaklanan list açısını hesaplar (derece).

            θ = arctan(TCG / GM)

        Parameters
        ----------
        TCG : float, optional
            Enine ağırlık merkezi sapması (m). Verilmezse vessel.TCG kullanılır.
        GM : float, optional
            Metasantr yüksekliği (m). Verilmezse hesaplanır.

        Returns
        -------
        float
            List açısı (derece), pozitif = sancak listesi.
        """
        vessel = self.vessel

        if TCG is None:
            TCG = getattr(vessel, "TCG", 0.0)

        if GM is None:
            from shipstab.stability.intact import IntactStability
            GM = IntactStability(vessel).GM

        if GM == 0:
            return float("inf") if TCG != 0 else 0.0

        return float(np.degrees(np.arctan(TCG / GM)))

    def list_from_shifting_mass(
        self,
        mass: float,
        shift_distance: float,
    ) -> float:
        """
        Kütlenin enine kaydırılmasından doğan list değişimini hesaplar (derece).

            δθ = arctan(mass × d / (Δ × GM))

        Parameters
        ----------
        mass : float
            Kaydırılan kütle (t).
        shift_distance : float
            Kaydırma mesafesi (m), pozitif = sancağa.

        Returns
        -------
        float
            Yeni list açısı (derece).
        """
        from shipstab.stability.intact import IntactStability
        vessel = self.vessel
        Delta  = vessel.hydrostatics.displacement(vessel.draft)
        GM     = IntactStability(vessel).GM

        if Delta == 0 or GM == 0:
            raise ValueError("Deplasman veya GM sıfır.")

        heeling_moment = mass * shift_distance
        d_theta = np.degrees(np.arctan(heeling_moment / (Delta * GM)))

        current_list = self.list_angle()
        return round(current_list + d_theta, 4)

    # ------------------------------------------------------------------
    # Özet
    # ------------------------------------------------------------------

    def full_summary(self) -> Dict[str, float]:
        """Trim ve list özetini döndürür."""
        d = self.draughts()
        list_deg = self.list_angle()
        return {
            **d,
            "list_deg"    : round(list_deg, 3),
            "list_side"   : "Sancak" if list_deg > 0
                            else "İskele" if list_deg < 0
                            else "Dik",
        }

    def print_summary(self) -> None:
        """Özeti konsola yazdırır."""
        s = self.full_summary()
        print("=" * 45)
        print("  TRİM & LİST ÖZETİ")
        print("=" * 45)
        print(f"  Ortalama Draft  : {s['T_mean']:.3f} m")
        print(f"  Kıç Drafti (AP) : {s['T_AP']:.3f} m")
        print(f"  Baş Drafti (FP) : {s['T_FP']:.3f} m")
        print(f"  Trim            : {s['trim']:+.4f} m")
        print(f"  Trim Açısı      : {s['trim_angle_deg']:+.4f}°")
        print(f"  List            : {s['list_deg']:+.3f}° ({s['list_side']})")
        print("=" * 45)

    def __repr__(self) -> str:
        return f"TrimCalculator(vessel={self.vessel!r})"
