import json
import re
from decimal import Decimal, InvalidOperation

from app.ai.provider import LLMProvider


class ResultExplainer:

    SECTION_NAMES = [
        "Answer",
        "Records",
        "Key Findings",
        "Takeaway",
    ]

    def __init__(self, provider: LLMProvider):
        self.provider = provider

    def explain(
        self,
        question: str,
        results: list,
        analysis: dict
    ) -> str:

        if not results:
            return (
                "Answer: No matching records were found for your request.\n"
                "Records: 0 records returned.\n"
                "Key Findings: The query produced an empty result set.\n"
                "Takeaway: Check the question phrasing or filter criteria."
            )

        safe_results = self._json_safe(results)
        safe_analysis = self._json_safe(analysis)
        sample_results = safe_results[:20] if len(safe_results) > 20 else safe_results

        prompt = f"""
You are a senior enterprise data analyst providing a concise, non-technical executive summary.

USER QUESTION:
{question}

ACTUAL QUERY RESULTS (showing {len(sample_results)} of {len(safe_results)} rows):
{json.dumps(sample_results, ensure_ascii=False)}

COMPUTED DATA ANALYSIS (full result statistics):
{json.dumps(safe_analysis, ensure_ascii=False)}

INSTRUCTIONS:
Explain the results clearly, concisely, and factually for a business stakeholder.
Return exactly four labeled sections in this order. Put each heading on its own line:

Answer: <A 1-2 sentence direct, factual answer to the user question using actual numbers.>
Records: <Exact record count, e.g., "{len(results)} records returned.">
Key Findings: <1 to 3 distinct factual observations highlighting extremes, totals, or averages from the data. Do not repeat the Answer.>
Takeaway: <Exactly 1 actionable business conclusion strictly supported by the data.>

STRICT RULES:
1. Base all statements strictly on the provided query results and computed analysis.
2. Never fabricate numbers, outside causes, market trends, currencies, or unmeasured factors.
3. If the results are ranked, cite the actual top and bottom values.
4. If the results are an aggregate metric, cite the exact calculated metric.
5. Keep explanations direct and free of filler phrases ("It is worth noting that", "Based on the data").
6. Do NOT use markdown bold, bullet characters (-, *, •), tables, or numbered lists inside sections.
7. Return plain text only. Do not mention SQL, Python, prompts, or technical internals.
"""

        try:
            response = self.provider.generate(prompt).strip()
        except Exception:
            return self._fallback_explanation(
                results,
                safe_analysis
            )

        sections = self._parse_sections(response)
        fallback_cache = None

        if not sections.get("Answer"):
            fallback_cache = self._fallback_explanation(results, safe_analysis)
            parsed_fb = self._parse_sections(fallback_cache)
            sections["Answer"] = parsed_fb.get(
                "Answer",
                f"The query returned {len(results)} records matching your request."
            )

        if not sections.get("Records"):
            sections["Records"] = f"{len(results)} records returned."

        if not sections.get("Key Findings"):
            if fallback_cache is None:
                fallback_cache = self._fallback_explanation(results, safe_analysis)
            parsed_fb = self._parse_sections(fallback_cache)
            sections["Key Findings"] = parsed_fb.get(
                "Key Findings",
                "Review the returned values for relevant details."
            )

        if not sections.get("Takeaway"):
            if fallback_cache is None:
                fallback_cache = self._fallback_explanation(results, safe_analysis)
            parsed_fb = self._parse_sections(fallback_cache)
            sections["Takeaway"] = parsed_fb.get(
                "Takeaway",
                "Use the returned data to inform further analysis."
            )

        return "\n".join(
            f"{name}: {sections[name]}"
            for name in self.SECTION_NAMES
        )

    @staticmethod
    def _json_safe(value):
        if isinstance(value, dict):
            return {
                str(key): ResultExplainer._json_safe(item)
                for key, item in value.items()
            }

        if isinstance(value, (list, tuple)):
            return [
                ResultExplainer._json_safe(item)
                for item in value
            ]

        if isinstance(value, Decimal):
            return float(value)

        if hasattr(value, "isoformat"):
            return value.isoformat()

        return value

    @staticmethod
    def _parse_sections(response: str) -> dict:
        clean_response = str(response or "")
        clean_response = re.sub(r"\*{1,3}", "", clean_response)
        clean_response = re.sub(r"`+", "", clean_response)

        pattern = re.compile(
            r"(?<!\w)(Answer|Records|Key\s+Findings|Takeaway)\s*:\s*",
            re.IGNORECASE
        )

        matches = list(pattern.finditer(clean_response))
        sections = {}

        for index, match in enumerate(matches):
            start = match.end()
            end = (
                matches[index + 1].start()
                if index + 1 < len(matches)
                else len(clean_response)
            )

            heading = re.sub(
                r"\s+",
                " ",
                match.group(1).strip()
            ).lower()

            heading_map = {
                "answer": "Answer",
                "records": "Records",
                "key findings": "Key Findings",
                "takeaway": "Takeaway",
            }

            heading = heading_map[heading]

            content = ResultExplainer._clean_text(
                clean_response[start:end]
            )

            if not content:
                continue

            if heading not in sections:
                sections[heading] = content
            else:
                existing = sections[heading]
                existing_sentences = {
                    ResultExplainer._normalize(sentence)
                    for sentence in re.split(
                        r"(?<=[.!?])\s+",
                        existing
                    )
                }

                new_sentences = []

                for sentence in re.split(
                    r"(?<=[.!?])\s+",
                    content
                ):
                    normalized = ResultExplainer._normalize(sentence)

                    if (
                        normalized
                        and normalized not in existing_sentences
                    ):
                        new_sentences.append(sentence)
                        existing_sentences.add(normalized)

                if new_sentences:
                    sections[heading] = (
                        existing + " " + " ".join(new_sentences)
                    )

        return sections

    @staticmethod
    def _clean_text(text: str) -> str:
        text = str(text or "")

        text = re.sub(r"\*{1,3}", "", text)
        text = re.sub(r"`+", "", text)
        text = re.sub(r"\\([\-*])", r"\1", text)
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"^[\s•*-]+|[\s•*-]+$", "", text)

        return text.strip()

    @staticmethod
    def _normalize(text: str) -> str:
        text = ResultExplainer._clean_text(text).lower()
        text = re.sub(r"[^\w\s.]", "", text)
        return re.sub(r"\s+", " ", text).strip()

    def _fallback_explanation(
        self,
        results: list,
        analysis: dict
    ) -> str:
        row_count = len(results)
        if row_count == 0:
            return (
                "Answer: No matching records were found.\n"
                "Records: 0 records returned.\n"
                "Key Findings: The query produced an empty result set.\n"
                "Takeaway: Check the question phrasing or filter criteria."
            )

        numeric_columns = analysis.get("numeric_columns", {})

        # Single record aggregate query
        if row_count == 1:
            first_row = results[0]
            col_name = list(first_row.keys())[0] if first_row else "Result"
            val = first_row.get(col_name) if first_row else None
            formatted_val = self._format_number(val) if val is not None else "N/A"
            clean_name = col_name.replace("_", " ").title()

            return (
                f"Answer: The calculated {clean_name} is {formatted_val}.\n"
                f"Records: 1 record returned.\n"
                f"Key Findings: The aggregate {clean_name} evaluates to {formatted_val}.\n"
                f"Takeaway: This figure represents the aggregate metric for the requested question."
            )

        # Multi-record query
        findings = []
        for column, stats in numeric_columns.items():
            if not isinstance(stats, dict):
                continue
            clean_col = column.replace("_", " ").title()
            if "min" in stats and "max" in stats:
                if stats["min"] == stats["max"]:
                    findings.append(f"{clean_col} is uniform at {self._format_number(stats['min'])} across all records.")
                else:
                    findings.append(
                        f"{clean_col} ranges from {self._format_number(stats['min'])} to {self._format_number(stats['max'])}, with an average of {self._format_number(stats.get('average', 0))}."
                    )

        key_findings = " ".join(findings[:3]) if findings else f"Returned {row_count} records with details available in the table below."

        return (
            f"Answer: The query returned {row_count} records matching your request.\n"
            f"Records: {row_count} records returned.\n"
            f"Key Findings: {key_findings}\n"
            f"Takeaway: Review the breakdown in the chart and table below for detailed row-level insights."
        )

    @staticmethod
    def _format_number(value) -> str:
        try:
            number = Decimal(str(value))
            return f"{number:,.2f}".rstrip("0").rstrip(".")
        except (InvalidOperation, ValueError):
            return str(value)
