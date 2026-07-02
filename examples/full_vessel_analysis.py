"""
examples/full_vessel_analysis.py
=================================
Tam Gemi Stabilite Analizi Örneği

Bu script şunları gösterir:
    1. Hull oluşturma (ofset tablosundan)
    2. Hidrostatik tablo hesabı
    3. Yükleme durumu (tanklar + kargo)
    4. Sağlam stabilite analizi (GZ eğrisi)
    5. IMO IS Code 2008 kriter kontrolü
    6. Trim & list hesabı
    7. Hasar stabilitesi analizi
    8. Grafik ve CSV rapor üretimi

Çalıştırmak için:
    cd shipstab
    pip install -e ".[plot]"
    python examples/full_vessel_analysis.py
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shipstab import (
    Hull, Vessel, Tank, CargoItem, LoadCase,
    IntactStability, DamageStability, IMOCriteria,
    TrimCalculator, StabilityReport,
)
from shipstab.loading.tank import TankType
from shipstab.loading.loadcase import LightShipData
from shipstab.stability.damage import DamageCase, CompartmentGeometry
from shipstab.stability.dynamic import DynamicStability


# ══════════════════════════════════════════════════════════════════
# 1. HULL TANIMI
# ══════════════════════════════════════════════════════════════════
# MV DENIZCI — Orta boy kargo gemisi
# LBP = 110 m, B = 18 m, D = 11 m
# Ofset tablosu: {x_station: {z_waterline: y_half_breadth}}

print("=" * 60)
print("  shipstab — Tam Gemi Analizi Örneği")
print("  MV DENIZCI — 110m Genel Kargo Gemisi")
print("=" * 60)

offsets = {
    #  x      WL0    WL2    WL4    WL6    WL8    WL10   WL12
    0.0:  {0.0:0.0, 2.0:1.5, 4.0:2.8, 6.0:3.8, 8.0:4.5, 10.0:5.0, 12.0:5.3},
    11.0: {0.0:0.3, 2.0:2.8, 4.0:4.5, 6.0:5.8, 8.0:6.5, 10.0:7.0, 12.0:7.2},
    22.0: {0.0:0.8, 2.0:4.0, 4.0:6.0, 6.0:7.2, 8.0:7.8, 10.0:8.2, 12.0:8.4},
    33.0: {0.0:1.0, 2.0:5.0, 4.0:7.0, 6.0:8.0, 8.0:8.5, 10.0:8.7, 12.0:8.8},
    44.0: {0.0:1.0, 2.0:5.5, 4.0:7.5, 6.0:8.4, 8.0:8.8, 10.0:9.0, 12.0:9.0},
    55.0: {0.0:1.0, 2.0:5.5, 4.0:7.5, 6.0:8.4, 8.0:8.8, 10.0:9.0, 12.0:9.0},
    66.0: {0.0:1.0, 2.0:5.0, 4.0:7.0, 6.0:8.0, 8.0:8.5, 10.0:8.7, 12.0:8.8},
    77.0: {0.0:0.8, 2.0:4.0, 4.0:6.0, 6.0:7.2, 8.0:7.8, 10.0:8.2, 12.0:8.4},
    88.0: {0.0:0.3, 2.0:2.8, 4.0:4.5, 6.0:5.8, 8.0:6.5, 10.0:7.0, 12.0:7.2},
   110.0: {0.0:0.0, 2.0:1.5, 4.0:2.8, 6.0:3.8, 8.0:4.5, 10.0:5.0, 12.0:5.3},
}

hull = Hull(offsets, LBP=110.0)
print(f"\n✔  Hull oluşturuldu: {hull}")


# ══════════════════════════════════════════════════════════════════
# 2. VESSEL & HİDROSTATİK TABLO
# ══════════════════════════════════════════════════════════════════

vessel = Vessel("MV DENIZCI", hull, rho=1.025)
vessel.B = 18.0    # Salınım periyodu hesabı için

print("\n[1/7] Hidrostatik tablo hesaplanıyor...")
vessel.prepare_hydrostatics(draft_min=1.0, draft_max=11.0, step=0.5)
vessel.hydrostatics.print_table()


# ══════════════════════════════════════════════════════════════════
# 3. YÜKLEME DURUMU
# ══════════════════════════════════════════════════════════════════

print("\n[2/7] Yükleme durumu hazırlanıyor...")

# Gemi boş ağırlığı
lightship = LightShipData(
    displacement = 4200.0,    # t
    lcg          = 55.0,      # m kıçtan
    tcg          = 0.0,
    vcg          = 7.2,       # m köşeden (KG_LS)
)

lc = LoadCase("MV DENIZCI — Hareket Durumu (Tam Yük)", lightship)

# ---- Fuel Oil Tankları ----
lc.add_tank(Tank("FO_DB_PORT",   length=14, breadth=7, height=1.8,
                  fill_ratio=0.92, lcg=15.0, tcg=-3.5, vcg=0.9,
                  tank_type=TankType.FUEL_OIL))
lc.add_tank(Tank("FO_DB_STBD",   length=14, breadth=7, height=1.8,
                  fill_ratio=0.92, lcg=15.0, tcg=+3.5, vcg=0.9,
                  tank_type=TankType.FUEL_OIL))
lc.add_tank(Tank("FO_SETTLING",  length=6,  breadth=5, height=2.5,
                  fill_ratio=0.75, lcg=12.0, tcg=0.0,  vcg=4.0,
                  tank_type=TankType.FUEL_OIL))

# ---- Balast Tankları ----
lc.add_tank(Tank("BW_FP",        length=10, breadth=14, height=8.0,
                  fill_ratio=0.00, lcg=105.0, tcg=0.0, vcg=4.0,
                  tank_type=TankType.BALLAST))  # boş
lc.add_tank(Tank("BW_AP",        length=10, breadth=14, height=8.0,
                  fill_ratio=1.00, lcg=5.0,   tcg=0.0, vcg=4.0,
                  tank_type=TankType.BALLAST))  # tam dolu
lc.add_tank(Tank("BW_TOP_PORT",  length=22, breadth=5, height=3.0,
                  fill_ratio=0.40, lcg=45.0, tcg=-6.5, vcg=9.5,
                  tank_type=TankType.BALLAST))
lc.add_tank(Tank("BW_TOP_STBD",  length=22, breadth=5, height=3.0,
                  fill_ratio=0.40, lcg=45.0, tcg=+6.5, vcg=9.5,
                  tank_type=TankType.BALLAST))

# ---- Tatlı Su & Yağ ----
lc.add_tank(Tank("FW_MAIN",      length=8,  breadth=6, height=2.5,
                  fill_ratio=0.80, lcg=58.0, tcg=0.0, vcg=8.5,
                  tank_type=TankType.FRESH_WATER))
lc.add_tank(Tank("LO_SUMP",      length=4,  breadth=3, height=1.2,
                  fill_ratio=0.60, lcg=10.0, tcg=1.0, vcg=0.6,
                  tank_type=TankType.LUBE_OIL))

# ---- Kargo ----
lc.add_cargo(CargoItem("Kargo Hold 2",  mass=1200.0, lcg=35.0, vcg=5.5))
lc.add_cargo(CargoItem("Kargo Hold 3",  mass=1800.0, lcg=55.0, vcg=6.0))
lc.add_cargo(CargoItem("Kargo Hold 4",  mass=950.0,  lcg=75.0, vcg=5.8))
lc.add_cargo(CargoItem("Güverte Yükü",  mass=320.0,  lcg=52.0, vcg=11.5))

lc.print_table()

# Vessel'a uygula
vessel.apply_load_case(lc)
print(f"\n  Vessel güncellendi: {vessel}")


# ══════════════════════════════════════════════════════════════════
# 4. SAĞLAM STABİLİTE ANALİZİ
# ══════════════════════════════════════════════════════════════════

print("\n[3/7] Sağlam stabilite analizi...")

st = IntactStability(vessel)
summary = st.summary()

print(f"\n  GM            = {summary['GM']:.4f} m")
print(f"  GZ_max        = {summary['GZ_max']:.4f} m @ {summary['angle_GZ_max_deg']:.1f}°")
print(f"  AVS           = {summary['angle_vanishing_deg']:.1f}°")
print(f"  e(0→30°)      = {summary['e_0_30']:.5f} m·rad")
print(f"  e(0→40°)      = {summary['e_0_40']:.5f} m·rad")
print(f"  e(30→40°)     = {summary['e_30_40']:.5f} m·rad")
print(f"  FSC           = {summary['FSC']:.4f} m")


# ══════════════════════════════════════════════════════════════════
# 5. IMO KRİTERLERİ
# ══════════════════════════════════════════════════════════════════

print("\n[4/7] IMO IS Code 2008 kriter kontrolü...")
crit   = IMOCriteria(st)
report = crit.check_all()
report.print()


# ══════════════════════════════════════════════════════════════════
# 6. TRİM & LİST
# ══════════════════════════════════════════════════════════════════

print("\n[5/7] Trim & list hesabı...")
tc = TrimCalculator(vessel)
tc.print_summary()

# Örnek: 100t kargo öne alınırsa ne olur?
delta = tc.trim_from_adding_mass(mass=100.0, lcg_mass=95.0)
print(f"\n  100t kargo FP'ye (LCG=95m) eklenirse:")
print(f"    Trim değişimi   : {delta['d_trim']:+.4f} m")
print(f"    Yeni kıç drafti : {delta['new_T_AP']:.3f} m")
print(f"    Yeni baş drafti : {delta['new_T_FP']:.3f} m")


# ══════════════════════════════════════════════════════════════════
# 7. DİNAMİK STABİLİTE
# ══════════════════════════════════════════════════════════════════

print("\n[6/7] Dinamik stabilite analizi...")

dyn = DynamicStability(st)
try:
    T_R = dyn.natural_roll_period(C=0.400, beam=18.0)
    print(f"  Doğal salınım periyodu: {T_R:.2f} s")
    pr = dyn.parametric_rolling_susceptibility()
    print(f"  Kritik dalga periyotları: "
          f"{pr['critical_wave_period_1']:.1f} s (1:2) ve "
          f"{pr['critical_wave_period_2']:.1f} s (1:1)")
except ValueError as e:
    print(f"  [UYARI] {e}")


# ══════════════════════════════════════════════════════════════════
# 8. HASAR STABİLİTESİ
# ══════════════════════════════════════════════════════════════════

print("\n[7/7] Hasar stabilitesi analizi...")

ds = DamageStability(vessel)

# Bölme tanımları
ds.add_compartment(CompartmentGeometry(
    name="HOLD_3",
    x_aft=44.0, x_fwd=66.0,
    y_port=7.0, y_stbd=7.0,
    z_bottom=1.0, z_top=9.0,
))
ds.add_compartment(CompartmentGeometry(
    name="DB_PORT_NO2",
    x_aft=25.0, x_fwd=44.0,
    y_port=6.5, y_stbd=0.0,
    z_bottom=0.0, z_top=1.8,
))

# Senaryo 1: HOLD_3 su alıyor (μ=0.60)
case1  = DamageCase("HOLD_3_FLOOD",   ["HOLD_3"],      permeability=0.60)
result1 = ds.analyse(case1)
print(f"\n  Senaryo 1 — {case1.name}")
print(f"    Yeni deplasman  : {result1['new_displacement']:.1f} t")
print(f"    Yeni draft      : {result1['new_draft']:.3f} m")
print(f"    Yeni GM         : {result1['new_GM']:.4f} m")
print(f"    List            : {result1['list_deg']:.2f}°")
print(f"    Dolan su kütlesi: {result1['flooded_mass_t']:.1f} t")

# Senaryo 2: İskele çift dip tankı (lost buoyancy)
case2  = DamageCase("DB_PORT_FLOOD", ["DB_PORT_NO2"],
                     permeability=0.95, method="lost_buoyancy")
result2 = ds.analyse(case2)
print(f"\n  Senaryo 2 — {case2.name} (Lost Buoyancy)")
print(f"    Yeni BM         : {result2['new_BM']:.4f} m")
print(f"    Yeni KM         : {result2['new_KM']:.4f} m")
print(f"    Yeni GM         : {result2['new_GM']:.4f} m")


# ══════════════════════════════════════════════════════════════════
# 9. TAM ÖZET RAPORU
# ══════════════════════════════════════════════════════════════════

rep = StabilityReport(vessel)
rep.print_stability_summary()

# Grafik ve CSV (matplotlib kuruluysa)
try:
    import matplotlib
    matplotlib.use("Agg")   # GUI olmayan ortam

    fig_gz = rep.plot_GZ_curve(save_path="gz_curve.png")
    fig_hc = rep.plot_hydrostatic_curves(save_path="hydrostatic_curves.png")
    print("\n  Grafikler kaydedildi: gz_curve.png, hydrostatic_curves.png")
except ImportError:
    print("\n  [BİLGİ] Grafik için: pip install matplotlib")

rep.export_hydrostatic_csv("hydrostatics.csv")
rep.export_GZ_csv("gz_values.csv")

print("\n✔  Analiz tamamlandı.")
