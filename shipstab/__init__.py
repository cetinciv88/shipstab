"""
shipstab — Python Gemi Stabilitesi Kütüphanesi
================================================
Geliştirici : Claude (Anthropic)
Lisans      : MIT
Versiyon    : 0.1.0

Modüller:
    core        — Tekne geometrisi ve hidrostatik hesaplamalar
    stability   — Sağlam/hasar stabilitesi, IMO kriterleri
    loading     — Yükleme durumları, tanklar, kargo
    trim        — Trim & list hesaplamaları
    reports     — PDF / tablo raporları
"""

from shipstab.vessel import Vessel
from shipstab.loading.tank import Tank
from shipstab.loading.cargo import CargoItem
from shipstab.loading.loadcase import LoadCase
from shipstab.core.hull import Hull
from shipstab.core.hydrostatics import Hydrostatics
from shipstab.stability.intact import IntactStability
from shipstab.stability.damage import DamageStability
from shipstab.stability.criteria import IMOCriteria
from shipstab.trim.trim import TrimCalculator
from shipstab.reports.report import StabilityReport

__version__ = "0.1.0"
__author__  = "shipstab contributors"
__all__ = [
    "Vessel",
    "Tank",
    "CargoItem",
    "LoadCase",
    "Hull",
    "Hydrostatics",
    "IntactStability",
    "DamageStability",
    "IMOCriteria",
    "TrimCalculator",
    "StabilityReport",
]
