"""PostgreSQL checks for additive Farmer/Village history protections."""
import os
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from postgres_test_safety import validate_test_database_url


DATABASE_ENV = "GEOGRAPHY_TEST_DATABASE_URL"


class FarmerVillageIntegrityPostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        value = os.getenv(DATABASE_ENV)
        if not value:
            raise unittest.SkipTest(f"{DATABASE_ENV} is not configured")
        cls.url = validate_test_database_url(value)
        cls.engine = create_engine(cls.url)
        migration_path = Path(__file__).parents[1] / "migrations" / "versions" / "0021_farmer_village_delete_and_duplicate_guards.py"
        spec = spec_from_file_location("farmer_village_integrity_0021_test", migration_path)
        cls.migration = module_from_spec(spec)
        spec.loader.exec_module(cls.migration)

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "engine"):
            validate_test_database_url(os.getenv(DATABASE_ENV))
            cls.engine.dispose()

    def test_upgrade_restricts_deletes_and_blocks_case_insensitive_village_duplicates(self):
        validate_test_database_url(os.getenv(DATABASE_ENV))
        schema = "farmer_village_" + uuid4().hex
        try:
            with self.engine.connect() as conn:
                conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
                conn.exec_driver_sql(f'SET search_path TO "{schema}"')
                conn.execute(text("CREATE TABLE villages (id integer PRIMARY KEY, village_name varchar(150) NOT NULL, gram_panchayat_id integer)"))
                conn.execute(text("CREATE TABLE farmers (id integer PRIMARY KEY, village_id integer CONSTRAINT farmers_village_id_fkey REFERENCES villages(id) ON DELETE SET NULL)"))
                conn.execute(text("CREATE TABLE shareholders (id integer PRIMARY KEY, farmer_id integer NOT NULL CONSTRAINT shareholders_farmer_id_fkey REFERENCES farmers(id) ON DELETE CASCADE)"))
                conn.execute(text("CREATE TABLE farmer_crops (id integer PRIMARY KEY, farmer_id integer NOT NULL CONSTRAINT farmer_crops_farmer_id_fkey REFERENCES farmers(id) ON DELETE CASCADE)"))
                conn.execute(text("CREATE TABLE procurements (id integer PRIMARY KEY, farmer_id integer NOT NULL CONSTRAINT fk_procurement_farmer REFERENCES farmers(id) ON DELETE CASCADE)"))
                conn.execute(text("CREATE TABLE payments (id integer PRIMARY KEY, farmer_id integer NOT NULL CONSTRAINT fk_payment_farmer REFERENCES farmers(id) ON DELETE CASCADE)"))
                conn.execute(text("INSERT INTO villages VALUES (1,'Legacy Village',NULL),(2,'Legacy Village',NULL)"))
                conn.execute(text("INSERT INTO farmers VALUES (1,1)"))
                conn.execute(text("INSERT INTO shareholders VALUES (1,1)"))
                conn.execute(text("INSERT INTO farmer_crops VALUES (1,1)"))
                conn.execute(text("INSERT INTO procurements VALUES (1,1)"))
                conn.execute(text("INSERT INTO payments VALUES (1,1)"))
                conn.commit()

                with Operations.context(MigrationContext.configure(conn)):
                    self.migration.upgrade()
                conn.commit()

                fk_rules = {}
                for table in ("farmers", "shareholders", "farmer_crops", "procurements", "payments"):
                    for fk in inspect(conn).get_foreign_keys(table, schema=schema):
                        if fk.get("referred_table") == "farmers" or table == "farmers":
                            fk_rules[(table, fk["constrained_columns"][0])] = (fk.get("options") or {}).get("ondelete")
                self.assertEqual("RESTRICT", fk_rules[("farmers", "village_id")])
                for table, column in (("shareholders", "farmer_id"), ("farmer_crops", "farmer_id"),
                                      ("procurements", "farmer_id"), ("payments", "farmer_id")):
                    self.assertEqual("RESTRICT", fk_rules[(table, column)])

                conn.execute(text("INSERT INTO villages VALUES (3,'Rampur',7)")); conn.commit()
                with self.assertRaises(IntegrityError):
                    conn.execute(text("INSERT INTO villages VALUES (4,'  RAMPUR  ',7)"))
                conn.rollback()
                with self.assertRaises(IntegrityError):
                    conn.execute(text("DELETE FROM farmers WHERE id=1"))
                conn.rollback()
                with self.assertRaises(IntegrityError):
                    conn.execute(text("DELETE FROM villages WHERE id=1"))
                conn.rollback()
                self.assertEqual(1, conn.execute(text("SELECT count(*) FROM farmers WHERE id=1")).scalar_one())
                self.assertEqual(1, conn.execute(text("SELECT count(*) FROM procurements WHERE farmer_id=1")).scalar_one())
                self.assertEqual(1, conn.execute(text("SELECT count(*) FROM payments WHERE farmer_id=1")).scalar_one())
                self.assertEqual(2, conn.execute(text("SELECT count(*) FROM villages WHERE gram_panchayat_id IS NULL")).scalar_one())

                with Operations.context(MigrationContext.configure(conn)):
                    self.migration.downgrade()
                conn.commit()
                self.assertEqual(1, conn.execute(text("SELECT count(*) FROM farmers")).scalar_one())
                self.assertEqual(1, conn.execute(text("SELECT count(*) FROM shareholders")).scalar_one())
                self.assertEqual(1, conn.execute(text("SELECT count(*) FROM farmer_crops")).scalar_one())
                self.assertEqual(1, conn.execute(text("SELECT count(*) FROM procurements")).scalar_one())
                self.assertEqual(1, conn.execute(text("SELECT count(*) FROM payments")).scalar_one())
                self.assertNotIn("uq_villages_gp_lower_name", {item["name"] for item in inspect(conn).get_indexes("villages", schema=schema)})
                conn.exec_driver_sql("RESET search_path")
                conn.commit()
        finally:
            validate_test_database_url(os.getenv(DATABASE_ENV))
            with self.engine.connect() as conn:
                conn.exec_driver_sql("RESET search_path")
                conn.exec_driver_sql(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
                conn.commit()


if __name__ == "__main__":
    unittest.main()
