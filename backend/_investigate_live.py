from sqlalchemy import create_engine, text

db_url = 'postgresql://postgres:Mayank2487%40@localhost:5432/fpo360'
engine = create_engine(db_url)


def show(conn, label, sql):
    print(label)
    r = conn.execute(text(sql))
    cols = r.keys()
    rows = r.fetchall()
    for row in rows:
        print(dict(zip(cols, row)))
    print()


with engine.connect() as conn:
    for t in ['journal_entries', 'journal_lines', 'inventory_ledger', 'sales', 'payments']:
        r = conn.execute(text(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_name = :t ORDER BY ordinal_position"
        ), {'t': t})
        print(f'=== {t} COLUMNS ===')
        print([(row[0], row[1]) for row in r])
        print()

    show(conn, '=== JOURNAL_ENTRIES ===', 'SELECT * FROM journal_entries ORDER BY id')
    show(conn, '=== JOURNAL_LINES ===', 'SELECT * FROM journal_lines ORDER BY id')
    show(conn, '=== INVENTORY_LEDGER ===', 'SELECT * FROM inventory_ledger ORDER BY id')
    show(conn, '=== SALES ===', 'SELECT * FROM sales ORDER BY id')
    show(conn, '=== PAYMENTS ===', 'SELECT * FROM payments ORDER BY id')
