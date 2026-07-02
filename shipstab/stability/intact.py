"""
shipstab.stability.intact
=========================
Sağlam (intact) stabilite hesaplamaları.

Teori
-----
GZ eğrisi, geminin yatma açısına (φ) karşı düzeltici kolu gösterir.
Her açı için:

    1. Tekne, yatma açısında dönmüş konumdaki su hacmi hesaplanır.
    2. Şamandıra merkezi (B) bulunur.
    3. GZ = BG · sin(φ) + (B'Z - BZ)  [genel form]

Basitleştirilmiş yöntemler:
    - Wall-sided formula   (küçük açılar, <30°)
    - Cosine formula       (orta açılar)
    - Tam 3-D integrasyon  (tüm açılar — Vessel nesnesi gerektirir)

Bu modül, Wall-sided ve iyileştirilmiş Cosine formüllerini kullanır.
"""

from __future__ import annotations
import numpy as np
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple
from scipy import integrate

if TYPE_CHECKING:
    from shipstab.vessel import Vessel


class IntactStability:
    """
    Sağlam stabilite hesaplayıcı.

    Parameters
    ----------
    vessel : Vessel
        Hesaplamaların yapılacağı gemi nesnesi.
    """

    def __init__(self, vessel: "Vessel"):
        self.vessel = vessel

    # ------------------------------------------------------------------
    # GM Hesaplaması
    # ------------------------------------------------------------------

    @property
    def GM(self) -> float:
        """
        Enine metasantr yüksekliği (m).

            GM = KM - KG - FSC
        """
        return self.GM_solid - self.vessel.free_surface_correction

    @property
    def GM_solid(self) -> float:
        """Serbest yüzey düzeltmesi yapılmamış GM (m)."""
        KM = self.vessel.hydrostatics.KM(self.vessel.draft)
        return KM - self.vessel.KG

    @property
    def GM_L(self) -> float:
        """Boyuna metasantr yüksekliği (m)."""
        data = self.vessel.hydrostatics.at_draft(self.vessel.draft)
        KML  = data["KML"]
        return KML - self.vessel.KG

    # ------------------------------------------------------------------
    # GZ Hesaplamaları
    # ------------------------------------------------------------------

    def GZ_at_angle(self, heel_angle_deg: float) -> float:
        """
        Belirtilen yatma açısında GZ kolunu hesaplar (m).

        Wall-sided Formula (Atwood, 1796):
            GZ = sin(φ) · [GM + ½ BM · tan²(φ)]

        Serbest yüzey düzeltmesi açı bağımlı olarak uygulanır:
            GZ_corrected = GZ_solid - FSC · sin(φ)

        Parameters
        ----------
        heel_angle_deg : float
            Yatma açısı (derece), 0–90 arası.

        Returns
        -------
        float
            Düzeltilmiş GZ değeri (m).
        """
        # 90° sınırına yakın: tan(φ) → ∞, formül geçersiz
        if heel_angle_deg >= 89.9:
            return 0.0

        phi = np.radians(heel_angle_deg)
        BM = self.vessel.hydrostatics.at_draft(self.vessel.draft)["BM"]
        GM_solid = self.GM_solid

        if heel_angle_deg <= 60.0:
            # Wall-sided formula (Atwood, 1796): GZ = sin(φ)[GM + ½BM·tan²(φ)]
            GZ_solid = np.sin(phi) * (GM_solid + 0.5 * BM * np.tan(phi) ** 2)
        else:
            # 60°–90° arası: tan² patlar; 60°'deki değerden 90°'de 0'a lineer
            phi_60  = np.radians(60.0)
            gz_60   = np.sin(phi_60) * (GM_solid + 0.5 * BM * np.tan(phi_60) ** 2)
            t       = (heel_angle_deg - 60.0) / 30.0   # 0 → 1
            GZ_solid = gz_60 * (1.0 - t)

        # Serbest yüzey düzeltmesi (açı bağımlı)
        GZ = GZ_solid - self.vessel.free_surface_correction * np.sin(phi)
        return float(GZ)

    def GZ_curve(
        self,
        angles: Optional[List[float]] = None,
    ) -> Tuple[List[float], List[float]]:
        """
        Tüm GZ eğrisini hesaplar.

        Parameters
        ----------
        angles : list, optional
            Hesaplanacak açılar (derece). Varsayılan: 0'dan 90'a 5'er derece.

        Returns
        -------
        (heels, gz_values) : tuple
            Açılar ve karşılık gelen GZ değerleri.
        """
        if angles is None:
            angles = list(range(0, 91, 5))

        gz_values = [self.GZ_at_angle(a) for a in angles]
        return list(angles), gz_values

    def angle_of_vanishing_stability(self) -> float:
        """
        Stabilitenin kaybolduğu açıyı döndürür (°).
        GZ=0 olduğu ikinci noktadır (ilki 0°'dır).
        """
        angles = np.linspace(0.1, 90, 900)
        gz_vals = np.array([self.GZ_at_angle(a) for a in angles])

        # İşaret değişimini ara
        for i in range(len(gz_vals) - 1):
            if gz_vals[i] >= 0 and gz_vals[i + 1] < 0:
                # Doğrusal interpolasyon ile kesişim
                t = gz_vals[i] / (gz_vals[i] - gz_vals[i + 1])
                return float(angles[i] + t * (angles[i + 1] - angles[i]))

        return 90.0  # Eğri 90°'da bile pozitifse

    def angle_of_maximum_GZ(self) -> Tuple[float, float]:
        """
        Maksimum GZ kolunun açısı ve değeri.

        Returns
        -------
        (angle_deg, GZ_max) : tuple
        """
        angles = np.linspace(0.1, 90, 900)
        gz_vals = np.array([self.GZ_at_angle(a) for a in angles])
        idx = int(np.argmax(gz_vals))
        return float(angles[idx]), float(gz_vals[idx])

    # ------------------------------------------------------------------
    # Dinamik Stabilite Alanı
    # ------------------------------------------------------------------

    def dynamic_stability_area(
        self,
        angle_from: float = 0.0,
        angle_to: float = 40.0,
    ) -> float:
        """
        GZ eğrisi altındaki alanı hesaplar (m·rad).

        e(φ₁→φ₂) = ∫[φ₁→φ₂] GZ dφ

        Parameters
        ----------
        angle_from : float
            Başlangıç açısı (derece).
        angle_to : float
            Bitiş açısı (derece).

        Returns
        -------
        float
            Alan (m·rad).
        """
        n = 200
        angles = np.linspace(angle_from, angle_to, n)
        gz_vals = np.array([self.GZ_at_angle(a) for a in angles])
        radians = np.radians(angles)
        return float(integrate.simpson(gz_vals, x=radians))

    # ------------------------------------------------------------------
    # Özet
    # ------------------------------------------------------------------

    def summary(self) -> Dict[str, float]:
        """Temel stabilite parametrelerini sözlük olarak döndürür."""
        angle_max_gz, gz_max = self.angle_of_maximum_GZ()
        avs = self.angle_of_vanishing_stability()
        return {
            "GM"                  : round(self.GM, 4),
            "GM_solid"            : round(self.GM_solid, 4),
            "GM_L"                : round(self.GM_L, 4),
            "GZ_max"              : round(gz_max, 4),
            "angle_GZ_max_deg"    : round(angle_max_gz, 2),
            "angle_vanishing_deg" : round(avs, 2),
            "e_0_30"              : round(self.dynamic_stability_area(0, 30), 5),
            "e_0_40"              : round(self.dynamic_stability_area(0, 40), 5),
            "e_30_40"             : round(self.dynamic_stability_area(30, 40), 5),
            "FSC"                 : round(self.vessel.free_surface_correction, 4),
        }

    def __repr__(self) -> str:
        try:
            return (
                f"IntactStability("
                f"GM={self.GM:.3f}m, "
                f"AVS={self.angle_of_vanishing_stability():.1f}°)"
            )
        except Exception:
            return "IntactStability(vessel not fully configured)"
