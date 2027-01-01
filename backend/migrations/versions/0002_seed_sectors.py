"""seed SEPC's sectors

Source: "List of service categories covered under the purview of SEPC",
https://www.servicesepc.org/home/membership (read 2027-01-01).

The data file belongs to this migration. To change sectors later, use the admin
page or write a new migration; do not edit the file.
"""

import json
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

DATA = Path(__file__).resolve().parents[1] / "data" / "sectors.json"


def upgrade() -> None:
    table = sa.table(
        "sectors",
        sa.column("slug", sa.String),
        sa.column("name", sa.String),
        sa.column("service_code", sa.String),
        sa.column("position", sa.Integer),
    )
    rows = json.loads(DATA.read_text(encoding="utf-8"))
    op.bulk_insert(
        table,
        [
            {"slug": slug, "name": name, "service_code": code, "position": position}
            for position, (slug, name, code) in enumerate(rows, start=1)
        ],
    )


def downgrade() -> None:
    op.execute("DELETE FROM sectors")
