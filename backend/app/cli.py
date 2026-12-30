"""
Admin command line.

Create the first admin (needed to add reviewers and API clients):
    python -m app.cli create-user --email you@example.com --name "Your Name" --role admin
"""
import argparse
import getpass

from .database import SessionLocal, init_db
from .models import Role, User
from .security import hash_password


def create_user(email: str, name: str, role: str, password: str) -> None:
    """Insert a user with the given role (idempotent on email: updates role)."""
    init_db()
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email.lower()).first()
        if user:
            user.role = role
            print(f"Updated {email} → role={role}")
        else:
            db.add(User(email=email.lower(), full_name=name, password_hash=hash_password(password), role=role))
            print(f"Created {role} {email}")
        db.commit()
    finally:
        db.close()


def main() -> None:
    """Parse CLI args and dispatch."""
    p = argparse.ArgumentParser(prog="likenessguard")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-user")
    c.add_argument("--email", required=True)
    c.add_argument("--name", required=True)
    c.add_argument("--role", choices=[Role.OWNER, Role.REVIEWER, Role.ADMIN], default=Role.ADMIN)
    args = p.parse_args()
    if args.cmd == "create-user":
        create_user(args.email, args.name, args.role, getpass.getpass("Password: "))


if __name__ == "__main__":
    main()
