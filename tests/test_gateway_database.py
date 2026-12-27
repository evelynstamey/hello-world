"""gateway/database.sql, run by a real psql against a real Postgres."""

import os
import subprocess

import psycopg
import pytest

import harness


@pytest.fixture(scope="module")
def postgres(tmp_path_factory, free_port):
    """A Postgres of its own, which already holds a table of the Publisher's."""
    with harness.postgres(tmp_path_factory.mktemp("postgres"), free_port()) as url:
        with psycopg.connect(url, autocommit=True) as connection:
            connection.execute("CREATE TABLE orders AS SELECT 1 AS id")
        yield url


def run_script(url, password_file):
    subprocess.run(
        ["psql", "-q", "-d", url, "-f", harness.ROOT / "gateway/database.sql"],
        check=True,
        stdout=subprocess.DEVNULL,
        env={**os.environ, "GATEWAY_DATABASE_PASSWORD_FILE": str(password_file)},
    )


def test_the_ai_gateway_gets_a_database_and_cannot_enter_the_publishers(
    postgres, tmp_path
):
    password_file = tmp_path / "password"
    password_file.write_text("it's a $made-up` \\one")
    run_script(postgres, password_file)
    run_script(postgres, password_file)  # every start runs it again

    mine = postgres.replace("postgres@", "gateway@").rsplit("/", 1)[0]
    with psycopg.connect(f"{mine}/gateway", autocommit=True) as connection:
        connection.execute("CREATE TABLE ai_calls (id int)")
    with pytest.raises(psycopg.OperationalError, match="CONNECT"):
        psycopg.connect(f"{mine}/postgres")
    with psycopg.connect(postgres) as connection:
        assert connection.execute("SELECT id FROM orders").fetchall() == [(1,)]
