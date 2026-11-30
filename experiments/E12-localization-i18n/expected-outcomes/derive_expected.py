#!/usr/bin/env python3
"""E12 DRAFT helper (OP-PREP-E12): derive the per-market expected locale outcomes of SUT-01 from the pinned source.

Usage: python3 -I derive_expected.py <path-to-a-local-clone-of-the-SUT-01-repository> <pinned-commit>
Reads files of the pinned commit with `git show` (no SUT code is executed, the clone is not checked out or
modified) and prints a JSON document. Every value is either
  - PARSED from the source (the data tables of backend/constants.py by ast; the six locale files as JSON;
    `_DEFAULT_LANG_BY_COUNTRY` of backend/database.py by ast; the checkout label blocks of frontend/src/pages/Checkout.jsx
    by line scan), or
  - ASSERTED: a small table written below, checked against the source by a text match that stops the script when the
    source differs (the `provenance` section of the output lists which is which).
Nothing here freezes, starts, or authorizes anything.
"""
import ast, json, re, subprocess, sys

SUT_REPO = sys.argv[1]
PIN = sys.argv[2]
LANGS = ["en", "es", "de", "fr", "ja", "ar"]
MARKETS = ["MX", "US", "CH", "JP", "SA"]


def show(path):
    return subprocess.run(["git", "-C", SUT_REPO, "show", f"{PIN}:{path}"], check=True, capture_output=True, text=True).stdout


provenance = {"parsed": [], "asserted_by_text_match": []}

# ---- backend/constants.py: the three data tables, by ast -------------------------------------------------------
tree = ast.parse(show("backend/constants.py"))


class EnumToStr(ast.NodeTransformer):
    # CountryCode.MX -> "MX" (the enum values equal their names in constants.py; asserted below)
    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and node.value.id == "CountryCode":
            return ast.copy_location(ast.Constant(node.attr), node)
        return node


def table(tree_, name):
    for n in tree_.body:
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets):
            return ast.literal_eval(EnumToStr().visit(n.value))
    raise SystemExit(f"{name} not found")


enum_vals = {}
for n in tree.body:
    if isinstance(n, ast.ClassDef) and n.name == "CountryCode":
        for b in n.body:
            if isinstance(b, ast.Assign):
                enum_vals[b.targets[0].id] = ast.literal_eval(b.value)
assert enum_vals == {k: k for k in enum_vals} and set(enum_vals) == set(MARKETS), enum_vals

cc = table(tree, "COUNTRY_CONFIG")
rates = table(tree, "CURRENCY_RATES")
catalog = table(tree, "PIZZA_CATALOG")
provenance["parsed"] += ["backend/constants.py: COUNTRY_CONFIG, CURRENCY_RATES, PIZZA_CATALOG (ast)"]

# ---- default language per market: backend/database.py (ast) and frontend/src/store.js (regex), asserted equal ----
db_tree = ast.parse(show("backend/database.py"))
DEFAULT_LANG = table(db_tree, "_DEFAULT_LANG_BY_COUNTRY")
store_js = show("frontend/src/store.js")
m_store = re.search(r"const DEFAULT_LANG_BY_MARKET = \{(.*?)\};", store_js, re.S)
store_lang = dict(re.findall(r"(\w+)\s*:\s*\"(\w+)\"", m_store.group(1)))
assert DEFAULT_LANG == store_lang and list(DEFAULT_LANG) == MARKETS, (DEFAULT_LANG, store_lang)
provenance["parsed"] += ["backend/database.py: _DEFAULT_LANG_BY_COUNTRY (ast), asserted equal to frontend/src/store.js: DEFAULT_LANG_BY_MARKET (regex)"]

# ---- the api default language of /api/pizzas (the finding of source-reading-draft.md, section 1) ----------------
catalog_py = show("backend/routers/catalog.py")
assert 'x_language: str = Header("en", alias="X-Language")' in catalog_py
API_DEFAULT_LANGUAGE = "en"
provenance["asserted_by_text_match"] += ['backend/routers/catalog.py: x_language: str = Header("en", alias="X-Language") (the api route default language is en)']

# ---- the web interface: locale files (JSON), the navigation keys, the checkout label blocks, the dir rule ------
LOCALES = {l: json.loads(show(f"frontend/src/i18n/locales/{l}.json")) for l in LANGS}
provenance["parsed"] += ["frontend/src/i18n/locales/{en,es,de,fr,ja,ar}.json (json)"]

NAV_KEYS = ["catalog", "checkout", "profile", "logout"]
navbar = show("frontend/src/components/Navbar.jsx")
navbar_keys = set(re.findall(r't\("([A-Za-z]+)"\)', navbar))
assert set(NAV_KEYS) <= navbar_keys, (NAV_KEYS, navbar_keys)
provenance["asserted_by_text_match"] += ["frontend/src/components/Navbar.jsx: the t() keys catalog, checkout, profile, logout are all used"]

