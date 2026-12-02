from sqlalchemy import create_engine, text

db_url = 'postgresql://postgres:Mayank2487%40@localhost:5432/fpo360'
engine = create_engine(db_url)

TABLES = ['users', 'roles', 'role_permissions', 'permissions', 'organizations',
          'financial_years', 'alembic_version', 'accounts', 'farmers', 'procurements']

with engine.connect() as conn:
    for t in TABLES:
        r = conn.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = :t ORDER BY ordinal_position"
        ), {'t': t})
        print(f'=== {t} COLUMNS ===')
        print([row[0] for row in r])
        print()

    print('=== ALEMBIC VERSION ===')
    r = conn.execute(text('SELECT * FROM alembic_version'))
    print([tuple(row) for row in r])
    print()

    print('=== USERS ===')
    r = conn.execute(text('SELECT * FROM users ORDER BY id'))
    cols = r.keys()
    for row in r:
        print(dict(zip(cols, row)))
    print()

    print('=== ROLES ===')
    r = conn.execute(text('SELECT * FROM roles ORDER BY id'))
    cols = r.keys()
    for row in r:
        print(dict(zip(cols, row)))
    print()

    print('=== ORGANIZATIONS ===')
    r = conn.execute(text('SELECT * FROM organizations ORDER BY id'))
    cols = r.keys()
    for row in r:
        print(dict(zip(cols, row)))
    print()

    print('=== FINANCIAL YEARS ===')
    r = conn.execute(text('SELECT * FROM financial_years ORDER BY id'))
    cols = r.keys()
    for row in r:
        print(dict(zip(cols, row)))
