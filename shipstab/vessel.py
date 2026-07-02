"""
shipstab.vessel
===============
Ana Vessel (Gemi) Sınıfı

Tüm alt modülleri bir araya getirir; kullanıcının tek bir nesne üzerinden
tüm stabilite, trim ve yükleme hesaplarına erişmesini sağlar.

Temel İş Akışı
--------------
1. Hull oluştur (ofset tablosu)
2. Vessel oluştur
3. LoadCase veya doğrudan KG + draft belirle
4. Stabilite, trim ve kriterleri hesapla
5. Rapor al
"""

from __future__ import annotations
import numpy as np
from typing import Dict, List, Optional, Union

from shipstab.core.hull import Hull
from shipstab.core.hydrostatics import Hydrostatics
from shipstab.loading.tank import Tank
from shipstab.loading.cargo import CargoItem
from shipstab.loading.loadcase import LoadCase, LightShipData


class Vessel:
    """
    Bir gemiyi temsil eden ana sınıf.

    Parameters
    ----------
    name : str
        Gemi adı.
    hull : Hull
        Tekne geometrisi nesnesi.
    rho : float
        Deniz suyu yoğunluğu (t/m³).

    Attributes
    ----------
    draft          : float — Mevcut ortalama su çekimi (m)
    KG             : float — Düzeltilmiş ağırlık merkezi yüksekliği (m, FSC dahil)
    LCG            : float — Boyuna ağırlık merkezi (m, kıçtan)
    TCG            : float — Enine ağırlık merkezi (m, + sancak)
    windage_area   : float — Rüzgar alanı (m²) [isteğe bağlı]
    windage_lever  : float — Rüzgar kaldıraç kolu (m) [isteğe bağlı]
    B              : float — Tekne maksimum eni (m) [isteğe bağlı, salınım periyodu için]
    """

    def __init__(
        self,
        name  : str,
        hull  : Hull,
        rho   : float = 1.025,
    ):
        self.name = name
        self.hull = hull
        self.rho  = rho

        # Hidrostatik hesap motoru
        self.hydrostatics = Hydrostatics(hull, rho=rho)

        # Mevcut yükleme durumu parametreleri
        self._draft : float = 0.0
        self._KG    : float = 0.0
        self._LCG   : Optional[float] = None
        self._TCG   : float = 0.0
        self._FSC   : float = 0.0   # Serbest yüzey düzeltmesi (m)
        self._FSM   : float = 0.0   # Toplam serbest yüzey momenti (t·m)

        # İsteğe bağlı parametreler
        self.windage_area   : Optional[float] = None
        self.windage_lever  : Optional[float] = None
        self.B              : Optional[float] = None   # Tekne eni (salınım için)

        # Aktif yükleme durumu
        self._load_case : Optional[LoadCase] = None

        # Hidrostatik tabloyu ön-hesapla
        self._hydro_ready = False

    # ------------------------------------------------------------------
    # Hidrostatik Tablo
    # ------------------------------------------------------------------

    def prepare_hydrostatics(
        self,
        draft_min: float = 0.5,
        draft_max: Optional[float] = None,
        step: float = 0.25,
    ) -> "Vessel":
        """
        Hidrostatik tabloyu ön-hesaplar (hız için önerilir).
        Fluent API: döndürdüğü Vessel nesnesi üzerinde zincirleme çağrı yapılabilir.
        """
        self.hydrostatics.generate_table(
            draft_min=draft_min,
            draft_max=draft_max,
            step=step,
        )
        self._hydro_ready = True
        return self

    # ------------------------------------------------------------------
    # Draft & KG Belirleme
    # ------------------------------------------------------------------

    def set_draft(self, draft: float) -> "Vessel":
        """Mevcut su çekimini ayarlar."""
        if draft <= 0:
            raise ValueError(f"Draft pozitif olmalıdır: {draft}")
        self._draft = draft
        return self

    def set_KG(self, KG: float, FSC: float = 0.0) -> "Vessel":
        """
        Ağırlık merkezini ve serbest yüzey düzeltmesini ayarlar.

        Parameters
        ----------
        KG  : float — Köşeden ağırlık merkezi yüksekliği (m), FSC dahil değil.
        FSC : float — Serbest yüzey düzeltmesi (m).
        """
        self._KG  = KG
        self._FSC = FSC
        return self

    def set_LCG(self, LCG: float) -> "Vessel":
        """Boyuna ağırlık merkezini ayarlar."""
        self._LCG = LCG
        return self

    def set_TCG(self, TCG: float) -> "Vessel":
        """Enine ağırlık merkezini ayarlar (+ sancak)."""
        self._TCG = TCG
        return self

    # ------------------------------------------------------------------
    # LoadCase'den Otomatik Güncelleme
    # ------------------------------------------------------------------

    def apply_load_case(self, load_case: LoadCase) -> "Vessel":
        """
        Bir LoadCase nesnesinden draft, KG, LCG, TCG ve FSC değerlerini
        otomatik olarak alır ve Vessel'a uygular.

        Parameters
        ----------
        load_case : LoadCase

        Returns
        -------
        Vessel (fluent)
        """
        calc = load_case.calculate()
        Delta = calc["total_displacement"]

        # Deplasmanı drafta çevir
        if not self._hydro_ready:
            self.prepare_hydrostatics()

        new_draft = self.hydrostatics.draft_from_displacement(Delta)
        self._draft = new_draft
        self._KG    = calc["KG_solid"]
        self._FSC   = calc["FSC"]
        self._FSM   = calc["total_FSM"]
        self._LCG   = calc["LCG"]
        self._TCG   = calc["TCG"]
        self._load_case = load_case
        return self

    # ------------------------------------------------------------------
    # Özellikler (Properties)
    # ------------------------------------------------------------------

    @property
    def draft(self) -> float:
        """Mevcut su çekimi (m)."""
        return self._draft

    @property
    def KG(self) -> float:
        """
        Düzeltilmiş ağırlık merkezi (m).
        KG = KG_solid + FSC
        """
        return self._KG + self._FSC

    @property
    def LCG(self) -> float:
        """Boyuna ağırlık merkezi (m). Tanımlanmamışsa LCB kullanılır."""
        if self._LCG is not None:
            return self._LCG
        return self.hull.LCB(self._draft)

    @property
    def TCG(self) -> float:
        """Enine ağırlık merkezi (m)."""
        return self._TCG

    @property
    def free_surface_correction(self) -> float:
        """Toplam serbest yüzey düzeltmesi (m)."""
        return self._FSC

    @property
    def GM(self) -> float:
        """Enine metasantr yüksekliği GM (m)."""
        KM = self.hydrostatics.KM(self._draft)
        return KM - self.KG

    @property
    def displacement(self) -> float:
        """Mevcut drafttaki deplasman (t)."""
        return self.hydrostatics.displacement(self._draft)

    # ------------------------------------------------------------------
    # Stabilite Nesnelerine Kolay Erişim
    # ------------------------------------------------------------------

    @property
    def intact_stability(self):
        """IntactStability nesnesi."""
        from shipstab.stability.intact import IntactStability
        return IntactStability(self)

    @property
    def trim_calculator(self):
        """TrimCalculator nesnesi."""
        from shipstab.trim.trim import TrimCalculator
        return TrimCalculator(self)

    # ------------------------------------------------------------------
    # Stabilite Kontrolü — Hepsi Bir Arada
    # ------------------------------------------------------------------

    def check_stability(self, verbose: bool = True) -> Dict:
        """
        Tüm IMO kriterlerini değerlendirir.

        Parameters
        ----------
        verbose : bool
            True ise konsola yazdırır.

        Returns
        -------
        dict
            Kriter sonuçları.
        """
        from shipstab.stability.intact import IntactStability
        from shipstab.stability.criteria import IMOCriteria

        st     = IntactStability(self)
        crit   = IMOCriteria(st)
        report = crit.check_all()

        if verbose:
            report.print()

        return report.to_dict()

    # ------------------------------------------------------------------
    # Trim Özeti
    # ------------------------------------------------------------------

    def trim_summary(self, verbose: bool = True) -> Dict:
        """Trim ve list özetini döndürür."""
        tc = self.trim_calculator
        s  = tc.full_summary()
        if verbose:
            tc.print_summary()
        return s

    # ------------------------------------------------------------------
    # Temsil
    # ------------------------------------------------------------------

    def __repr__(self) -> str:
        return (
            f"Vessel({self.name!r}, "
            f"draft={self._draft:.2f}m, "
            f"KG={self.KG:.3f}m, "
            f"GM={self.GM:.3f}m)"
        )
