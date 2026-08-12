"""Load the offline fictional starter account for an existing local user."""

import argparse

from sqlalchemy import func, select

from app.db.models import User
from app.db.session import SessionLocal
from app.modules.identity.demo import seed_fictional_demo


def seed(user_email: str) -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(func.lower(User.email) == user_email.lower()))
        if user is None:
            raise RuntimeError("找不到该邮箱对应的本地用户")
        seed_fictional_demo(db, user.id)
        db.commit()
        print("已载入离线虚构演示账户。所有股票、行情和成交均为合成数据。")


def main() -> None:
    parser = argparse.ArgumentParser(description="为现有用户创建离线虚构演示账户")
    parser.add_argument("--user-email", required=True, help="本地用户邮箱，不会写入仓库")
    args = parser.parse_args()
    seed(args.user_email.strip())


if __name__ == "__main__":
    main()
