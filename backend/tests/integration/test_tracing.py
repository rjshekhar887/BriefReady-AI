import pytest

from app.review.evidence import locate
from app.schemas.models import Requirement


def trace(source, quote):
    return locate(source, Requirement(id="R", text="Feature", category="scope",
                                      kind="decision", evidence=quote, reason="Reason"))


@pytest.mark.parametrize("source,quote,count", [
    ("aaaa", "aa", 3), ("Include login. No login.", "login", 2),
])
def test_ambiguous(source, quote, count):
    result = trace(source, quote)
    assert result.status == "ambiguous" and result.occurrences == count
    assert not result.spans


def test_context_multiline_and_unicode():
    text = "🙂 login. No login.\r\n₹500 only."
    quote = "No login.\r\n₹500 only."
    result = trace(text, quote)
    assert result.status == "exact" and result.spans[0].start == 9
    assert [text[s.start:s.end] for s in result.spans] == ["No login.\r\n", "₹500 only."]
    assert trace(text, None).status == "missing"
    assert trace(text, "no login").status == "unavailable"
