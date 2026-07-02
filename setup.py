"""
shipstab kurulum dosyası.
PyPI'ye yüklemek için: python -m build && twine upload dist/*
"""

from setuptools import setup, find_packages
import os

# README'yi oku
here = os.path.abspath(os.path.dirname(__file__))
with open(os.path.join(here, "README.md"), encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="shipstab",
    version="0.1.0",
    author="shipstab contributors",
    author_email="shipstab@example.com",
    description="Python Gemi Stabilitesi Kütüphanesi — "
                "Hidrostatik, GZ eğrisi, IMO kriterleri, trim & hasar stabilitesi",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/shipstab",
    project_urls={
        "Bug Tracker"  : "https://github.com/yourusername/shipstab/issues",
        "Documentation": "https://shipstab.readthedocs.io",
    },
    packages=find_packages(exclude=["tests*", "examples*"]),
    python_requires=">=3.9",
    install_requires=[
        "numpy>=1.23",
        "scipy>=1.9",
    ],
    extras_require={
        "plot"   : ["matplotlib>=3.5"],
        "report" : ["reportlab>=3.6", "matplotlib>=3.5"],
        "dev"    : [
            "pytest>=7.0",
            "pytest-cov",
            "black",
            "ruff",
            "mypy",
            "build",
            "twine",
        ],
    },
    classifiers=[
        "Development Status :: 3 - Alpha",
        "Intended Audience :: Science/Research",
        "Intended Audience :: Developers",
        "Topic :: Scientific/Engineering",
        "Topic :: Scientific/Engineering :: Physics",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Operating System :: OS Independent",
    ],
    keywords=[
        "naval architecture", "ship stability", "hydrostatics",
        "GZ curve", "IMO criteria", "trim", "marine engineering",
        "gemi stabilitesi", "hidrostatik",
    ],
    entry_points={
        "console_scripts": [
            # İleride CLI aracı eklenebilir
            # "shipstab=shipstab.cli:main",
        ],
    },
)
