import csv

import pytest
from sqlalchemy.orm import Session

from app import cli, gold
from app.models import Role


@pytest.fixture
def write_gold(tmp_path):
    def write(*changes: dict) -> list[str]:
        base = dict.fromkeys(gold.COLUMNS, "") | {"country": "IN", "sector": "legal"}
        path = tmp_path / "gold.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, gold.COLUMNS)
            writer.writeheader()
            for i, change in enumerate(changes):
                writer.writerow(base | {"company": f"C{i}", "website": f"c{i}.com"} | change)
        return gold.validate(path)

    return write


def test_gold_counts_only_rows_a_person_checked(write_gold):
    assert write_gold({}, {"checked_by": "Arpit", "checked_on": "2027-01-02"}) == ([], 2, 1)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"company": ""}, "company is empty"),
        ({"sector": "space"}, "unknown sector"),
        ({"country": "India"}, "two-letter"),
        ({"website": "nope"}, "invalid website"),
        ({"website": "www.c0.com"}, "same website as line 2"),
        ({"poc_name": "X"}, "POC name, title and source"),
        ({"checked_by": "X"}, "both checked_by"),
        ({"checked_by": "X", "checked_on": "1/2/27"}, "checked_on must"),
    ],
)
def test_gold_reports_mistakes(write_gold, change, message):
    problems, _, checked = write_gold({}, change)
    assert len(problems) == 1 and message in problems[0]
    assert checked == 0


def test_the_committed_gold_file_is_well_formed():
    problems, total, _ = gold.validate()
    assert problems == []
    assert total >= gold.TARGET


def test_first_admin_is_created_from_the_command_line(client, connection, monkeypatch, capsys):
    monkeypatch.setattr(
        cli,
        "Session",
        lambda _: Session(connection, join_transaction_mode="create_savepoint"),
    )
    assert cli.main(["invite-admin", "Boss@example.org"]) == 0
    token = capsys.readouterr().out.strip().split("#")[1]
    body = {"token": token, "name": "Boss", "password": "a long enough password"}
    created = client.post("/api/auth/accept-invite", json=body).json()
    assert (created["email"], created["role"]) == ("boss@example.org", Role.ADMIN)
    assert cli.main(["invite-admin", "boss@example.org"]) == 1
    assert cli.main(["reset-password", "boss@example.org"]) == 0
    assert "/reset-password#" in capsys.readouterr().out
