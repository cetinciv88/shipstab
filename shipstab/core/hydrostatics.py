"""
shipstab.core.hydrostatics
==========================
Hull nesnesinden hidrostatik eğrileri hesaplar ve tablo üretir.

Hesaplanan Değerler
-------------------
    Displacement (Δ)   : Deplasman (t)
    Volume (∇)         : Yerinden etme hacmi (m³)
    KB                 : Şamandıra merkezi yüksekliği (m)
    BM                 : Metasantr yarıçapı (m)
    KM                 : Metasantr yüksekliği (m)
    LCB                : Boyuna şamandıra merkezi (m, kıçtan)
    LCF                : Boyuna su hattı merkezi (m, kıçtan)
    TPC                : Ton Per Centimetre (t/cm)
    MTC                : Moment to Change Trim 1 cm (t·m/cm)
    Aw                 : Su hattı alanı (m²)
    Cb                 : Blok katsayısı
    Cw                 : Su hattı form katsayısı
"""

from __future__ import annotations
import numpy as np
from typing import Dict, List, Optional, Tuple
from scipy import interpolate
from shipstab.core.hull import Hull


class Hydrostatics:
    """
    Bir Hull nesnesinden tam hidrostatik tabloyu hesaplar.

    Parameters
    ----------
    hull : Hull
        İlişkili tekne geometrisi.
    rho : float
        Deniz suyu yoğunluğu (t/m³). Varsayılan: 1.025
    g : float
        Yerçekimi ivmesi (m/s²). Varsayılan: 9.80665
    """

    def __init__(self, hull: Hull, rho: float = 1.025, g: float = 9.80665):
        self.hull = hull
        self.rho = rho
        self.g = g
        self._table: Optional[Dict[float, Dict[str, float]]] = None
        self._interpolators: Dict[str, interpolate.interp1d] = {}

    # ------------------------------------------------------------------
    # Tek Draft için Hesaplamalar
    # ------------------------------------------------------------------

    def at_draft(self, draft: float) -> Dict[str, float]:
        """
        Belirli bir draft için tüm hidrostatik değerleri hesaplar.

        Parameters
        ----------
        draft : float
            Su çekimi (m). Sıfırdan büyük olmalıdır.

        Returns
        -------
        dict
            Hidrostatik değerler sözlüğü.
        """
        if draft <= 0:
            raise ValueError(f"Draft sıfırdan büyük olmalıdır, alınan: {draft}")

        hull = self.hull
        V = hull.volume_of_displacement(draft)
        Aw = hull.waterplane_area(draft)
        KB = hull.KB(draft)
        LCB = hull.LCB(draft)
        LCF = hull.LCF(draft)
        I_L, I_T = hull.waterplane_inertia(draft)

        BM   = I_L / V  if V > 0 else 0.0
        BML  = I_T / V  if V > 0 else 0.0  # Boyuna BM
        KM   = KB + BM
        KML  = KB + BML

        Delta = V * self.rho           # Deplasman (t)
        TPC   = (Aw * self.rho) / 100  # t/cm
        MTC   = (Delta * hull.LBP / (100 * KML)) if KML > 0 else 0.0

        Cb = hull.Cb(draft)
        Cw = hull.Cw(draft)

        return {
            "draft"      : round(draft, 4),
            "Displacement": round(Delta, 3),
            "Volume"     : round(V, 3),
            "Aw"         : round(Aw, 3),
            "KB"         : round(KB, 4),
            "BM"         : round(BM, 4),
            "KM"         : round(KM, 4),
            "BML"        : round(BML, 4),
            "KML"        : round(KML, 4),
            "LCB"        : round(LCB, 4),
            "LCF"        : round(LCF, 4),
            "TPC"        : round(TPC, 4),
            "MTC"        : round(MTC, 4),
            "Cb"         : round(Cb, 4),
            "Cw"         : round(Cw, 4),
        }

    # ------------------------------------------------------------------
    # Tablo Üretimi
    # ------------------------------------------------------------------

    def generate_table(
        self,
        drafts: Optional[List[float]] = None,
        draft_min: float = 0.5,
        draft_max: Optional[float] = None,
        step: float = 0.25,
    ) -> Dict[float, Dict[str, float]]:
        """
        Birden fazla draft için hidrostatik tablo üretir.

        Parameters
        ----------
        drafts : list, optional
            Hesaplanacak draft değerleri. Verilmezse aralık kullanılır.
        draft_min : float
            Minimum draft (m).
        draft_max : float, optional
            Maksimum draft (m). Verilmezse en yüksek su hattı kullanılır.
        step : float
            Draft adımı (m).

        Returns
        -------
        dict
            {draft: {parametre: değer}} formatında tablo.
        """
        if drafts is None:
            if draft_max is None:
                draft_max = max(self.hull._waterlines) * 0.95
            drafts = list(np.arange(draft_min, draft_max + step / 2, step))

        table = {}
        for d in drafts:
            try:
                table[round(d, 4)] = self.at_draft(d)
            except Exception as e:
                print(f"  [UYARI] draft={d:.3f}m hesaplanamadı: {e}")

        self._table = table
        self._build_interpolators(table)
        return table

    def _build_interpolators(
        self, table: Dict[float, Dict[str, float]]
    ) -> None:
        """Tablo verilerinden 1-D interpolatörler oluşturur."""
        drafts = np.array(sorted(table.keys()))
        if len(drafts) < 2:
            return

        params = list(next(iter(table.values())).keys())
        for param in params:
            values = np.array([table[d][param] for d in drafts])
            self._interpolators[param] = interpolate.interp1d(
                drafts, values,
                kind="linear",
                bounds_error=False,
                fill_value=(values[0], values[-1]),
            )

    # ------------------------------------------------------------------
    # İnterpolasyon ile Değer Sorgulama
    # ------------------------------------------------------------------

    def interpolate(self, param: str, draft: float) -> float:
        """
        Tabloya dayalı interpolasyon ile istenen parametreyi döndürür.

        Tablo henüz oluşturulmamışsa otomatik hesaplanır.

        Parameters
        ----------
        param : str
            Parametre adı ('KM', 'TPC', 'Displacement', vb.)
        draft : float
            Su çekimi (m).

        Returns
        -------
        float
        """
        if not self._interpolators:
            self.generate_table()

        if param not in self._interpolators:
            raise KeyError(
                f"'{param}' interpolatörde bulunamadı. "
                f"Mevcut: {list(self._interpolators.keys())}"
            )
        return float(self._interpolators[param](draft))

    def KM(self, draft: float) -> float:
        """Metasantr yüksekliği KM (m) — interpolasyon ile."""
        if self._interpolators:
            return self.interpolate("KM", draft)
        return self.at_draft(draft)["KM"]

    def TPC(self, draft: float) -> float:
        """Ton Per Centimetre — interpolasyon ile."""
        if self._interpolators:
            return self.interpolate("TPC", draft)
        return self.at_draft(draft)["TPC"]

    def displacement(self, draft: float) -> float:
        """Deplasman (t) — interpolasyon ile."""
        if self._interpolators:
            return self.interpolate("Displacement", draft)
        return self.at_draft(draft)["Displacement"]

    def draft_from_displacement(self, displacement: float) -> float:
        """
        Verilen deplasmana karşılık gelen drafti döndürür (ters interpolasyon).

        Parameters
        ----------
        displacement : float
            Hedef deplasman (t).

        Returns
        -------
        float
            Draft (m).
        """
        if not self._interpolators:
            self.generate_table()

        drafts = np.array(sorted(self._table.keys()))
        disps  = np.array([self._table[d]["Displacement"] for d in drafts])

        interp = interpolate.interp1d(
            disps, drafts,
            kind="linear",
            bounds_error=False,
            fill_value=(drafts[0], drafts[-1]),
        )
        return float(interp(displacement))

    # ------------------------------------------------------------------
    # Tabloyu Yazdır
    # ------------------------------------------------------------------

    def print_table(self) -> None:
        """Hidrostatik tabloyu konsola düzenli şekilde yazdırır."""
        if self._table is None:
            self.generate_table()

        header = (
            f"{'Draft':>8} {'Displ':>10} {'KB':>8} {'BM':>8} "
            f"{'KM':>8} {'TPC':>8} {'MTC':>10} {'LCB':>10} {'LCF':>10} "
            f"{'Cb':>7} {'Cw':>7}"
        )
        sep = "-" * len(header)
        print(sep)
        print(" HIDROSTATIK TABLO")
        print(
            f"{'Draft':>8} {'Displ(t)':>10} {'KB(m)':>8} {'BM(m)':>8} "
            f"{'KM(m)':>8} {'TPC':>8} {'MTC':>10} {'LCB(m)':>10} "
            f"{'LCF(m)':>10} {'Cb':>7} {'Cw':>7}"
        )
        print(sep)
        for d in sorted(self._table.keys()):
            r = self._table[d]
            print(
                f"{d:>8.3f} {r['Displacement']:>10.2f} "
                f"{r['KB']:>8.4f} {r['BM']:>8.4f} "
                f"{r['KM']:>8.4f} {r['TPC']:>8.4f} "
                f"{r['MTC']:>10.4f} {r['LCB']:>10.4f} "
                f"{r['LCF']:>10.4f} {r['Cb']:>7.4f} {r['Cw']:>7.4f}"
            )
        print(sep)

    def __repr__(self) -> str:
        n = len(self._table) if self._table else 0
        return f"Hydrostatics(hull={self.hull!r}, table_rows={n})"
