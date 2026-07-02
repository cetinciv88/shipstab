"""
shipstab.core.hull
==================
Tekne geometrisini ofset tablosundan okur; hacim, alan ve atalet momenti
hesaplarını Simpson (ya da Trapezoidal) kuralıyla gerçekleştirir.

Ofset Tablosu Formatı
---------------------
offsets: {
    station_x: {
        waterline_z: half_breadth_y,
        ...
    },
    ...
}
Tüm değerler metre cinsinden, simetrik tekne varsayılır (yarı-genişlik).

Koordinat Sistemi
-----------------
    x  → gemi ekseninde, kıçtan (AP) ileriye (FP)
    y  → merkez hattan bordaya
    z  → köşeden (keel) yukarıya
"""

from __future__ import annotations
import numpy as np
from scipy import integrate, interpolate
from typing import Dict, List, Optional, Tuple


class Hull:
    """
    Tekne geometrisini temsil eder.

    Parameters
    ----------
    offsets : dict
        {station_x: {waterline_z: half_breadth_y}} formatında ofset tablosu.
    LBP : float
        Perpendiküller arası uzunluk (m). Verilmezse istasyonlardan hesaplanır.
    rho : float
        Sıvı yoğunluğu (t/m³). Varsayılan: 1.025 (deniz suyu).
    """

    def __init__(
        self,
        offsets: Dict[float, Dict[float, float]],
        LBP: Optional[float] = None,
        rho: float = 1.025,
    ):
        if not offsets:
            raise ValueError("Ofset tablosu boş olamaz.")

        self.offsets = offsets
        self.rho = rho

        # İstasyon ve su hattı listelerini sırala
        self._stations: List[float] = sorted(offsets.keys())
        # Tüm su hatlarının birleşimi (farklı istasyonlarda farklı WL olabilir)
        all_wl = set()
        for st_data in offsets.values():
            all_wl.update(st_data.keys())
        self._waterlines: List[float] = sorted(all_wl)

        self.LBP = LBP if LBP is not None else (
            self._stations[-1] - self._stations[0]
        )

        # İnterpolasyon yüzeyini önceden hesapla (hız için)
        self._build_interpolator()

    # ------------------------------------------------------------------
    # İç yardımcılar
    # ------------------------------------------------------------------

    def _build_interpolator(self) -> None:
        """
        2-D bilinear interpolatör oluşturur: f(station, waterline) → half_breadth
        """
        st_arr = np.array(self._stations)
        wl_arr = np.array(self._waterlines)

        grid = np.zeros((len(st_arr), len(wl_arr)))
        for i, st in enumerate(st_arr):
            st_data = self.offsets[st]
            wls = np.array(sorted(st_data.keys()))
            hbs = np.array([st_data[w] for w in wls])
            for j, wl in enumerate(wl_arr):
                grid[i, j] = float(np.interp(wl, wls, hbs))

        self._interp2d = interpolate.RegularGridInterpolator(
            (st_arr, wl_arr),
            grid,
            method="linear",
            bounds_error=False,
            fill_value=0.0,
        )

    def half_breadth(self, station: float, waterline: float) -> float:
        """Belirli bir istasyon ve su hattındaki yarı-genişliği döndürür (m)."""
        result = self._interp2d([[station, waterline]])
        # Scipy sürümüne göre skalar veya dizi dönebilir
        val = result.flat[0] if hasattr(result, "flat") else float(result)
        return float(val)

    # ------------------------------------------------------------------
    # Su Hattı Alanı (Aw)
    # ------------------------------------------------------------------

    def waterplane_area(self, draft: float, n_stations: int = 100) -> float:
        """
        Belirtilen draftta su hattı alanını hesaplar.

        Aw = 2 ∫ y(x) dx   (boyunca Simpson)

        Parameters
        ----------
        draft : float
            Su çekimi (m).
        n_stations : int
            Entegrasyon için kullanılacak ara istasyon sayısı.

        Returns
        -------
        float
            Su hattı alanı (m²).
        """
        xs = np.linspace(self._stations[0], self._stations[-1], n_stations)
        hb = np.array([self.half_breadth(x, draft) for x in xs])
        return 2.0 * float(integrate.simpson(hb, x=xs))

    # ------------------------------------------------------------------
    # Su Hattı Atalet Momenti (I)
    # ------------------------------------------------------------------

    def waterplane_inertia(
        self,
        draft: float,
        n_stations: int = 100,
    ) -> Tuple[float, float]:
        """
        Merkez hatta ve enine eksene göre su hattı atalet momentlerini hesaplar.

        I_L  = (2/3) ∫ y³ dx        (boyuna — BM₁ için)
        I_T  = 2 ∫ y (x - LCF)² dx  (enine — GM_L için)

        Returns
        -------
        (I_L, I_T) : tuple of float
            Boyuna ve enine atalet momentleri (m⁴).
        """
        xs = np.linspace(self._stations[0], self._stations[-1], n_stations)
        hb = np.array([self.half_breadth(x, draft) for x in xs])

        # Boyuna atalet momenti (merkez hat etrafında)
        I_L = (2.0 / 3.0) * float(integrate.simpson(hb**3, x=xs))

        # Su hattı ağırlık merkezi (LCF)
        Aw = 2.0 * float(integrate.simpson(hb, x=xs))
        LCF = (2.0 * float(integrate.simpson(hb * xs, x=xs))) / Aw if Aw > 0 else 0.0

        # Enine atalet momenti (LCF etrafında)
        I_T = 2.0 * float(integrate.simpson(hb * (xs - LCF) ** 2, x=xs))

        return I_L, I_T

    def LCF(self, draft: float, n_stations: int = 100) -> float:
        """Su hattı alan merkezinin köşeye göre konumu (m, kıçtan ileriye)."""
        xs = np.linspace(self._stations[0], self._stations[-1], n_stations)
        hb = np.array([self.half_breadth(x, draft) for x in xs])
        Aw = 2.0 * float(integrate.simpson(hb, x=xs))
        if Aw == 0:
            return 0.0
        return (2.0 * float(integrate.simpson(hb * xs, x=xs))) / Aw

    # ------------------------------------------------------------------
    # Yerinden Etme Hacmi (∇)
    # ------------------------------------------------------------------

    def volume_of_displacement(
        self,
        draft: float,
        n_wl: int = 50,
        n_stations: int = 100,
    ) -> float:
        """
        Belirtilen draftta yerinden etme hacmini hesaplar.

        ∇ = ∫₀ᵀ Aw(z) dz

        Parameters
        ----------
        draft : float
            Su çekimi (m).
        n_wl : int
            Dikey entegrasyon adımı.

        Returns
        -------
        float
            Hacim (m³).
        """
        zs = np.linspace(0.0, draft, n_wl)
        areas = np.array([self.waterplane_area(z, n_stations) for z in zs])
        return float(integrate.simpson(areas, x=zs))

    # ------------------------------------------------------------------
    # LCB (Boyuna Şamandıra Merkezi)
    # ------------------------------------------------------------------

    def LCB(
        self,
        draft: float,
        n_wl: int = 50,
        n_stations: int = 100,
    ) -> float:
        """
        Boyuna şamandıra merkezinin kıçtan mesafesi (m).

        LCB = (1/∇) ∫₀ᵀ Aw(z) · LCF(z) dz
        """
        zs = np.linspace(0.0, draft, n_wl)
        moments = np.array(
            [self.waterplane_area(z, n_stations) * self.LCF(z, n_stations)
             for z in zs]
        )
        V = self.volume_of_displacement(draft, n_wl, n_stations)
        if V == 0:
            return 0.0
        return float(integrate.simpson(moments, x=zs)) / V

    # ------------------------------------------------------------------
    # KB (Şamandıra Merkezi Yüksekliği)
    # ------------------------------------------------------------------

    def KB(
        self,
        draft: float,
        n_wl: int = 50,
        n_stations: int = 100,
    ) -> float:
        """
        Şamandıra merkezinin köşeden yüksekliği (m).

        KB = (1/∇) ∫₀ᵀ Aw(z) · z dz
        """
        zs = np.linspace(0.0, draft, n_wl)
        areas = np.array([self.waterplane_area(z, n_stations) for z in zs])
        V = self.volume_of_displacement(draft, n_wl, n_stations)
        if V == 0:
            return 0.0
        return float(integrate.simpson(areas * zs, x=zs)) / V

    # ------------------------------------------------------------------
    # Blok Katsayıları
    # ------------------------------------------------------------------

    def Cb(self, draft: float) -> float:
        """Blok katsayısı (Cb = ∇ / (L·B·T))."""
        B = self._max_breadth(draft)
        V = self.volume_of_displacement(draft)
        denom = self.LBP * B * draft
        return V / denom if denom > 0 else 0.0

    def Cw(self, draft: float) -> float:
        """Su hattı form katsayısı (Cw = Aw / (L·B))."""
        B = self._max_breadth(draft)
        Aw = self.waterplane_area(draft)
        denom = self.LBP * B
        return Aw / denom if denom > 0 else 0.0

    def _max_breadth(self, draft: float) -> float:
        """Draft'ta maksimum tekne genişliği (m)."""
        breadths = [2.0 * self.half_breadth(st, draft) for st in self._stations]
        return max(breadths) if breadths else 0.0

    # ------------------------------------------------------------------
    # Temsil
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        return (
            f"Hull(LBP={self.LBP:.1f}m, "
            f"stations={len(self._stations)}, "
            f"waterlines={len(self._waterlines)})"
        )
