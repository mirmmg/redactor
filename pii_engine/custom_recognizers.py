from presidio_analyzer import Pattern, PatternRecognizer


def get_date_of_birth_recognizer() -> PatternRecognizer:
    """Regex-based recognizer for dates of birth.

    Uses two tiers:
    - High-score patterns that include birth-related context words in the regex
      itself (e.g. "Geburtsdatum: 15.03.1985") — these always pass the threshold.
    - Low-score bare date patterns that only pass if Presidio's context enhancer
      finds a birth-related word nearby.
    """
    # Context prefixes embedded directly into high-score patterns
    context_prefix = (
        r"(?:Date\s+of\s+Birth|DOB|D\.O\.B|Born\s+on|Born|Birthday|Birth\s+date"
        r"|Geburtsdatum|Geboren\s+am|Geb\."
        r"|Date\s+de\s+naissance|Né(?:e)?\s+le"
        r"|Fecha\s+de\s+nacimiento"
        r"|Data\s+di\s+nascita"
        r"|Geboortedatum|Geboren\s+op)"
    )

    months_en = (
        "January|February|March|April|May|June|July|August|September|October|November|December"
        "|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
    )
    months_de = (
        "Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember"
    )
    months_fr = (
        "Janvier|Février|Mars|Avril|Mai|Juin|Juillet|Août|Septembre|Octobre|Novembre|Décembre"
    )
    months_all = f"{months_en}|{months_de}|{months_fr}"

    patterns = [
        # HIGH SCORE: Date with explicit birth context prefix
        # "Geburtsdatum: 15.03.1985" or "Date of Birth: 15/03/1985"
        Pattern(
            "DOB_context_numeric",
            rf"(?i){context_prefix}\s*:?\s*\d{{1,2}}[/\-\.]\d{{1,2}}[/\-\.]\d{{2,4}}",
            0.85,
        ),
        # "Born on 15 March 1990" or "Geburtsdatum: 3. März 2001"
        Pattern(
            "DOB_context_written",
            rf"(?i){context_prefix}\s*:?\s*\d{{1,2}}\.?\s+(?:{months_all})\s+\d{{4}}",
            0.85,
        ),

        # LOW SCORE: Bare dates (only pass with Presidio context boost)
        Pattern("DOB_DMY_4", r"\b\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{4}\b", 0.01),
        Pattern("DOB_DMY_2", r"\b\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2}\b", 0.01),
        Pattern("DOB_ISO", r"\b\d{4}[/\-\.]\d{1,2}[/\-\.]\d{1,2}\b", 0.01),
        Pattern(
            "DOB_written",
            rf"\b\d{{1,2}}(?:st|nd|rd|th|\.)?\s+(?:{months_all})\s+\d{{4}}\b",
            0.01,
        ),
    ]

    # Context words for Presidio's enhancer (fallback for the low-score patterns)
    context = [
        "birth", "born", "dob", "birthday", "birthdate",
        "geburtsdatum", "geboren", "geb",
        "naissance", "né", "née",
        "nacimiento", "nacido", "nacida",
        "nascita", "nato", "nata",
        "geboortedatum",
    ]

    return PatternRecognizer(
        supported_entity="DATE_OF_BIRTH",
        patterns=patterns,
        context=context,
        supported_language="xx",
        name="DateOfBirthRecognizer",
    )


def get_company_name_recognizer() -> PatternRecognizer:
    """Regex-based recognizer for company names with legal entity suffixes.

    Matches patterns like "Grüne Gärten GmbH", "Deutsche Bank AG", "Acme Ltd."
    More precise than NER-based ORG detection (avoids product name false positives).
    """
    # Legal entity suffixes by country (case-insensitive for OCR tolerance)
    suffixes = (
        r"(?i:GmbH|AG|KG|OHG|e\.V\.|e\.G\.|UG|GbR"  # German
        r"|Ltd\.?|PLC|LLP|Inc\.?"                      # English
        r"|SA|SAS|SARL|SCI"                            # French
        r"|S\.?r\.?l\.?|S\.?p\.?A\.?"                  # Italian
        r"|S\.?L\.?|S\.?A\.?"                          # Spanish
        r"|B\.?V\.?|N\.?V\.?)"                         # Dutch
    )

    # Word chars: letters, digits, &, hyphen, dot (covers names like "24/7 Services")
    w = r"[A-Za-zÀ-ÿ0-9&\-\.]"

    patterns = [
        # "Company Name GmbH" — 1-6 words followed by a legal suffix
        Pattern(
            "COMPANY_SUFFIX",
            rf"\b[A-ZÀ-ÿ0-9]{w}+(?:\s+{w}+){{0,5}}\s+{suffixes}\b",
            0.75,
        ),
        # "Company Name UG (haftungsbeschränkt)" — explicit German variant
        Pattern(
            "COMPANY_UG_HAFTUNG",
            rf"\b[A-ZÀ-ÿ0-9]{w}+(?:\s+{w}+){{0,5}}\s+(?i:UG)\s*\((?i:haftungsbeschr[äa]nkt)\)",
            0.80,
        ),
    ]

    context = [
        "company", "firm", "firma", "unternehmen", "gesellschaft",
        "enterprise", "société", "empresa", "azienda",
    ]

    return PatternRecognizer(
        supported_entity="ORGANIZATION",
        patterns=patterns,
        context=context,
        supported_language="xx",
        name="CompanyNameRecognizer",
    )


