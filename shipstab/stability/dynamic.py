"""
shipstab.stability.dynamic
==========================
Dinamik stabilite hesaplamaları.

    - GZ eğrisi altındaki kümülatif alan (righting energy)
    - Devrilme enerjisi hesabı
    - Resonance period (doğal salınım periyodu)
    - Parametric rolling güvenlik marjı
"""

from __future__ import annotations
import numpy as np
from typing import TYPE_CHECKING, List, Tuple
from scipy import integrate

if TYPE_CHECKING:
    from shipstab.stability.intact import IntactStability


class DynamicStability:
    """
    Dinamik stabilite analizleri.

    Parameters
    ----------
    stability : IntactStability
    """

    def __init__(self, stability: "IntactStability"):
        self.stability = stability

    # ------------------------------------------------------------------
    # Kümülatif Alan Eğrisi
    # ------------------------------------------------------------------

    def cumulative_righting_energy(
        self,
        max_angle: float = 90.0,
        n: int = 900,
    ) -> Tuple[List[float], List[float]]:
        """
        Belirtilen açıya kadar kümülatif righting energy eğrisini hesaplar.

            E(φ) = ∫₀^φ GZ(φ') dφ'  (m·rad)

        Returns
        -------
        (angles, energies) : tuple
        """
        st = self.stability
        angles = np.linspace(0.0, max_angle, n)
        gz_vals = np.array([st.GZ_at_angle(a) for a in angles])
        rad_vals = np.radians(angles)

        energies = np.array([
            float(integrate.simpson(gz_vals[:i+1], x=rad_vals[:i+1]))
            if i > 0 else 0.0
            for i in range(n)
        ])
        return list(angles), list(energies)

    # ------------------------------------------------------------------
    # Doğal Salınım Periyodu
    # ------------------------------------------------------------------

    def natural_roll_period(
        self,
        C: float = 0.373,
        beam: Optional[float] = None,
    ) -> float:
        """
        Geminin doğal salınım periyodunu hesaplar (Svensen formülü).

            T_R = C · B / √(GM)   [saniye]

        C katsayısı:
            0.373  → düz dip
            0.373–0.487  → bilge keel'li
            0.487  → ağır bilge keel

        Parameters
        ----------
        C : float
            Form katsayısı.
        beam : float, optional
            Tekne eni B (m). Verilmezse vessel'dan alınır.

        Returns
        -------
        float
            Salınım periyodu (saniye).
        """
        if beam is None:
            beam = getattr(self.stability.vessel, "B", None)
            if beam is None:
                raise ValueError(
                    "Tekne eni (B) belirtilmelidir (vessel.B veya beam parametresi)."
                )

        GM = self.stability.GM
        if GM <= 0:
            raise ValueError(f"GM pozitif olmalıdır, hesaplanan GM={GM:.4f} m")

        return C * beam / np.sqrt(GM)

    # ------------------------------------------------------------------
    # Parametrik Salınım
    # ------------------------------------------------------------------

    def parametric_rolling_susceptibility(self) -> dict:
        """
        Parametrik salınıma yatkınlığı değerlendirir.

        Temel koşul:
            T_encounter ≈ T_R / 2   veya   T_encounter ≈ T_R

        Returns
        -------
        dict
            Değerlendirme sonuçları.
        """
        try:
            T_R = self.natural_roll_period()
        except ValueError as e:
            return {"error": str(e)}

        return {
            "natural_roll_period_s": round(T_R, 3),
            "critical_wave_period_1": round(T_R / 2, 3),   # 1:2 oranı
            "critical_wave_period_2": round(T_R, 3),        # 1:1 oranı
            "note": (
                "Eğer gemi bu periyotlardaki dalgalarda seyrediyorsa "
                "parametrik salınım riski mevcuttur."
            ),
        }

    # ------------------------------------------------------------------
    # Yük Devirmesi (Turning)
    # ------------------------------------------------------------------

    def heeling_moment_to_angle(self, target_angle: float) -> float:
        """
        Gemiyi belirli bir açıya yatırmak için gereken devirmeci momenti (t·m).

            M_H = Δ · GZ(φ)

        Parameters
        ----------
        target_angle : float
            Hedef yatma açısı (derece).

        Returns
        -------
        float
            Devirmeci moment (t·m).
        """
        vessel = self.stability.vessel
        GZ = self.stability.GZ_at_angle(target_angle)
        Delta = vessel.hydrostatics.displacement(vessel.draft)
        return Delta * GZ

    def __repr__(self) -> str:
        return f"DynamicStability(vessel={self.stability.vessel!r})"


# İsteğe bağlı import (tip ipuçları için circular import'tan kaçınmak amacıyla)
try:
    from typing import Optional
except ImportError:
    pass
