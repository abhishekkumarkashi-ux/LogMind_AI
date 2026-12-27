from app.services.log_processing import redact, sanitize


def test_signed_links_and_credentials_are_masked():
    for field in ("X-Amz-Signature", "X-Goog-Signature", "passcode", "webhook_url"):
        assert "hidden" not in redact(f"https://example.org/?{field}=hidden")
        assert "hidden" not in str(sanitize({"nested": [{field: "hidden"}]}))
    assert "hidden" not in redact("ConnectionString=Server=test;User=test;Password=hidden")
    assert redact("request completed in 25 ms") == "request completed in 25 ms"


def test_session_and_recovery_fields_are_private():
    for field in ("logmind_session", "OTP", "recovery-code", "backup_code", "oneTimeCode", "sig"):
        assert "hidden" not in redact(f"{field}=hidden")
        assert "hidden" not in str(sanitize({"items": [{field: "hidden"}]}))
    assert redact("status_code=200 route=/orders") == "status_code=200 route=/orders"