def get_german_tax_number_recognizer() -> PatternRecognizer:
    """Regex-based recognizer for German tax identification numbers.

    Detects two types:
    - USt.-IdNr. (VAT ID): Country code + digits, e.g. DE123456789
    - Steuernummer: Regional format with slashes, e.g. 12/345/67890 or 123/456/78901
    """
    # Context prefixes for high-confidence matches
    tax_context_prefix = (
        r"(?:USt\.?\s*-?\s*(?:Id\.?\s*-?\s*Nr\.?|Identifikationsnummer)"
        r"|Umsatzsteuer\s*-?\s*(?:ID|Identifikationsnummer)"
        r"|VAT\s*(?:ID|Number|No\.?)"
        r"|Steuernummer|Steuer-Nr\.?|St\.?\s*-?\s*Nr\.?)"
    )

    patterns = [
        # HIGH SCORE: VAT ID with explicit context
        # "USt.-IdNr.: DE123456789" or "VAT ID: DE 123 456 789"
        Pattern(
            "TAX_VAT_CONTEXT",
            rf"(?i){tax_context_prefix}\s*:?\s*[A-Z]{{2}}\s*\d[\d\s]{{7,12}}",
            0.90,
        ),
        # HIGH SCORE: Steuernummer with explicit context
        # "Steuernummer: 12/345/67890" or "St.-Nr.: 123/456/78901"
        Pattern(
            "TAX_STEUERNR_CONTEXT",
            rf"(?i){tax_context_prefix}\s*:?\s*\d{{2,3}}\s*/\s*\d{{3}}\s*/\s*\d{{4,5}}",
            0.90,
        ),
        # MEDIUM SCORE: Bare EU VAT ID (country code + 8-12 digits)
        # "DE123456789", "FR12345678901", "GB123456789"
        Pattern(
            "TAX_EU_VAT_BARE",
            r"\b(?:AT|BE|BG|CY|CZ|DE|DK|EE|EL|ES|FI|FR|GB|HR|HU|IE|IT|LT|LU|LV|MT|NL|PL|PT|RO|SE|SI|SK)\d{8,12}\b",
            0.50,
        ),
        # LOW SCORE: Bare Steuernummer (only passes with context boost)
        # "12/345/67890"
        Pattern(
            "TAX_STEUERNR_BARE",
            r"\b\d{2,3}/\d{3}/\d{4,5}\b",
            0.01,
        ),
    ]

    context = [
        "steuernummer", "steuer", "steuer-nr", "st.-nr", "st-nr",
        "ust-idnr", "ust.-idnr", "umsatzsteuer", "umsatzsteuer-id",
        "vat", "tax", "tax id", "tax number",
        "numéro fiscal", "numéro tva", "tva",
        "codice fiscale", "partita iva",
        "nif", "cif", "número fiscal",
        "btw-nummer", "belastingnummer",
    ]

    return PatternRecognizer(
        supported_entity="TAX_ID",
        patterns=patterns,
        context=context,
        supported_language="xx",
        name="GermanTaxNumberRecognizer",
    )


