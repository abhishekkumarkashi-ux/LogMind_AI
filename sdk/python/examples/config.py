import os

from logmind_sdk import LogMind


def connect(**options):
    return LogMind(
        api_key=os.environ["LOGMIND_API_KEY"],
        base_url=os.getenv("LOGMIND_BASE_URL", "http://127.0.0.1:8010"),
        service=os.getenv("LOGMIND_SERVICE") or None,
        **options,
    )
