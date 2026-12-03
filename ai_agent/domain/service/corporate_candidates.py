import re
import unicodedata


class CorporateCandidates:
    """入力された調査目的との文字列一致を法人候補の並び順に反映する。"""

    @staticmethod
    def rank(candidates, purpose):
        """事業概要・業種に明示的に一致する語がある候補を先に表示する。"""
        purpose = unicodedata.normalize("NFKC", purpose or "")
        ignored = {
            "法人情報",
            "行政処分",
            "事業内容",
            "報道",
            "口コミ・評判",
            "口コミ",
            "評判",
        }
        terms = [
            term
            for term in re.split(r"[\s、。，,・/]+", purpose)
            if len(term) >= 2 and term not in ignored
        ]
        ranked = []
        for candidate in candidates:
            text = unicodedata.normalize(
                "NFKC",
                " ".join(
                    candidate.get(key, "") or "" for key in ("business", "industry")
                ),
            )
            matches = list(dict.fromkeys(term for term in terms if term in text))
            ranked.append({**candidate, "matched_terms": matches})
        return sorted(
            ranked, key=lambda item: bool(item["matched_terms"]), reverse=True
        )
