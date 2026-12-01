from .contracts import PhraseSpans
import re


def calculate(request: PhraseSpans) -> dict:
    query = request.query
    patterns = {
        "grade": r"(?<!\w)[1-8][0-9]{3}(?![0-9])",
        "temper": r"(?<!\w)(?:T[456]|F)(?!\w)",
        "length": r"(?<![\w.])[0-9]+(?:\.[0-9]+)?\s*(?:mm|cm|m)\b",
    }
    spans = []
    for kind, expression in patterns.items():
        for match in re.finditer(expression, query, re.I):
            spans.append(
                {
                    "kind": kind,
                    "raw": match.group(),
                    "start": match.start(),
                    "end": match.end(),
                }
            )
    spans.sort(key=lambda match: (match["start"], match["end"], match["kind"]))
    return {"spans": spans, "has_grade": any(s["kind"] == "grade" for s in spans)}


def make_phrase_spans_receipt(request: PhraseSpans, output: dict) -> dict:
    if not (all(hit["end"] <= len(request.query) for hit in output["spans"])):
        raise ValueError("phrase_spans 结果无法与业务输入对账")
    return {
        "recognized": len(output["spans"]),
        "covered_terms": sorted({x["kind"] for x in output["spans"]}),
        "raw_character_coverage": len(
            {offset for s in output["spans"] for offset in range(s["start"], s["end"])}
        ),
        "model_text": [m["raw"] for m in output["spans"] if m["kind"] == "grade"],
        "temper_text": [m["raw"] for m in output["spans"] if m["kind"] == "temper"],
        "measurement_count": sum(
            entry["kind"] == "length" for entry in output["spans"]
        ),
        "unexplained_tail": request.query[
            max((entry["end"] for entry in output["spans"]), default=0) :
        ].strip(),
        "glyphs_in_query": len(request.query),
    }
