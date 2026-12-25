"""Direct events, stdlib logging and exception capture."""

import logging

from config import connect

from logmind_sdk import LogMindHandler

with connect() as client:
    client.heartbeat()
    client.info("Application started", example="basic")
    logger = logging.getLogger("sample.worker")
    logger.setLevel(logging.INFO)
    handler = LogMindHandler(client)
    logger.addHandler(handler)
    try:
        logger.warning("Missing optional setting", extra={"metadata": {"setting": "region"}})
        int("invalid")
    except ValueError:
        logger.exception("Invalid input")
    finally:
        logger.removeHandler(handler)
        handler.close()
print(client.stats)
