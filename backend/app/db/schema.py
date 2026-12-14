from pathlib import Path


async def migrate(pool):
    """Apply application migrations to fresh and existing Phase 1 volumes."""
    async with pool.acquire() as db, db.transaction():
        await db.execute("SELECT pg_advisory_xact_lock(604221)")
        await db.execute(
            "CREATE TABLE IF NOT EXISTS app_migrations (name text PRIMARY KEY)"
        )
        for path in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if path.name.startswith(
                "001_"
            ):  # Timescale bootstrap uses psql directives.
                continue
            if not await db.fetchval(
                "SELECT 1 FROM app_migrations WHERE name=$1", path.name
            ):
                await db.execute(path.read_text(encoding="utf-8"))
                await db.execute("INSERT INTO app_migrations VALUES ($1)", path.name)
