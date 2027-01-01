"""Command line: python -m app.cli <command>

invite-admin EMAIL   print a link that creates an administrator (use it for the first one)
reset-password EMAIL print a password reset link
check-gold           validate the hand-checked test set and report its progress
load-gold            queue research for the checked companies in the test set
score-gold           compare finished research with the checked answers
load-demo            add made-up companies, to try the app without API keys
remove-demo          delete them again
"""

import argparse
import sys

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from app import demo, gold
from app.accounts import find_user, issue_link
from app.db import get_engine
from app.models import Role, TokenPurpose


def _email(value: str) -> str:
    try:
        return TypeAdapter(EmailStr).validate_python(value).lower()
    except ValidationError as exc:
        raise argparse.ArgumentTypeError("not a valid email address") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("invite-admin", "reset-password"):
        commands.add_parser(name).add_argument("email", type=_email)
    for name in ("check-gold", "load-gold", "score-gold", "load-demo", "remove-demo"):
        commands.add_parser(name)
    args = parser.parse_args(argv)

    if args.command == "check-gold":
        return gold.report()

    with Session(get_engine()) as db:
        if args.command == "load-gold":
            print(f"Queued {gold.load(db)} checked companies. Keep the worker running.")
            return 0
        if args.command == "load-demo":
            print(f"{demo.load(db)} made-up companies are in the register.")
            return 0
        if args.command == "remove-demo":
            print(f"Removed {demo.remove(db)} made-up companies.")
            return 0
        if args.command == "score-gold":
            return gold.report_score(db)
        user = find_user(db, args.email)
        if args.command == "invite-admin":
            if user:
                print("This person already has an account.", file=sys.stderr)
                return 1
            record, link = issue_link(db, TokenPurpose.INVITE, args.email, role=Role.ADMIN)
        else:
            if user is None or not user.is_active:
                print("No active account with this email.", file=sys.stderr)
                return 1
            record, link = issue_link(db, TokenPurpose.RESET, args.email)
        db.commit()
        print(f"Single-use link, valid until {record.expires_at:%d %b %Y %H:%M %Z}:\n{link}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
