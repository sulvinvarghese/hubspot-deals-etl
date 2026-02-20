"""
Database Service
Queries extracted deal data from the DLT-managed PostgreSQL schemas.
"""

import logging
from typing import Dict, Any, List, Optional
from sqlalchemy import create_engine, text

logger = logging.getLogger(__name__)


class DatabaseService:
    """Queries deal data loaded by DLT into tenant-isolated schemas."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        db_url = (
            f"postgresql://{config['db_user']}:{config['db_password']}"
            f"@{config['db_host']}:{config['db_port']}/{config['db_name']}"
        )
        self.engine = create_engine(db_url, pool_pre_ping=True)

    def _schema_name(self, organization_id: str) -> str:
        safe = "".join(c if c.isalnum() else "_" for c in str(organization_id))
        return f"hubspot_deals_{safe}"

    def get_deals(
        self,
        organization_id: str,
        page: int = 1,
        per_page: int = 100,
    ) -> Dict[str, Any]:
        """Return paginated deal records from the tenant schema."""
        schema = self._schema_name(organization_id)
        offset = (page - 1) * per_page

        try:
            with self.engine.connect() as conn:
                count_sql = text(
                    f'SELECT COUNT(*) FROM "{schema}"."deals"'
                )
                total = conn.execute(count_sql).scalar() or 0

                data_sql = text(
                    f'SELECT * FROM "{schema}"."deals" '
                    f"ORDER BY createdate DESC NULLS LAST "
                    f"LIMIT :limit OFFSET :offset"
                )
                rows = conn.execute(data_sql, {"limit": per_page, "offset": offset})
                columns = rows.keys()
                records = [dict(zip(columns, row)) for row in rows.fetchall()]

            return {
                "records": records,
                "total": total,
                "page": page,
                "per_page": per_page,
            }

        except Exception as exc:
            logger.error(f"Failed to query deals for org {organization_id}: {exc}")
            return {"records": [], "total": 0, "page": page, "per_page": per_page}

    def get_tables(self, organization_id: str) -> List[str]:
        """List tables in the tenant's DLT schema."""
        schema = self._schema_name(organization_id)
        try:
            with self.engine.connect() as conn:
                sql = text(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = :schema"
                )
                rows = conn.execute(sql, {"schema": schema})
                return [row[0] for row in rows.fetchall()]
        except Exception as exc:
            logger.error(f"Failed to list tables for org {organization_id}: {exc}")
            return []