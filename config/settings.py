# --- Redaction Colors ---
REDACTION_FILL_COLOR_PDF = (1, 1, 0)  # Yellow (RGB 0-1 scale for PyMuPDF)
REDACTION_TEXT_COLOR_PDF = (0, 0, 0)  # Black replacement text
REDACTION_REPLACEMENT_TEXT = "[REDACTED]"

# --- Presidio entity types to detect ---
# Built-in and enabled by default
BUILTIN_ENTITIES = [
    "PERSON",
    "LOCATION",
    "ORGANIZATION",
    "PHONE_NUMBER",
    "EMAIL_ADDRESS",
    "IBAN_CODE",
    "CREDIT_CARD",
    "IP_ADDRESS",
]

# Built-in but disabled by default (Western European national IDs)
EU_ENTITIES = [
    "UK_NINO",
    "ES_NIF",
    "ES_NIE",
    "IT_FISCAL_CODE",
    "IT_VAT_CODE",
]

# Custom recognizers we register
CUSTOM_ENTITIES = [
    "DATE_OF_BIRTH",
    "EU_ADDRESS",
    "TAX_ID",
    "HANDELSREGISTER",
]

ALL_ENTITIES = BUILTIN_ENTITIES + EU_ENTITIES + CUSTOM_ENTITIES

# --- Entity category groupings (for UI filter tabs) ---
ENTITY_CATEGORIES = {
    "People": ["PERSON", "DATE_OF_BIRTH"],
    "Companies": ["ORGANIZATION", "HANDELSREGISTER"],
    "Structured": [
        "PHONE_NUMBER", "EMAIL_ADDRESS", "IBAN_CODE", "CREDIT_CARD",
        "IP_ADDRESS", "TAX_ID", "LOCATION", "EU_ADDRESS",
        "UK_NINO", "ES_NIF", "ES_NIE", "IT_FISCAL_CODE", "IT_VAT_CODE",
    ],
    "Custom": ["CUSTOM_RULE"],
}

# --- Detection thresholds ---
PII_CONFIDENCE_THRESHOLD = 0.4

# --- OCR ---
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
OCR_DPI = 300
OCR_LANGUAGE = "eng+deu"

# --- File limits ---
MAX_FILE_SIZE_MB = 50
SUPPORTED_EXTENSIONS = [".pdf", ".docx", ".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp"]
IMAGE_EXTENSIONS = [".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp"]

# --- Image redaction ---
REDACTION_FILL_COLOR_IMAGE = (255, 255, 0)  # Yellow (RGB 0-255 for Pillow)
IMAGE_OUTPUT_QUALITY = 95  # JPEG compression quality

# --- Custom rules ---
CUSTOM_RULES_PATH = None  # Uses default path in config/custom_rules.json

# --- Entity display labels ---
ENTITY_LABELS = {
    "PERSON": "Names",
    "LOCATION": "Locations",
    "ORGANIZATION": "Organizations",
    "EU_ADDRESS": "Addresses",
    "PHONE_NUMBER": "Phone Numbers",
    "EMAIL_ADDRESS": "Email Addresses",
    "IBAN_CODE": "IBAN Numbers",
    "CREDIT_CARD": "Credit Card Numbers",
    "IP_ADDRESS": "IP Addresses",
    "UK_NINO": "UK National Insurance Numbers",
    "ES_NIF": "Spanish NIF Numbers",
    "ES_NIE": "Spanish NIE Numbers",
    "IT_FISCAL_CODE": "Italian Fiscal Codes",
    "IT_VAT_CODE": "Italian VAT Codes",
    "DATE_OF_BIRTH": "Dates of Birth",
    "TAX_ID": "Tax Identification Numbers",
    "HANDELSREGISTER": "Handelsregisternummer (HRB/HRA)",
    "CUSTOM_RULE": "Custom Replacements",
}

# --- German business terms that NER models commonly misclassify as PII ---
# Passed to Presidio's allow_list to suppress false positives on invoices.
GERMAN_BUSINESS_ALLOW_LIST = [
    # Invoice terms
    "Rechnung", "Rechnungsnummer", "Rechnungsdatum",
    "Bestellnummer", "Bestellung", "Lieferschein",
    "Angebot", "Gutschrift", "Mahnung",
    # Tax/payment terms
    "Mehrwertsteuer", "Umsatzsteuer", "Steuernummer",
    "Bankverbindung", "Zahlungsbedingungen", "Zahlungsziel",
    "Kontonummer", "Verwendungszweck",
    # Shipping/logistics terms
    "Versand", "Versandkosten", "Versandart", "Versanddatum",
    "Lieferung", "Lieferdatum", "Lieferzeit", "Lieferbedingungen",
    "Verpackung", "Fracht", "Porto",
    # Common section headers
    "Absender", "Empfänger", "Lieferadresse",
    "Artikelbeschreibung", "Einzelpreis", "Gesamtpreis",
    "Zwischensumme", "Endbetrag", "Nettobetrag", "Bruttobetrag",
    # Tax labels (not the values — those we want to detect)
    "Steuernummer", "Steuer-Nr", "St.-Nr",
    "USt.-IdNr", "USt-IdNr", "Umsatzsteuer-ID",
    "Umsatzsteuer-Identifikationsnummer",
    "Handelsregisternummer", "Handelsregister", "Registergericht", "Amtsgericht",
    # Common nouns that get flagged
    "Herr", "Frau", "Firma",
    # Letter/email greetings and closings
    "Grüßen", "Gruessen", "freundlichen", "freundlicher",
    "Sehr", "geehrte", "geehrter", "geehrtes",
    "Damen", "Herren", "Hochachtungsvoll",
    "Grüße", "Gruesse", "herzlichen", "herzliche",
    "Vielen", "Dank", "Besten", "Beste",
]
