from app.services.assistant import rank_documents
from scripts.evaluate_assistant import CORPUS, evaluate


def test_synthetic_citation_quality():
    result = evaluate()
    assert not result["mismatches"], result
    assert result["top_result"] == [12, 12]
    assert result["citation_precision"] == result["citation_recall"] == [16, 16]
    assert result["abstention"] == [6, 6]


def test_short_technical_terms_and_status_codes_survive_filtering():
    assert rank_documents("is an at in of on to", CORPUS) == []
    assert rank_documents("503", CORPUS)[0][0].ref_id == 2
    assert rank_documents("20", CORPUS)[0][0].ref_id == 1
    assert rank_documents("Is TLS on?", CORPUS) == rank_documents("TLS", CORPUS)
