"""Standalone V-SHIELD-style policy example. Only local sample decisions are logged."""

from config import connect

with connect() as client:
    for role in ("viewer", "admin"):
        allowed = role == "admin"
        client.log(
            "INFO" if allowed else "WARNING",
            "Policy decision",
            status_code=200 if allowed else 403,
            role=role,
            allowed=allowed,
            example="v-shield",
        )
print(client.stats)
