from typing import List, Optional

from presidio_analyzer import AnalyzerEngine, RecognizerResult
from presidio_analyzer.nlp_engine import SpacyNlpEngine, NerModelConfiguration

from pii_engine.custom_recognizers import (
    get_date_of_birth_recognizer,
    get_european_address_recognizer,
    get_company_name_recognizer,
    get_german_tax_number_recognizer,
    get_handelsregister_recognizer,
)
from config.settings import (
    ALL_ENTITIES,
    PII_CONFIDENCE_THRESHOLD,
    GERMAN_BUSINESS_ALLOW_LIST,
)

# Language code for the multilingual xx_ent_wiki_sm model
LANG = "xx"


def create_analyzer_engine() -> AnalyzerEngine:
    """
    Build a configured Presidio AnalyzerEngine with the multilingual
    xx_ent_wiki_sm spaCy model (supports German, English, and 170+ languages).
    """
    # Configure how spaCy NER labels map to Presidio entity types.
    # xx_ent_wiki_sm produces: PER, LOC, ORG, MISC
    # We ignore ORG from NER (too many false positives on product names)
    # and use our custom CompanyNameRecognizer instead.
    ner_config = NerModelConfiguration(
        model_to_presidio_entity_mapping={
            "PER": "PERSON",
            "LOC": "LOCATION",
            "ORG": "ORGANIZATION",
            "MISC": "MISC",
        },
        labels_to_ignore=["MISC", "ORG"],
        default_score=0.85,
    )

    nlp_engine = SpacyNlpEngine(
        models=[{"lang_code": LANG, "model_name": "xx_ent_wiki_sm"}],
        ner_model_configuration=ner_config,
    )

    analyzer = AnalyzerEngine(
        nlp_engine=nlp_engine,
        supported_languages=[LANG],
    )

    # Enable built-in Western European recognizers (disabled by default)
    _register_eu_recognizers(analyzer)

    # Register custom recognizers
    analyzer.registry.add_recognizer(get_date_of_birth_recognizer())
    analyzer.registry.add_recognizer(get_european_address_recognizer())
    analyzer.registry.add_recognizer(get_company_name_recognizer())
    analyzer.registry.add_recognizer(get_german_tax_number_recognizer())
    analyzer.registry.add_recognizer(get_handelsregister_recognizer())

    return analyzer


def _register_eu_recognizers(analyzer: AnalyzerEngine) -> None:
    """Import and register Presidio's built-in EU recognizers that are disabled by default."""
    try:
        from presidio_analyzer.predefined_recognizers import EsNifRecognizer
        analyzer.registry.add_recognizer(EsNifRecognizer(supported_language=LANG))
    except (ImportError, Exception):
        pass

    recognizer_classes = []
    try:
        from presidio_analyzer.predefined_recognizers import UkNhsRecognizer
        recognizer_classes.append(UkNhsRecognizer)
    except ImportError:
        pass

    try:
        from presidio_analyzer.predefined_recognizers import ItFiscalCodeRecognizer
        recognizer_classes.append(ItFiscalCodeRecognizer)
    except ImportError:
        pass

    try:
        from presidio_analyzer.predefined_recognizers import ItVatCodeRecognizer
        recognizer_classes.append(ItVatCodeRecognizer)
    except ImportError:
        pass

    for cls in recognizer_classes:
        try:
            analyzer.registry.add_recognizer(cls(supported_language=LANG))
        except Exception:
            pass


def analyze_text(
    analyzer: AnalyzerEngine,
    text: str,
    entities: Optional[List[str]] = None,
    score_threshold: float = PII_CONFIDENCE_THRESHOLD,
) -> List[RecognizerResult]:
    """
    Run PII detection on a text string.

    Returns list of RecognizerResult with entity_type, start, end, score.
    """
    if entities is None:
        entities = ALL_ENTITIES

    results = analyzer.analyze(
        text=text,
        entities=entities,
        language=LANG,
        score_threshold=score_threshold,
        allow_list=GERMAN_BUSINESS_ALLOW_LIST,
    )
    return results
