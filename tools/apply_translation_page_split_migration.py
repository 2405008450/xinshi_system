"""仅创建逐页拆单表和项目索引。"""
import argparse
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.apply_translation_requirement_migration import verify_target


def apply_migration(connection):
    from translation_page_split import TranslationPageSplit
    TranslationPageSplit.__table__.create(connection, checkfirst=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--confirm-target', required=True)
    parser.add_argument('--expected-commit', required=True)
    parser.add_argument('--check-only', action='store_true')
    args = parser.parse_args()
    engine = verify_target(args)
    from sqlalchemy import inspect, text
    from translation_page_split import TranslationPageSplit
    table = TranslationPageSplit.__tablename__
    with engine.begin() as connection:
        print(table, 'exists_before=', inspect(connection).has_table(table))
        if not args.check_only:
            connection.execute(text("SET LOCAL lock_timeout='5s'"))
            connection.execute(text("SET LOCAL statement_timeout='30s'"))
            apply_migration(connection)
            fields = {r['name'] for r in inspect(connection).get_columns(table)}
            if fields != set(TranslationPageSplit.__table__.columns.keys()):
                raise SystemExit('逐页拆单表字段不匹配，未更改原表')
    with engine.connect() as connection:
        print(table, 'exists_after=', inspect(connection).has_table(table))
