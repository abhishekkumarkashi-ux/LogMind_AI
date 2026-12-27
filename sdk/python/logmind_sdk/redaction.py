import re
from typing import Any

MASK = "[REDACTED]"
SENSITIVE = re.compile(
    r"password|passwd|passphrase|authorization|cookie|apikey|accesskey|privatekey|"
    r"token|session|secret|credential|databaseurl|databaseuri|connectionstring|^pwd$|^dsn$|"
    r"^signature$|^sig$|^xamzsignature$|^xgoogsignature$|^webhookurl$|^passcode$|"
    r"^otp$|^recoverycode$|^backupcode$|^onetimecode$|^pin$"
)
PEM = re.compile(
    r"-----BEGIN [^-\n]*PRIVATE KEY-----.*?(?:-----END [^-\n]*PRIVATE KEY-----|\Z)", re.S
)
URI = re.compile(r"(?i)(\b[a-z][a-z0-9+.-]{0,24}://)[^/\s?#@]+@")
CREDENTIAL = re.compile(
    r"""(?ix)(?<![a-z0-9])(?:["']?)(?:password|passwd|pwd|passphrase|authorization|"""
    r"""(?:set[-_ ]?)?cookie|(?:x[-_ ]?)?api[-_ ]?key|(?:access|refresh|id|auth)?[-_ ]?token|"""
    r"""(?:logmind[-_ ]?)?session(?:[-_ ]?id)?|(?:client[-_ ]?)?secret|"""
    r"""private[-_ ]?key|access[-_ ]?key|"""
    r"""(?:x[-_ ]?(?:amz|goog)[-_ ]?)?signature|webhook[-_ ]?url|passcode|"""
    r"""sig|otp|pin|(?:recovery|backup|one[-_ ]?time)[-_ ]?code|"""
    r"""connection[-_ ]?string|credentials?|database[-_ ]?(?:url|uri)|dsn)["']?\s*[:=]\s*[^\r\n]*"""
)
TOKEN = re.compile(
    r"(?i)\b(?:bearer|basic)[ \t]+\S+|lm_[A-Za-z0-9_-]{43}|"
    r"\beyJ[\w-]+\.[\w-]+\.[\w-]+"
)


def redact(text: str) -> str:
    text = PEM.sub(MASK, text)
    text = URI.sub(lambda match: match.group(1) + MASK + "@", text)
    # Fail closed on unstructured credential assignments, including quoted values.
    return TOKEN.sub(MASK, CREDENTIAL.sub(MASK, text))


def sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            normalized = re.sub(r"[^a-z0-9]", "", key.lower())
            result[redact(key)] = MASK if SENSITIVE.search(normalized) else sanitize(item)
        return result
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    return redact(value) if isinstance(value, str) else value
