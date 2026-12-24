from pathlib import Path

from setuptools import find_namespace_packages, setup


README = Path("cli_anything/altium/README.md")


setup(
    name="cli-anything-altium",
    version="0.1.0",
    description="Agent-native CLI harness for Altium Designer (.PrjPcb, .SchDoc, .PcbDoc, .OutJob, BOM, and AD24 backend)",
    long_description=README.read_text(encoding="utf-8") if README.exists() else "",
    long_description_content_type="text/markdown",
    author="Andi Muh. Yusran H",
    python_requires=">=3.10",
    packages=find_namespace_packages(include=["cli_anything.*"]),
    package_data={
        "cli_anything.altium": ["skills/*.md"],
    },
    include_package_data=True,
    install_requires=[
        "click>=8.0.0",
        "olefile>=0.46",
        "prompt-toolkit>=3.0.0",
    ],
    extras_require={
        "dev": ["pytest>=7.0.0"],
    },
    entry_points={
        "console_scripts": [
            "cli-anything-altium=cli_anything.altium.altium_cli:main",
        ],
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "License :: OSI Approved :: MIT License",
        "Topic :: Scientific/Engineering :: Electronic Design Automation (EDA)",
        "Topic :: Software Development :: Embedded Systems",
    ],
)
