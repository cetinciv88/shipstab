"""
shipstab.stability.criteria
============================
IMO Sağlam Stabilite Kodunu (IS Code 2008, Bölüm 2.2) uygular.

Kriterler
---------
(a) 0°'dan 30°'a kadar GZ eğrisi altındaki alan ≥ 0.055 m·rad
(b) 0°'dan 40°'a kadar GZ eğrisi altındaki alan ≥ 0.090 m·rad
(c) 30°'dan 40°'a kadar GZ eğrisi altındaki alan ≥ 0.030 m·rad
(d) Maksimum GZ kolu değeri ≥ 0.20 m
    — en az 30°'de (tercihen 25°'den geç olmamak üzere 30°'de veya ötesinde)
(e) Maksimum GZ kolunun açısı ≥ 25°
(f) İlk GM₀ ≥ 0.15 m

Geliştirilebilir Kriterler (isteğe bağlı / yük türüne göre)
-----------------------------------------------------------
    - Güverte yükü kriterleri  (IS Code Bölüm 2.3)
    - Kıyı balıkçılığı kriterleri
    - Yolcu gemisi kriterleri  (SOLAS Ch. II-1)
    - Rüzgar kriterlerleri (IS Code Bölüm 2.6)
"""

from __future__ import annotations
import numpy as np
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Dict, List, Optional

if TYPE_CHECKING:
    from shipstab.stability.intact import IntactStability


@dataclass
class CriterionResult:
    """Tek bir IMO kriterinin sonucu."""
    name        : str
    description : str
    required    : float
    achieved    : float
    passed      : bool
    unit        : str = ""

    def __str__(self) -> str:
        status = "✅ GEÇTİ" if self.passed else "❌ KALDI"
        return (
            f"  {status}  {self.description}\n"
            f"          Gerekli: {self.required:.4f} {self.unit}  |  "
            f"Sağlanan: {self.achieved:.4f} {self.unit}"
        )


@dataclass
class CriteriaReport:
    """Tüm kriter sonuçlarını bir arada tutar."""
    results    : List[CriterionResult] = field(default_factory=list)
    all_passed : bool = False

    def append(self, result: CriterionResult) -> None:
        self.results.append(result)
        self.all_passed = all(r.passed for r in self.results)

    def print(self) -> None:
        print("=" * 65)
        print("  IMO IS CODE 2008 — SAĞLAM STABİLİTE KRİTERLERİ")
        print("=" * 65)
        for r in self.results:
            print(r)
            print()
        verdict = "✅  TÜM KRİTERLER SAĞLANDI" if self.all_passed else \
                  "❌  BAZI KRİTERLER SAĞLANAMADI"
        print("=" * 65)
        print(f"  SONUÇ: {verdict}")
        print("=" * 65)

    def to_dict(self) -> Dict[str, dict]:
        return {r.name: {
            "description": r.description,
            "required"   : r.required,
            "achieved"   : r.achieved,
            "passed"     : r.passed,
            "unit"       : r.unit,
        } for r in self.results}


