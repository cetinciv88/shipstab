"""
shipstab.core.curves
====================
Bonjean Eğrileri

Her istasyon için submergence'a (su altında kalan derinlik) karşılık gelen
kesit alanını ve momentini hesaplar. Kıyı vuruşu (grounding), dalga yükü
ve hasar stabilitesi hesaplamalarında kullanılır.
"""

from __future__ import annotations
import numpy as np
from scipy import integrate, interpolate
from typing import Dict, List, Optional
from shipstab.core.hull import Hull


class BonjeanCurves:
    """
    Bonjean eğrilerini hesaplar ve depolar.

    Her istasyon için:
        A(z) = 2 ∫₀ᶻ y(z') dz'    — kesit alanı
        M(z) = 2 ∫₀ᶻ y(z') z' dz' — alan momenti

    Parameters
    ----------
    hull : Hull
        Hesaplamaların yapılacağı tekne geometrisi.
    """

    def __init__(self, hull: Hull):
        self.hull = hull
        self._curves: Optional[Dict[float, Dict[str, np.ndarray]]] = None

    def compute(self, n_wl: int = 40) -> Dict[float, Dict[str, np.ndarray]]:
        """
        Tüm istasyonlar için Bonjean eğrilerini hesaplar.

        Parameters
        ----------
        n_wl : int
            Dikey entegrasyon için su hattı sayısı.

        Returns
        -------
        dict
            {station: {'z': array, 'area': array, 'moment': array}}
        """
        zs = np.linspace(0.0, max(self.hull._waterlines), n_wl)
        curves = {}

        for st in self.hull._stations:
            hb = np.array([self.hull.half_breadth(st, z) for z in zs])
            # Alan: kümülatif entegrasyon
            area_vals = np.array(
                [2.0 * float(integrate.simpson(hb[:i+1], x=zs[:i+1]))
                 if i > 0 else 0.0
                 for i in range(len(zs))]
            )
            # Moment: kümülatif entegrasyon
            moment_vals = np.array(
                [2.0 * float(integrate.simpson(hb[:i+1] * zs[:i+1], x=zs[:i+1]))
                 if i > 0 else 0.0
                 for i in range(len(zs))]
            )
            curves[st] = {
                "z"      : zs.copy(),
                "area"   : area_vals,
                "moment" : moment_vals,
            }

        self._curves = curves
        return curves

    def area_at(self, station: float, draft: float) -> float:
        """
        Belirtilen istasyon ve drafttaki kesit alanını döndürür (m²).
        """
        if self._curves is None:
            self.compute()

        # En yakın istasyona interpolasyon
        st = min(self.hull._stations, key=lambda s: abs(s - station))
        c = self._curves[st]

        interp = interpolate.interp1d(
            c["z"], c["area"], kind="linear",
            bounds_error=False, fill_value=(0.0, c["area"][-1])
        )
        return float(interp(draft))

    def plot(self, ax=None):
        """Bonjean eğrilerini çizer."""
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            raise ImportError(
                "Grafik için matplotlib gereklidir: pip install matplotlib"
            )

        if self._curves is None:
            self.compute()

        if ax is None:
            fig, ax = plt.subplots(figsize=(14, 6))

        for st, c in self._curves.items():
            # Normalize edilmiş konum için area'yı station offset olarak çiz
            ax.plot(st + c["area"] * 0.5, c["z"], "b-", lw=0.8, alpha=0.7)

        ax.set_xlabel("İstasyon + Ölçeklenen Alan")
        ax.set_ylabel("Su Çekimi (m)")
        ax.set_title("Bonjean Eğrileri")
        ax.grid(True, alpha=0.3)
        return ax

    def __repr__(self) -> str:
        computed = self._curves is not None
        return (
            f"BonjeanCurves(stations={len(self.hull._stations)}, "
            f"computed={computed})"
        )
