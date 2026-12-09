"""Migration 0020 validation on an explicitly configured disposable PostgreSQL DB."""
import os
import unittest
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from uuid import uuid4

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from postgres_test_safety import validate_test_database_url


DATABASE_ENV = "GEOGRAPHY_TEST_DATABASE_URL"


class MinistryGeographyMigrationPostgreSQLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        value = os.getenv(DATABASE_ENV)
        if not value:
            raise unittest.SkipTest(f"{DATABASE_ENV} is not configured")
        cls.url = validate_test_database_url(value)
        cls.engine = create_engine(cls.url)
        path = Path(__file__).parents[1] / "migrations" / "versions" / "0020_lgd_blocks_and_organization_gram_panchayats.py"
        spec = spec_from_file_location("ministry_geography_migration_0020_test", path)
        cls.migration = module_from_spec(spec)
        spec.loader.exec_module(cls.migration)

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "engine"):
            validate_test_database_url(os.getenv(DATABASE_ENV))
            cls.engine.dispose()

    def test_0020_additive_hierarchy_constraints_and_organization_locations(self):
        validate_test_database_url(os.getenv(DATABASE_ENV))
        schema = "ministry_mig_" + uuid4().hex
        try:
            with self.engine.connect() as conn:
                conn.exec_driver_sql(f'CREATE SCHEMA "{schema}"')
                conn.exec_driver_sql(f'SET search_path TO "{schema}"')
                conn.execute(text("CREATE TABLE organizations (id integer PRIMARY KEY, organization_name varchar(255) NOT NULL, registration_number varchar(100) NOT NULL UNIQUE, state varchar(100), district varchar(100))"))
                conn.execute(text("CREATE TABLE master_states (id integer PRIMARY KEY, state_name varchar(100) NOT NULL UNIQUE, state_code varchar(10) UNIQUE)"))
                conn.execute(text("CREATE TABLE master_districts (id integer PRIMARY KEY, district_name varchar(150) NOT NULL, state_id integer NOT NULL REFERENCES master_states(id))"))
                conn.execute(text("CREATE TABLE master_blocks (id integer PRIMARY KEY, block_name varchar(150) NOT NULL, district_id integer NOT NULL REFERENCES master_districts(id))"))
                conn.execute(text("CREATE TABLE master_gram_panchayats (id integer PRIMARY KEY, gram_panchayat_name varchar(150) NOT NULL, block_id integer NOT NULL REFERENCES master_blocks(id) ON DELETE RESTRICT, created_at timestamptz DEFAULT now(), CONSTRAINT uq_gp_block_name UNIQUE (block_id, gram_panchayat_name))"))
                conn.execute(text("CREATE TABLE villages (id integer PRIMARY KEY, gram_panchayat_id integer, pin_code varchar(6))"))
                conn.execute(text("CREATE TABLE farmers (id integer PRIMARY KEY)"))
                conn.execute(text("INSERT INTO organizations VALUES (1,'First','F-1',NULL,NULL),(2,'Second','F-2',NULL,NULL)"))
                conn.execute(text("INSERT INTO master_states VALUES (1,'State One','XX'),(2,'State Two','YY')"))
                conn.execute(text("INSERT INTO master_districts VALUES (1,'District One',1),(2,'District Two',2)"))
                conn.execute(text("INSERT INTO master_blocks VALUES (1,'Block One',1),(2,'Block Two',2)"))
                conn.execute(text("INSERT INTO villages VALUES (1,NULL,NULL)"))
                conn.commit()

                with Operations.context(MigrationContext.configure(conn)):
                    self.migration.upgrade()

                inspector = inspect(conn)
                self.assertIn("ministry_state_code", {item["name"] for item in inspector.get_columns("master_states", schema=schema)})
                self.assertIn("ministry_district_code", {item["name"] for item in inspector.get_columns("master_districts", schema=schema)})
                self.assertTrue({"state_id", "district_id", "block_id"}.issubset(
                    {item["name"] for item in inspector.get_columns("organizations", schema=schema)}
                ))
                conn.execute(text("UPDATE villages SET gram_panchayat_id=NULL WHERE id=1"))
                conn.execute(text("UPDATE master_states SET ministry_state_code='01' WHERE id=1"))
                conn.execute(text("UPDATE master_states SET ministry_state_code='02' WHERE id=2"))
                conn.execute(text("UPDATE master_districts SET ministry_district_code='575' WHERE id IN (1,2)"))
                conn.execute(text("UPDATE organizations SET state_id=1,district_id=1,block_id=1 WHERE id=1"))
                conn.execute(text("INSERT INTO master_blocks(id,block_name,district_id,lgd_block_code) VALUES (3,'Repeated Code A',1,'7001'),(4,'Repeated Code B',2,'7001')"))
                conn.execute(text("INSERT INTO master_gram_panchayats(id,gram_panchayat_name,block_id,organization_id) VALUES (1,'Shared Name',1,1),(2,'Shared Name',1,2)"))
                conn.commit()
                self.assertEqual(1, conn.execute(text("SELECT count(*) FROM villages WHERE id=1")).scalar_one())
                with self.assertRaises(Exception):
                    conn.execute(text("INSERT INTO master_blocks(id,block_name,district_id,lgd_block_code) VALUES (5,'Duplicate',1,'7001')"))
                conn.rollback()

                # Downgrade is supported only after Ministry-only metadata and
                # organization geography references are cleared. Legacy rows
                # must remain present throughout the round trip.
                conn.execute(text("UPDATE organizations SET state_id=NULL,district_id=NULL,block_id=NULL"))
                conn.execute(text("UPDATE master_states SET ministry_state_code=NULL"))
                conn.execute(text("UPDATE master_districts SET ministry_district_code=NULL"))
                conn.execute(text("UPDATE master_blocks SET lgd_block_code=NULL,lgd_block_version=NULL,lgd_district_code=NULL,block_name_local=NULL,source_archive=NULL,source_file=NULL,source_sha256=NULL"))
                conn.execute(text("DELETE FROM master_gram_panchayats"))
                conn.commit()
                with Operations.context(MigrationContext.configure(conn)):
                    self.migration.downgrade()
                self.assertEqual(2, conn.execute(text("SELECT count(*) FROM organizations")).scalar_one())
                self.assertEqual(2, conn.execute(text("SELECT count(*) FROM master_states")).scalar_one())
                self.assertEqual(2, conn.execute(text("SELECT count(*) FROM master_districts")).scalar_one())
                self.assertEqual(4, conn.execute(text("SELECT count(*) FROM master_blocks")).scalar_one())
                self.assertEqual(1, conn.execute(text("SELECT count(*) FROM villages")).scalar_one())
                self.assertFalse({item["name"] for item in inspect(conn).get_columns("organizations", schema=schema)} & {"state_id", "district_id", "block_id"})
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
