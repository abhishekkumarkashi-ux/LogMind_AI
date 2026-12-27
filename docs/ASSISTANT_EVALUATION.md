# Phase 20 | Offline assistant evaluation

On 27 December 2026 the offline retriever returned nine fewer unrelated citations on a fixed synthetic set. It retained all 16 relevant question–record pairs. The first result was already relevant for every answerable question.

| Measure | Phase 19 | Phase 20 |
|---|---:|---:|
| Relevant first result among answerable questions | 12/12 | 12/12 |
| Relevant citations among all returned citations | 16/25 | 16/16 |
| Relevant citations retrieved among all expected citations | 16/16 | 16/16 |
| Empty result when no record was relevant | 2/6 | 6/6 |

For example, “What happened to Redis?” matched both a database limit change and an invoice export failure through the word “to”. The retriever now ignores seven additional English function words in queries and indexed text. The same question returns no citations. Numeric terms such as 20 and 503 remain searchable.

## Reproduce locally

From the repository root after setup, run the following in PowerShell.

```powershell
Push-Location backend
try {
    $python = "$env:LOCALAPPDATA\LogMindAI\venv\Scripts\python.exe"
    & $python -m scripts.evaluate_assistant
    & $python -m pytest -q tests/test_assistant_quality.py tests/test_assistant.py
} finally { Pop-Location }
```

The [evaluation](../backend/scripts/evaluate_assistant.py) calls the production ranker with its default six-result limit. Eight synthetic records cover incidents, logs, an alert and an anomaly. Each question has a manually assigned set of relevant record IDs. The JSON reports numerator and denominator pairs plus mismatches. The separate API test exercises consent, application isolation and the no-evidence response.

## Limits

These questions informed the fix. They form a regression suite, not an independent accuracy estimate. Record relevance does not establish whether the text answers every part of a question. Shared technical terms can still produce unrelated results, and a service named exactly like a filtered word is no longer searchable by that word alone. Synonyms, negation and other languages remain unmeasured.

Before estimating field accuracy, obtain approved, independently labeled questions and evidence, including similar failures across services. Keep them separate from tuning examples and compare both versions against the same labels.
