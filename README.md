# Sensitive Info Redactor

A Windows desktop application that automatically detects and redacts personally identifiable information (PII) from documents and images. Built for GDPR compliance with strong support for German and Western European documents.

## What It Does

- **Detects PII** — names, addresses, phone numbers, emails, IBANs, credit cards, dates of birth, tax IDs (Steuernummer, USt-IdNr), Handelsregisternummern, and more
- **Redacts PDF, DOCX, and images** (PNG, JPG, TIFF, BMP) with yellow highlighting
- **OCR support** — processes scanned documents and images using Tesseract
- **Custom redaction rules** — define your own word-for-word replacements (e.g., "Acme Corp" → "Company X")
- **Redaction map** — review every detected entity in a filterable table, export as CSV
- **Drag and drop** or browse to select files
- **100% local** — all processing happens on your machine, no data leaves your computer

## Supported Entity Types

| Category | Entities |
|----------|----------|
| People | Names, Dates of Birth |
| Companies | Organization names (GmbH, AG, Ltd, etc.), Handelsregisternummern (HRB/HRA) |
| Structured | Phone numbers, Email addresses, IBAN codes, Credit cards, IP addresses, Tax IDs, Addresses, EU national IDs (UK NINO, ES NIF/NIE, IT Fiscal Code/VAT) |
| Custom | Your own word-for-word replacement rules |

## Prerequisites

- **Windows 10/11**
- **Python 3.12** (spaCy is not compatible with Python 3.14)
- **Tesseract OCR** (required for image and scanned PDF processing)

## Step-by-Step Installation

### 1. Install Python 3.12

Download Python 3.12 from [python.org](https://www.python.org/downloads/).

During installation, check **"Add Python to PATH"**.

Verify it installed correctly:

```
python --version
```

### 2. Install Tesseract OCR

Tesseract is needed to read text from images and scanned PDFs.

Open a terminal (PowerShell or Command Prompt) and run:

```
winget install UB-Mannheim.TesseractOCR
```

Alternatively, download the installer from [UB Mannheim's GitHub](https://github.com/UB-Mannheim/tesseract/wiki).

**Important:** During installation, on the "Select Additional Script Data" screen, check **German** (and any other languages you need). English is included by default.

The default install path is `C:\Program Files\Tesseract-OCR\tesseract.exe`. If you install it elsewhere, update the `TESSERACT_CMD` path in `config/settings.py`.

### 3. Clone or Download the Project

Place the project folder wherever you like, for example:

```
cd C:\Users\YourName\Documents
git clone <repository-url> sensitive-info-out
cd sensitive-info-out
```

Or just unzip the project folder if you received it as a ZIP.

### 4. Create a Virtual Environment

```
python -m venv venv
```

### 5. Activate the Virtual Environment

**PowerShell:**
```
venv\Scripts\Activate.ps1
```

**Command Prompt:**
```
venv\Scripts\activate.bat
```

**Git Bash:**
```
source venv/Scripts/activate
```

### 6. Install Python Dependencies

```
pip install -r requirements.txt
```

### 7. Download the spaCy Language Model

The app uses the multilingual `xx_ent_wiki_sm` model for named entity recognition:

```
python -m spacy download xx_ent_wiki_sm
```

### 8. Run the App

```
python app.py
```

The PII detection engine takes a few seconds to load on first launch. Once the status shows "Ready", you can start redacting.

## Usage

1. **Add custom rules** (optional) — at the top of the app, type a word/phrase to find and what to replace it with, then click "+ Add"
2. **Select a file** — drag and drop onto the drop zone, or click "Browse Files"
3. **Click "Redact Document"** — the app will detect and redact all PII
4. **Review the redaction map** — scroll down to see every detected entity, filter by category (People, Companies, Structured, Custom)
5. **Save the redacted file** — click "Save Redacted File" to export
6. **Export the map** — click "Export Map as CSV" for a detailed log

## Project Structure

```
sensitive-info-out/
├── app.py                          # Main GUI application
├── requirements.txt                # Python dependencies
├── config/
│   ├── settings.py                 # Detection thresholds, entity types, allow lists
│   ├── custom_rules.py             # Custom rule data model + JSON persistence
│   └── custom_rules.json           # Saved custom rules (auto-generated)
├── pii_engine/
│   ├── analyzer.py                 # Presidio engine setup + text analysis
│   ├── custom_recognizers.py       # DOB, company name, tax ID, address, HRB recognizers
│   └── custom_rules_engine.py      # Custom word-for-word matching engine
├── processors/
│   ├── pdf_processor.py            # PDF text extraction + redaction (PyMuPDF)
│   ├── docx_processor.py           # DOCX paragraph/table/header redaction (python-docx)
│   ├── image_processor.py          # Image OCR + yellow box overlay (Pillow + Tesseract)
│   └── ocr_pipeline.py             # Scanned PDF page detection + OCR
├── utils/
│   ├── file_handler.py             # File validation (extension, size)
│   └── redaction_map.py            # Redaction tracking, grouping, CSV export
└── ui/
    └── theme.py                    # Apple-like design system (colors, fonts, spacing)
```

## Configuration

Key settings in `config/settings.py`:

| Setting | Default | Description |
|---------|---------|-------------|
| `PII_CONFIDENCE_THRESHOLD` | `0.4` | Minimum confidence score to flag a detection |
| `TESSERACT_CMD` | `C:\Program Files\Tesseract-OCR\tesseract.exe` | Path to Tesseract executable |
| `OCR_LANGUAGE` | `eng+deu` | Tesseract language packs to use |
| `MAX_FILE_SIZE_MB` | `50` | Maximum file size allowed |

## Troubleshooting

**"Tesseract is not installed or not in your PATH"**
→ Install Tesseract OCR (see Step 2 above). Make sure the install path matches `TESSERACT_CMD` in `config/settings.py`.

**"No module named 'xx_ent_wiki_sm'"**
→ Run `python -m spacy download xx_ent_wiki_sm` with the venv activated.

**German text not recognized well by OCR**
→ Make sure you installed the German language pack for Tesseract. You can re-run the Tesseract installer and select it.

**False positives on German invoice terms (e.g., "Versand", "Steuernummer")**
→ These are suppressed by the allow list in `config/settings.py`. You can add more terms to `GERMAN_BUSINESS_ALLOW_LIST`.

**App won't start on Python 3.14**
→ spaCy does not support Python 3.14. Use Python 3.12.