def get_handelsregister_recognizer() -> PatternRecognizer:
    """Regex-based recognizer for German Handelsregisternummer (commercial register numbers).

    Detects formats like:
    - "HRB 12345" / "HRA 67890" (most common)
    - "Handelsregisternummer: HRB 12345"
    - "Amtsgericht München, HRB 12345"
    """
    # Context prefix for high-confidence matches
    hr_context_prefix = (
        r"(?:Handelsregister(?:nummer|eintrag|nr\.?)?"
        r"|Registergericht|Amtsgericht"
        r"|Commercial\s+Register"
        r"|Registernummer|Register-Nr\.?)"
    )

    patterns = [
        # HIGH SCORE: HRB/HRA with explicit context
        # "Handelsregisternummer: HRB 12345" or "Amtsgericht München, HRB 12345"
        Pattern(
            "HR_CONTEXT",
            rf"(?i){hr_context_prefix}[^0-9]{{0,40}}HR[AB]\s*\d{{3,7}}",
            0.90,
        ),
        # HIGH SCORE: Bare HRB/HRA number (distinctive enough on its own)
        # "HRB 12345" or "HRA 67890" or "HRB12345"
        Pattern(
            "HR_BARE",
            r"\bHR[AB]\s*\d{3,7}\b",
            0.85,
        ),
    ]

    context = [
        "handelsregister", "handelsregisternummer", "handelsregistereintrag",
        "registergericht", "amtsgericht", "register-nr",
        "hrb", "hra", "commercial register",
        "eingetragen", "registernummer",
    ]

    return PatternRecognizer(
        supported_entity="HANDELSREGISTER",
        patterns=patterns,
        context=context,
        supported_language="xx",
        name="HandelsregisterRecognizer",
    )


def get_european_address_recognizer() -> PatternRecognizer:
    """Regex-based recognizer for common European street address formats."""
    street_types_en = (
        r"(?:Street|St|Road|Rd|Avenue|Ave|Drive|Dr|Court|Ct|Place|Pl|"
        r"Boulevard|Blvd|Lane|Ln|Crescent|Cres|Way|Terrace|Tce|"
        r"Close|Cl|Parade|Pde|Highway|Hwy|Square|Sq|Gardens|Grove)"
    )

    patterns = [
        # English style: "42 High Street"
        Pattern(
            "EU_ADDR_EN",
            rf"\b\d{{1,5}}\s+[A-Z][a-zA-Z\s]{{1,40}}\s+{street_types_en}\b",
            0.5,
        ),
        # German style: "Hauptstraße 12" or "Berliner Str. 42"
        Pattern(
            "EU_ADDR_DE",
            r"\b[A-ZÄÖÜ][a-zäöüß]+(?:straße|strasse|str\.|weg|gasse|platz|allee)\s+\d{1,5}\b",
            0.5,
        ),
        # French style: "12 Rue de la Paix"
        Pattern(
            "EU_ADDR_FR",
            r"\b\d{1,5}\s+(?:Rue|Avenue|Boulevard|Place|Allée|Impasse|Chemin|Passage)\s+[A-Za-zÀ-ÿ\s]{2,40}\b",
            0.5,
        ),
        # Italian style: "Via Roma 15"
        Pattern(
            "EU_ADDR_IT",
            r"\b(?:Via|Viale|Piazza|Corso|Largo|Vicolo)\s+[A-Za-zÀ-ÿ\s]{2,40}\s*,?\s*\d{1,5}\b",
            0.5,
        ),
        # Spanish style: "Calle Mayor 10"
        Pattern(
            "EU_ADDR_ES",
            r"\b(?:Calle|Avenida|Plaza|Paseo|Carrera|Camino)\s+[A-Za-zÀ-ÿ\s]{2,40}\s*,?\s*\d{1,5}\b",
            0.5,
        ),
        # Dutch style: "Keizersgracht 123"
        Pattern(
            "EU_ADDR_NL",
            r"\b[A-Z][a-z]+(?:gracht|straat|weg|laan|plein|kade|singel)\s+\d{1,5}\b",
            0.5,
        ),
        # Postcode patterns: UK "SW1A 1AA"
        Pattern(
            "EU_POSTCODE_UK",
            r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b",
            0.3,
        ),
    ]

    context = [
        "address", "street", "road", "avenue", "resident",
        "postal", "postcode", "zip", "city",
        "adresse", "anschrift", "straße", "strasse", "plz",
        "adresse", "rue",
        "dirección", "domicilio", "calle",
        "indirizzo", "via", "cap",
        "adres", "straat", "postcode",
    ]

    return PatternRecognizer(
        supported_entity="EU_ADDRESS",
        patterns=patterns,
        context=context,
        supported_language="xx",
        name="EuropeanAddressRecognizer",
    )