class IMOCriteria:
    """
    IMO IS Code 2008 Bölüm 2.2 kriterlerini uygular.

    Parameters
    ----------
    stability : IntactStability
        Kriter değerlendirmelerinde kullanılacak stabilite nesnesi.
    """

    def __init__(self, stability: "IntactStability"):
        self.stability = stability

    def check_all(self) -> CriteriaReport:
        """
        Tüm temel kriterleri değerlendirir ve rapor üretir.

        Returns
        -------
        CriteriaReport
        """
        st = self.stability
        report = CriteriaReport()

        # --- Kriter (a) ---
        e_0_30 = st.dynamic_stability_area(0, 30)
        report.append(CriterionResult(
            name        = "e_0_30",
            description = "GZ alanı (0° → 30°)",
            required    = 0.055,
            achieved    = e_0_30,
            passed      = e_0_30 >= 0.055,
            unit        = "m·rad",
        ))

        # --- Kriter (b) ---
        e_0_40 = st.dynamic_stability_area(0, 40)
        report.append(CriterionResult(
            name        = "e_0_40",
            description = "GZ alanı (0° → 40°)",
            required    = 0.090,
            achieved    = e_0_40,
            passed      = e_0_40 >= 0.090,
            unit        = "m·rad",
        ))

        # --- Kriter (c) ---
        e_30_40 = st.dynamic_stability_area(30, 40)
        report.append(CriterionResult(
            name        = "e_30_40",
            description = "GZ alanı (30° → 40°)",
            required    = 0.030,
            achieved    = e_30_40,
            passed      = e_30_40 >= 0.030,
            unit        = "m·rad",
        ))

        # --- Kriter (d) ---
        angle_max, gz_max = st.angle_of_maximum_GZ()
        report.append(CriterionResult(
            name        = "GZ_max",
            description = "Maksimum GZ kolu değeri",
            required    = 0.20,
            achieved    = gz_max,
            passed      = gz_max >= 0.20,
            unit        = "m",
        ))

        # --- Kriter (e) ---
        report.append(CriterionResult(
            name        = "angle_GZ_max",
            description = "Maksimum GZ açısı",
            required    = 25.0,
            achieved    = angle_max,
            passed      = angle_max >= 25.0,
            unit        = "°",
        ))

        # --- Kriter (f) ---
        GM0 = st.GM
        report.append(CriterionResult(
            name        = "GM0",
            description = "İlk metasantr yüksekliği (GM₀)",
            required    = 0.15,
            achieved    = GM0,
            passed      = GM0 >= 0.15,
            unit        = "m",
        ))

        return report

    def check_weather_criterion(
        self,
        wind_heeling_lever: Optional[float] = None,
    ) -> CriteriaReport:
        """
        Rüzgar ve dalgalanma kriteri (IS Code Bölüm 2.6).

        Parametre olarak lw1 (statik rüzgar devirmesi) verilebilir.
        Verilmezse varsayılan 0.5 kPa rüzgar basıncı kullanılır.

        Kriter:
            b ≥ a  (dinamik GZ alanları)
            θ1 ≤ 16°  (statik rüzgar ile yatma açısı)

        Parameters
        ----------
        wind_heeling_lever : float, optional
            lw1 (m). Verilmezse yaklaşık hesaplanır.
        """
        report = CriteriaReport()
        st = self.stability
        vessel = st.vessel

        # Rüzgar devirmesi: lw1 = P·A·z / (1000·Δ)  (basitleştirilmiş)
        if wind_heeling_lever is None:
            P_wind = 504.0  # N/m² (IMO varsayılan, normal koşullar)
            A = getattr(vessel, "windage_area", None)
            Z = getattr(vessel, "windage_lever", None)
            Delta = vessel.hydrostatics.displacement(vessel.draft)
            if A and Z:
                lw1 = (P_wind * A * Z) / (1000 * Delta * 9.80665)
            else:
                # Varsayılan: %5 GM değeri
                lw1 = 0.05 * st.GM
        else:
            lw1 = wind_heeling_lever

        lw2 = 1.5 * lw1  # Dinamik rüzgar kaldıracı

        # Statik yatma açısı θ1: GZ(θ1) = lw1
        angles_arr = np.linspace(0.1, 80, 800)
        gz_arr = np.array([st.GZ_at_angle(a) for a in angles_arr])
        diff = gz_arr - lw1
        theta1 = 0.0
        for i in range(len(diff) - 1):
            if diff[i] <= 0 and diff[i + 1] > 0:
                t = (-diff[i]) / (diff[i + 1] - diff[i])
                theta1 = float(angles_arr[i] + t * (angles_arr[i + 1] - angles_arr[i]))
                break
            elif diff[i] > 0 and diff[i + 1] <= 0:
                t = diff[i] / (diff[i] - diff[i + 1])
                theta1 = float(angles_arr[i] + t * (angles_arr[i + 1] - angles_arr[i]))
                break

        # Roll angle: θ2 = θ1 + θr  (θr yaklaşık 15° veya hesaplanır)
        theta_r = 15.0  # basitleştirilmiş, gemiye özel hesap yapılabilir
        theta2 = min(theta1 + theta_r, 50.0)

        # Alan a: θ1'dan θ2'ye  GZ - lw2 alanı
        angles_range = np.linspace(theta1, theta2, 200)
        gz_range = np.array([st.GZ_at_angle(a) for a in angles_range])
        area_b = float(integrate_area(gz_range - lw2, np.radians(angles_range)))

        # Alan b: θ_down'dan θ2'ye
        theta_down = st.angle_of_vanishing_stability()
        theta_f = min(theta_down, 50.0)
        angles_b = np.linspace(theta2, theta_f, 200)
        gz_b = np.array([st.GZ_at_angle(a) for a in angles_b])
        area_a = float(integrate_area(gz_b - lw2, np.radians(angles_b)))

        report.append(CriterionResult(
            name        = "weather_theta1",
            description = "Statik rüzgar yatma açısı θ1 ≤ 16°",
            required    = 16.0,
            achieved    = theta1,
            passed      = theta1 <= 16.0,
            unit        = "°",
        ))
        report.append(CriterionResult(
            name        = "weather_area",
            description = "Dinamik alan b ≥ a",
            required    = area_b,
            achieved    = area_a,
            passed      = area_a >= area_b,
            unit        = "m·rad",
        ))

        return report


def integrate_area(gz_arr: np.ndarray, rad_arr: np.ndarray) -> float:
    """Yardımcı: GZ eğrisi altındaki alanı hesaplar."""
    from scipy import integrate as sci_int
    if len(gz_arr) < 2:
        return 0.0
    return float(sci_int.simpson(gz_arr, x=rad_arr))
