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
    "sphinx.ext.viewcode",    # a [source] link next to every class and function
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
add_module_names = False      # "HCSR04.ping()" instead of "hcsr04.HCSR04.ping()"

exclude_patterns = ["_build", "img"]

html_theme = "furo"
html_title = "Ultrasonic distance instrument"
html_theme_options = {
    "source_repository": "https://github.com/SamB4rak/DE2_Ultrasonic_distance_instrument/",
    "source_branch": "main",
    "source_directory": "docs/",
}
