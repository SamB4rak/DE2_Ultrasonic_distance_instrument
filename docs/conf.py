"""Sphinx configuration for the code documentation of the ultrasonic distance instrument.

The modules in src/ are written for MicroPython. Sphinx imports them with
CPython, so the MicroPython-only modules are replaced by stand-ins
(autodoc_mock_imports). config.py, which holds the Wi-Fi and ThingSpeak
settings, is mocked as well, so the build never reads it.
"""

import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SRC = os.path.join(os.path.dirname(_HERE), "src")
sys.path.insert(0, os.path.join(_SRC, "lib"))
sys.path.insert(0, _SRC)

project = "Ultrasonic distance instrument"
author = "S. Barák, D. Blumaier, S. Breza, D. Bureš"
copyright = "2026, " + author
language = "en"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
]

napoleon_google_docstring = True
napoleon_numpy_docstring = False

autodoc_mock_imports = [
    "machine",
    "micropython",
    "network",
    "ntptime",
    "rp2",
    "framebuf",
    "utime",
    "config",
]
autodoc_default_options = {
    "members": True,
    "undoc-members": True,
    "member-order": "bysource",
}

exclude_patterns = ["_build", "img"]
html_theme = "alabaster"
