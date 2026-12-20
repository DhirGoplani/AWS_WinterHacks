import logging

from app.core.logging import RedactQueryStringFilter


def test_access_log_query_string_is_redacted():
    rec = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0,
        '%s - "%s %s HTTP/%s" %d',
        ("1.2.3.4:5", "GET", "/api/v1/grounds?latitude=22.7196&longitude=75.8577", "1.1", 200), None,
    )
    assert RedactQueryStringFilter().filter(rec)
    out = rec.getMessage()
    assert "22.7196" not in out and "75.8577" not in out
    assert "/api/v1/grounds?<redacted>" in out
