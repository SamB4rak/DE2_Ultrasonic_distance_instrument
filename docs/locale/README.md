# Český překlad dokumentace

Anglický text vzniká z docstringů v `src/` a ze souborů `.rst` ve složce `docs/`.
Český překlad je v souborech `cs/LC_MESSAGES/*.po`. Po změně docstringu nebo stránky:

    pip install sphinx-intl
    python -m sphinx -b gettext docs docs/_build/gettext
    sphinx-intl update -p docs/_build/gettext -l cs -d docs/locale

Pak v souborech `.po` doplňte překlad nových položek (s prázdným `msgstr`) a opravte
položky označené `fuzzy` (po opravě značku `fuzzy` smažte). Nepřeložené položky se na
české stránce zobrazí anglicky.

Českou verzi sestavíte příkazem `python -m sphinx -b html -D language=cs docs docs/_build/html`,
anglickou bez `-D language=cs`.
