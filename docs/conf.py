"""Sphinx configuration for the code documentation of the ultrasonic distance instrument.

The modules in src/ are written for MicroPython. Sphinx imports them with
CPython, so the MicroPython-only modules are replaced by stand-ins
(autodoc_mock_imports). config.py, which holds the Wi-Fi and ThingSpeak
settings, is mocked as well, so the build never reads it.

English is the default; the Czech version uses the translations in
locale/cs/ (build it with -D language=cs). Every page links to the same
page in the other language.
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

exclude_patterns = ["_build", "img", "locale"]

locale_dirs = ["locale/"]     # Czech: locale/cs/LC_MESSAGES/*.po
gettext_compact = False       # one .po file per page

html_theme = "furo"
html_title = "Ultrasonic distance instrument"
html_theme_options = {
    "source_repository": "https://github.com/SamB4rak/DE2_Ultrasonic_distance_instrument/",
    "source_branch": "main",
    "source_directory": "docs/",
}

# The published site: Czech at the root, English under en/.
_SITE_PATH = "/DE2_Ultrasonic_distance_instrument/"
_SITE = "https://samb4rak.github.io" + _SITE_PATH

_SWITCH = """<a href="{href}">{text}</a>
<script>
(function () {{
  var a = document.currentScript.previousElementSibling;
  var p = location.pathname, base = "{base}";
  if (p.indexOf(base) !== 0) return;
  var rest = p.slice(base.length);
  a.href = base + ({to_en} ? "en/" + rest : rest.replace(/^en\\//, ""));
}})();
</script>"""


def _per_language(app, config):
    """Czech title for the Czech build, and a link to the same page in the other language."""
    cs = config.language == "cs"
    if cs:
        config.project = "Ultrazvukový měřič vzdálenosti"
        config.html_title = config.project
    switch = _SWITCH.format(
        href=_SITE + "en/" if cs else _SITE,
        text="English version" if cs else "Česká verze",
        base=_SITE_PATH,
        to_en="true" if cs else "false",
    )
    config.html_theme_options = dict(config.html_theme_options, announcement=switch)


def setup(app):
    app.connect("config-inited", _per_language)
