"""
shipstab.reports.report
========================
Görselleştirme ve Rapor Üretimi

Üretilen Çıktılar
-----------------
    1. GZ Eğrisi grafiği (matplotlib)
    2. Hidrostatik tablo (konsol / CSV)
    3. Yükleme durumu tablosu
    4. IMO kriterleri özet tablosu
    5. Tam PDF rapor (reportlab mevcutsa)
"""

from __future__ import annotations
import os
from typing import TYPE_CHECKING, Dict, List, Optional, Tuple

if TYPE_CHECKING:
    from shipstab.vessel import Vessel


class StabilityReport:
    """
    Stabilite raporu üretici.

    Parameters
    ----------
    vessel : Vessel
        Rapor üretilecek gemi nesnesi.
    """

    def __init__(self, vessel: "Vessel"):
        self.vessel = vessel

    # ------------------------------------------------------------------
    # GZ Eğrisi Grafiği
    # ------------------------------------------------------------------

    def plot_GZ_curve(
        self,
        angles: Optional[List[float]] = None,
        show_criteria: bool = True,
        title: Optional[str] = None,
        save_path: Optional[str] = None,
        ax=None,
    ):
        """
        GZ eğrisini çizer.

        Parameters
        ----------
        angles : list, optional
            Çizilecek açılar (derece).
        show_criteria : bool
            IMO kriter çizgilerini göster.
        title : str, optional
            Grafik başlığı.
        save_path : str, optional
            Kayıt yolu (örn. "gz_curve.png").
        ax : matplotlib.Axes, optional
            Mevcut bir eksen kullanılacaksa.

        Returns
        -------
        matplotlib.Figure
        """
        try:
            import matplotlib.pyplot as plt
            import matplotlib.patches as mpatches
            import numpy as np
            from scipy import integrate
        except ImportError:
            raise ImportError(
                "Grafik için matplotlib gereklidir: pip install matplotlib"
            )

        from shipstab.stability.intact import IntactStability

        if angles is None:
            angles = list(range(0, 91, 5))

        st = IntactStability(self.vessel)
        heels, gz_vals = st.GZ_curve(angles)
        gz_arr  = np.array(gz_vals)
        hl_arr  = np.array(heels)

        if ax is None:
            fig, ax = plt.subplots(figsize=(11, 6))
        else:
            fig = ax.get_figure()

        # Ana GZ eğrisi
        ax.plot(hl_arr, gz_arr, "b-o", linewidth=2.5,
                markersize=4, label="GZ Eğrisi", zorder=5)

        # Sıfır çizgisi
        ax.axhline(0, color="gray", linewidth=0.8, linestyle="--")

        if show_criteria:
            # IMO minimum GZ çizgisi (0.20 m)
            ax.axhline(0.20, color="red", linewidth=1.5,
                       linestyle="--", label="IMO Min GZ = 0.20 m", alpha=0.8)

            # IMO minimum GZmax açısı (25°)
            ax.axvline(25.0, color="green", linewidth=1.5,
                       linestyle="--", label="IMO Min θ(GZmax) = 25°", alpha=0.8)

            # 30° ve 40° dikey çizgiler
            ax.axvline(30.0, color="orange", linewidth=1.0,
                       linestyle=":", alpha=0.6)
            ax.axvline(40.0, color="orange", linewidth=1.0,
                       linestyle=":", alpha=0.6)
            ax.text(30.5, ax.get_ylim()[0] * 0.95 if ax.get_ylim()[0] < 0 else 0.01,
                    "30°", color="orange", fontsize=8)
            ax.text(40.5, ax.get_ylim()[0] * 0.95 if ax.get_ylim()[0] < 0 else 0.01,
                    "40°", color="orange", fontsize=8)

            # Alan taraması (0→40°)
            mask_0_40 = hl_arr <= 40.0
            ax.fill_between(
                hl_arr[mask_0_40], 0, gz_arr[mask_0_40],
                where=gz_arr[mask_0_40] > 0,
                alpha=0.15, color="blue",
                label=f"e(0→40°) = {st.dynamic_stability_area(0,40):.4f} m·rad"
            )

        # Maksimum GZ noktası
        angle_max, gz_max = st.angle_of_maximum_GZ()
        ax.annotate(
            f"GZ_max = {gz_max:.3f} m\n@ {angle_max:.1f}°",
            xy=(angle_max, gz_max),
            xytext=(angle_max + 5, gz_max + 0.05),
            fontsize=9,
            arrowprops=dict(arrowstyle="->", color="navy", lw=1.5),
            color="navy",
        )

        # AVS (Vanishing Stability Angle)
        avs = st.angle_of_vanishing_stability()
        if avs < 90.0:
            ax.axvline(avs, color="purple", linewidth=1.2,
                       linestyle="-.", alpha=0.7,
                       label=f"AVS = {avs:.1f}°")

        # GM değeri
        GM = st.GM
        ax.annotate(
            f"GM = {GM:.3f} m",
            xy=(0, 0), xytext=(2, 0.02),
            fontsize=9, color="darkblue",
        )

        ax.set_xlabel("Yatma Açısı φ (°)", fontsize=11)
        ax.set_ylabel("Düzeltici Kol GZ (m)", fontsize=11)
        ax.set_title(
            title or f"{self.vessel.name} — Sağlam Stabilite GZ Eğrisi\n"
                     f"Draft = {self.vessel.draft:.2f} m, "
                     f"KG = {self.vessel.KG:.3f} m, "
                     f"Δ = {self.vessel.displacement:.1f} t",
            fontsize=11,
        )
        ax.legend(loc="upper right", fontsize=8)
        ax.grid(True, alpha=0.3)
        ax.set_xlim(0, 90)

        plt.tight_layout()

        if save_path:
            fig.savefig(save_path, dpi=150, bbox_inches="tight")
            print(f"  Grafik kaydedildi: {save_path}")

        return fig

    # ------------------------------------------------------------------
    # Hidrostatik Tablo Grafiği
    # ------------------------------------------------------------------

    def plot_hydrostatic_curves(
        self,
        save_path: Optional[str] = None,
    ):
        """
        Hidrostatik eğrilerini çizer (KB, KM, TPC, MTC, Displacement).
        """
        try:
            import matplotlib.pyplot as plt
        except ImportError:
            raise ImportError("pip install matplotlib")

        hydro = self.vessel.hydrostatics
        if not hydro._table:
            hydro.generate_table()

        table  = hydro._table
        drafts = sorted(table.keys())

        fig, axes = plt.subplots(2, 3, figsize=(16, 10))
        fig.suptitle(
            f"{self.vessel.name} — Hidrostatik Eğriler",
            fontsize=13, fontweight="bold"
        )

        params = [
            ("Displacement", "Deplasman (t)",      "navy"),
            ("KM",           "KM (m)",              "royalblue"),
            ("KB",           "KB (m)",              "seagreen"),
            ("TPC",          "TPC (t/cm)",          "darkorange"),
            ("MTC",          "MTC (t·m/cm)",        "crimson"),
            ("Cb",           "Blok Katsayısı Cb",   "purple"),
        ]

        for ax, (param, ylabel, color) in zip(axes.flatten(), params):
            vals = [table[d][param] for d in drafts]
            ax.plot(drafts, vals, "-o", color=color, linewidth=2, markersize=3)
            ax.set_xlabel("Draft (m)", fontsize=9)
            ax.set_ylabel(ylabel, fontsize=9)
            ax.set_title(ylabel, fontsize=9)
            ax.grid(True, alpha=0.3)

        plt.tight_layout()
        if save_path:
            fig.savefig(save_path, dpi=150, bbox_inches="tight")
            print(f"  Hidrostatik grafik kaydedildi: {save_path}")

        return fig

    # ------------------------------------------------------------------
    # IMO Özet Tablosu
    # ------------------------------------------------------------------

    def print_stability_summary(self) -> None:
        """Tüm stabilite özetini konsola yazdırır."""
        from shipstab.stability.intact import IntactStability
        from shipstab.stability.criteria import IMOCriteria
        from shipstab.trim.trim import TrimCalculator

        print("\n")
        print("╔" + "═" * 63 + "╗")
        print(f"║  GEMİ: {self.vessel.name:<55}║")
        print("╠" + "═" * 63 + "╣")

        hydro_data = self.vessel.hydrostatics.at_draft(self.vessel.draft)
        print(f"║  {'Draft':<30} {self.vessel.draft:>10.3f} m            ║")
        print(f"║  {'Deplasman':<30} {self.vessel.displacement:>10.2f} t            ║")
        print(f"║  {'KG (düzeltilmiş)':<30} {self.vessel.KG:>10.4f} m            ║")
        print(f"║  {'KM':<30} {hydro_data['KM']:>10.4f} m            ║")
        print(f"║  {'GM':<30} {self.vessel.GM:>10.4f} m            ║")
        print(f"║  {'Serbest Yüzey Düzeltmesi':<30} {self.vessel.free_surface_correction:>10.4f} m            ║")
        print(f"║  {'TPC':<30} {hydro_data['TPC']:>10.4f} t/cm         ║")
        print(f"║  {'LCB':<30} {hydro_data['LCB']:>10.4f} m            ║")
        print(f"║  {'LCG':<30} {self.vessel.LCG:>10.4f} m            ║")
        print("╠" + "═" * 63 + "╣")

        # Trim
        tc = TrimCalculator(self.vessel)
        d  = tc.draughts()
        la = tc.list_angle()
        print(f"║  {'Kıç Drafti (AP)':<30} {d['T_AP']:>10.3f} m            ║")
        print(f"║  {'Baş Drafti (FP)':<30} {d['T_FP']:>10.3f} m            ║")
        print(f"║  {'Trim':<30} {d['trim']:>+10.4f} m            ║")
        print(f"║  {'List':<30} {la:>+10.3f} °            ║")
        print("╠" + "═" * 63 + "╣")

        # GZ özet
        st = IntactStability(self.vessel)
        sm = st.summary()
        print(f"║  {'GZ Maks':<30} {sm['GZ_max']:>10.4f} m            ║")
        print(f"║  {'θ(GZ_max)':<30} {sm['angle_GZ_max_deg']:>10.2f} °            ║")
        print(f"║  {'AVS':<30} {sm['angle_vanishing_deg']:>10.2f} °            ║")
        print(f"║  {'e(0→30°)':<30} {sm['e_0_30']:>10.5f} m·rad        ║")
        print(f"║  {'e(0→40°)':<30} {sm['e_0_40']:>10.5f} m·rad        ║")
        print(f"║  {'e(30→40°)':<30} {sm['e_30_40']:>10.5f} m·rad        ║")
        print("╠" + "═" * 63 + "╣")

        # IMO Kriterler
        crit   = IMOCriteria(st)
        report = crit.check_all()
        all_ok = report.all_passed
        verdict = "✅ TÜM KRİTERLER SAĞLANDI" if all_ok else "❌ KRİTER(LER) SAĞLANAMADI"
        print(f"║  IMO IS Code 2008: {verdict:<44}║")
        print("╚" + "═" * 63 + "╝")

    # ------------------------------------------------------------------
    # CSV Export
    # ------------------------------------------------------------------

    def export_hydrostatic_csv(self, path: str) -> None:
        """Hidrostatik tabloyu CSV olarak kaydeder."""
        hydro = self.vessel.hydrostatics
        if not hydro._table:
            hydro.generate_table()

        import csv
        table  = hydro._table
        drafts = sorted(table.keys())
        if not drafts:
            print("Tablo boş.")
            return

        fieldnames = list(table[drafts[0]].keys())
        with open(path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for d in drafts:
                writer.writerow(table[d])
        print(f"  CSV kaydedildi: {path}")

    # ------------------------------------------------------------------
    # GZ Değerlerini CSV'ye Aktar
    # ------------------------------------------------------------------

    def export_GZ_csv(self, path: str, angles: Optional[List[float]] = None) -> None:
        """GZ eğrisi değerlerini CSV olarak kaydeder."""
        from shipstab.stability.intact import IntactStability
        import csv

        if angles is None:
            angles = list(range(0, 91, 5))

        st = IntactStability(self.vessel)
        heels, gz_vals = st.GZ_curve(angles)

        with open(path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["heel_deg", "GZ_m"])
            for h, gz in zip(heels, gz_vals):
                writer.writerow([h, round(gz, 6)])
        print(f"  GZ CSV kaydedildi: {path}")

    def __repr__(self) -> str:
        return f"StabilityReport(vessel={self.vessel.name!r})"