ALL_LABEL_TESTIDS = ["label-colonia", "label-zip-code", "label-prefectura", "label-district"]
CHECKOUT_LABELS = {m: [] for m in MARKETS}
market = pending = None
for line in show("frontend/src/pages/Checkout.jsx").split("\n"):
    mm = re.search(r'countryCode === "(\w\w)" &&', line)
    if mm:
        market, pending = mm.group(1), None
    tid = re.search(r'data-testid="(label-[a-z-]+)"', line)
    if tid and tid.group(1) in ALL_LABEL_TESTIDS:
        pending = tid.group(1)
        continue
    key = re.search(r'\{t\("([A-Za-z]+)"\)\}', line)
    if pending and key and market:
        CHECKOUT_LABELS[market].append((pending, key.group(1)))
        pending = None
assert all(CHECKOUT_LABELS[m] for m in MARKETS), CHECKOUT_LABELS
provenance["parsed"] += ["frontend/src/pages/Checkout.jsx: label test id and t() key per countryCode block (line scan)"]

app_jsx = show("frontend/src/App.jsx")
assert 'const rtl = isAuthenticated && language === "ar";' in app_jsx
assert 'document.documentElement.dir = rtl ? "rtl" : "ltr";' in app_jsx
assert 'document.documentElement.lang = isAuthenticated ? language || "en" : "en";' in app_jsx
provenance["asserted_by_text_match"] += ["frontend/src/App.jsx: html dir is rtl only for an authenticated session in ar; html lang is the language when authenticated, en otherwise"]


def price(base, rate, dp):
    # the SUT's own rule (backend/database.py _convert_price): round(base * rate), or round(base * rate, dp)
    v = base * rate
    return round(v) if dp == 0 else round(v, dp)


def web_expectation(m, lang):
    d = LOCALES[lang]
    labels = {tid: d[key] for tid, key in CHECKOUT_LABELS[m]}
    return {
        "language": lang,
        "html_lang": lang,
        "html_dir": "rtl" if lang == "ar" else "ltr",
        "nav_labels": {k: d[k] for k in NAV_KEYS},
        "item_names": {p["id"]: p["name"][lang] for p in catalog},
        "checkout_labels_present": labels,
        "checkout_label_testids_absent": [t for t in ALL_LABEL_TESTIDS if t not in labels],
    }


# ---- the api text per language: names and descriptions of the 12 items as backend/database.py get_catalog returns them ----
# get_catalog uses _translate_field: value.get(lang) or value.get("en") or the first value. The rule is asserted by a text match and
# replicated here; `from_requested_language` records, per item and field, whether the requested language itself had a text.
db_py = show("backend/database.py")
assert 'return value.get(lang) or value.get("en") or next(iter(value.values()))' in db_py
provenance["asserted_by_text_match"] += ['backend/database.py: _translate_field returns value.get(lang) or value.get("en") or next(iter(value.values()))']


def translate(value, lang):
    return value.get(lang) or value.get("en") or next(iter(value.values()))


API_TEXT = {
    lang: {
        p["id"]: {
            "name": translate(p["name"], lang), "description": translate(p["description"], lang),
            "name_from_requested_language": bool(p["name"].get(lang)), "description_from_requested_language": bool(p["description"].get(lang)),
        } for p in catalog
    } for lang in LANGS
}
provenance["parsed"] += ["backend/constants.py: PIZZA_CATALOG names and descriptions per language, through the replicated _translate_field (api_text_by_language)"]

out = {"pin": PIN, "catalog_items": len(catalog), "markets": {}}
for m, c in cc.items():
    dp = c.get("decimal_places", 2)
    rate = rates[c["currency"]]
    out["markets"][m] = {
        "currency": c["currency"], "currency_symbol": c["currency_symbol"], "decimal_places": dp,
        "rate_per_usd": rate, "required_fields": c["required_fields"], "tip_field": c["tip_field"],
        "tax_rate": c["tax_rate"], "languages": c["languages"],
        "default_language": DEFAULT_LANG[m],
        "api_catalog_no_language_header": {"language": API_DEFAULT_LANGUAGE, "prices": {p["id"]: price(p["base_price"], rate, dp) for p in catalog}},
        "api_catalog_default_language_header": {"language": DEFAULT_LANG[m]},
        "first_item_name_by_language": {l: catalog[0]["name"].get(l) for l in LANGS},
        "web_expected_default_language": web_expectation(m, DEFAULT_LANG[m]),
    }
out["markets"]["CH"]["web_expected_after_toggle_fr"] = web_expectation("CH", "fr")
out["web_notes"] = ("html_lang and html_dir apply to an authenticated session (frontend/src/App.jsx); the login page is English and left-to-right. "
                    "Item names come from the api call with the store language. Price text is not listed here: it depends on the ICU data of the browser, so the web price predicate compares the numeric value and the fraction digits with api_catalog_default_language_header prices.")
# items whose name or description differs between German and French (the CH override case needs such items)
out["ch_de_fr_differing_items"] = {
    p["id"]: {"name_differs": p["name"]["de"] != p["name"]["fr"], "description_differs": p["description"]["de"] != p["description"]["fr"]}
    for p in catalog
}
out["api_text_by_language"] = API_TEXT
out["api_catalog_no_language_header_note"] = "backend/routers/catalog.py declares x_language: str = Header('en', alias='X-Language'), so the language is en for every market when the header is absent"
out["provenance"] = provenance
print(json.dumps(out, ensure_ascii=False, indent=1))
