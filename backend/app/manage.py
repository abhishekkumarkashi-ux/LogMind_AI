"""Local-only role assignment for the operator who controls the database."""

import argparse
import asyncio

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.database.connection import make_engine
from app.models.auth import Role
from app.services.auth import change_role


async def assign(email: str, role: Role) -> None:
    engine = make_engine(Settings())
    try:
        async with AsyncSession(engine) as db:
            await change_role(db, email, role)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email")
    parser.add_argument("role", type=Role, choices=list(Role))
    args = parser.parse_args()
    try:
        asyncio.run(assign(args.email, args.role))
    except ValueError as exc:
        parser.error(str(exc))
    print("Role saved. Existing sessions revoked.")
