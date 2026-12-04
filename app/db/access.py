"""Persistent owner controls and deduplicated Telegram usage counts."""

from sqlalchemy import BigInteger, Boolean, Column, String, Table, func, select
from sqlalchemy.dialects.sqlite import insert

from app.db.base import Base

groups = Table(
    "known_bot_groups", Base.metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=False),
    Column("name", String(255), nullable=False),
    Column("active", Boolean, nullable=False),
)
users = Table(
    "known_bot_users", Base.metadata,
    Column("id", BigInteger, primary_key=True, autoincrement=False),
    Column("name", String(255), nullable=False),
    Column("started", Boolean, nullable=False),
    Column("username", String(32), nullable=True),
    Column("private_used", Boolean, nullable=False),
    Column("group_used", Boolean, nullable=False),
)
blocks = Table(
    "bot_access_blocks", Base.metadata,
    Column("kind", String(12), primary_key=True),
    Column("id", BigInteger, primary_key=True, autoincrement=False),
)
usage = Table(
    "bot_usage_totals", Base.metadata,
    Column("chat_id", BigInteger, primary_key=True, autoincrement=False),
    Column("user_id", BigInteger, primary_key=True, autoincrement=False, index=True),
    Column("interactions", BigInteger, nullable=False),
)


async def record_usage(session, user_id: int, chat_id: int, *, private: bool) -> None:
    stmt = insert(usage).values(chat_id=0 if private else chat_id, user_id=user_id, interactions=1)
    await session.execute(stmt.on_conflict_do_update(
        index_elements=[usage.c.chat_id, usage.c.user_id],
        set_={"interactions": usage.c.interactions + 1},
    ))


async def usage_totals(session):
    return (await session.execute(select(
        func.coalesce(func.sum(usage.c.interactions).filter(usage.c.chat_id == 0), 0),
        func.coalesce(func.sum(usage.c.interactions).filter(usage.c.chat_id != 0), 0),
    ))).one()


async def usage_for(session, kind: str, ids: list[int]) -> dict:
    if not ids:
        return {}
    if kind == "group":
        key = usage.c.chat_id
        counts = (func.sum(usage.c.interactions), func.count())
    else:
        key = usage.c.user_id
        counts = (
            func.coalesce(func.sum(usage.c.interactions).filter(usage.c.chat_id == 0), 0),
            func.coalesce(func.sum(usage.c.interactions).filter(usage.c.chat_id != 0), 0),
        )
    rows = await session.execute(select(key, *counts).where(key.in_(ids)).group_by(key))
    return {ident: (first, second) for ident, first, second in rows}


async def record_group(session, chat, active: bool = True) -> None:
    stmt = insert(groups).values(id=chat.id, name=(chat.title or str(chat.id))[:255], active=active)
    await session.execute(stmt.on_conflict_do_update(
        index_elements=[groups.c.id], set_={"name": stmt.excluded.name, "active": stmt.excluded.active},
    ))


async def record_user(session, user, *, started: bool, private: bool, group: bool) -> None:
    stmt = insert(users).values(id=user.id, name=(user.full_name or str(user.id))[:255], username=user.username,
                               started=started, private_used=private, group_used=group)
    await session.execute(stmt.on_conflict_do_update(index_elements=[users.c.id], set_={
        "name": stmt.excluded.name,
        "username": stmt.excluded.username,
        "started": users.c.started | stmt.excluded.started,
        "private_used": users.c.private_used | stmt.excluded.private_used,
        "group_used": users.c.group_used | stmt.excluded.group_used,
    }))


async def denied(session, user_id: int, chat_id: int, group: bool) -> bool:
    clauses = [((blocks.c.kind == "user") & blocks.c.id.in_([0, user_id]))]
    if group:
        clauses.append((blocks.c.kind == "group") & blocks.c.id.in_([0, chat_id]))
    condition = clauses[0] if len(clauses) == 1 else clauses[0] | clauses[1]
    return (await session.scalar(select(blocks.c.id).where(condition).limit(1))) is not None


async def set_block(session, kind: str, ident: int, blocked: bool) -> None:
    if blocked:
        await session.execute(insert(blocks).values(kind=kind, id=ident).on_conflict_do_nothing())
    else:
        await session.execute(blocks.delete().where(blocks.c.kind == kind, blocks.c.id == ident))


async def overview(session) -> tuple[int, int, int, int]:
    count = await session.scalar(select(func.count()).select_from(groups).where(groups.c.active))
    row = (await session.execute(select(
        func.count().filter(users.c.started), func.count().filter(users.c.private_used),
        func.count().filter(users.c.group_used),
    ).select_from(users))).one()
    return count or 0, row[0], row[1], row[2]
