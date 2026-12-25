"""The migrations on a real Postgres, starting from data as older versions left it."""
import os
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, make_url, text

from app.core.config import get_settings
from app.core.database import Base
from app.domains.jobs.filters import JobFilters

pytestmark = pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="needs Postgres")

ROOT = Path(__file__).parent.parent


@pytest.fixture
def config() -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    return config


@pytest.fixture
def engine(monkeypatch):
    """A new, empty database next to the test database."""
    url = make_url(os.environ["TEST_DATABASE_URL"])
    name = f"migrations_{uuid.uuid4().hex[:8]}"
    server = create_engine(url, isolation_level="AUTOCOMMIT")
    with server.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    url = url.set(database=name)
    monkeypatch.setattr(get_settings(), "DATABASE_URL", url.render_as_string(hide_password=False))
    engine = create_engine(url)
    yield engine
    engine.dispose()
    with server.connect() as connection:
        connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    server.dispose()


def test_logins_and_emails_move_over(engine, config):
    command.upgrade(config, "0005")
    people = [  # email, name, token, password, days since the last login
        ("Guest@Example.com ", "guest", "t1", None, 1),
        ("ravi@example.com", "old account", "t2", "scrypt$old", 9),
        ("Ravi@Example.com", "new account", "t3", "scrypt$new", 1),
        ("priya@example.com", "only account", "t4", "scrypt$only", 1),
    ]
    with engine.begin() as db:
        for email, name, token, password, days in people:
            db.execute(text(
                "INSERT INTO candidates (id, email, full_name, api_token_hash, password_hash, updated_at) "
                "VALUES (gen_random_uuid(), :email, :name, :token, :password, now() - make_interval(days => :days))"
            ), dict(email=email, name=name, token=token, password=password, days=days))

    command.upgrade(config, "head")

    with engine.connect() as db:
        emails = dict(db.execute(text("SELECT full_name, email FROM candidates")).tuples().all())
        assert emails["guest"] == "guest@example.com"
        assert emails["new account"] == "ravi@example.com"
        assert emails["old account"].startswith("replaced-")  # kept, but no longer in the way
        assert emails["only account"] == "priya@example.com"
        logins = db.execute(text(
            "SELECT c.full_name, l.token_hash, l.expires_at > now() + interval '29 days' "
            "FROM logins l JOIN candidates c ON c.id = l.candidate_id ORDER BY l.token_hash"
        )).tuples().all()
        assert logins == [
            ("guest", "t1", True), ("old account", "t2", True), ("new account", "t3", True), ("only account", "t4", True),
        ]


def test_alerts_keep_their_filters(engine, config):
    command.upgrade(config, "0006")
    old = [
        '{"location": "Delhi, India", "title_keyword": "python", "work_model": null, "sources": ["Okta"]}',
        '{"location": null, "title_keyword": "", "work_model": "remote", "sources": []}',
        "{}",
    ]
    with engine.begin() as db:
        db.execute(text("INSERT INTO candidates (id, email, full_name) VALUES (gen_random_uuid(), 'a@example.com', 'A')"))
        db.execute(text(
            "INSERT INTO resumes (id, candidate_id, file_name, file_path, status) "
            "SELECT gen_random_uuid(), id, 'cv.pdf', '', 'ready' FROM candidates"
        ))
        for n, filters in enumerate(old):
            db.execute(text(
                "INSERT INTO subscriptions (id, candidate_id, resume_id, filters, frequency, created_at) "
                "SELECT gen_random_uuid(), candidate_id, id, CAST(:filters AS jsonb), 'instant', "
                "now() + make_interval(secs => :n) FROM resumes"
            ), dict(filters=filters, n=n))

    command.upgrade(config, "head")

    with engine.connect() as db:
        rows = db.execute(text("SELECT filters, frequency, secret FROM subscriptions ORDER BY created_at")).all()
    assert [row.filters for row in rows] == [
        {"q": "python", "location": ["Delhi, India"], "sources": ["Okta"]}, {"work_model": "remote"}, {},
    ]
    assert {row.frequency for row in rows} == {"daily"}
    assert len({row.secret for row in rows}) == 3 and all(len(row.secret) == 64 for row in rows)
    for row in rows:
        JobFilters(**row.filters)  # refuses unknown names


def test_jobs_and_refreshes_move_over(engine, config):
    command.upgrade(config, "0007")
    jobs = [("a", "Bangalore, India", "on-site", True), ("b", "Pune / Noida", "remote", True), ("c", "Delhi", "hybrid", False)]
    with engine.begin() as db:
        for source_id, location, model, is_open in jobs:
            db.execute(text(
                "INSERT INTO jobs (id, title, company, description, technical_skills, required_experience_years, source, "
                "source_id, location, work_model, is_active, embedding) VALUES (gen_random_uuid(), 'SRE', 'Acme', 'x', '[]', 0, "
                "'Acme', :id, :location, :model, :open, CASE WHEN :id = 'b' THEN array_fill(1, ARRAY[384])::vector END)"
            ), dict(id=source_id, location=location, model=model, open=is_open))
        db.execute(text("INSERT INTO scrape_runs (id, tier) VALUES (gen_random_uuid(), 'paid'), (gen_random_uuid(), 'free')"))
        db.execute(text("INSERT INTO candidates (id, email, full_name) VALUES (gen_random_uuid(), 'a@example.com', 'A')"))
        db.execute(text(
            "INSERT INTO resumes (id, candidate_id, file_name, file_path, status, embedding) "
            "SELECT gen_random_uuid(), id, 'cv.pdf', '', 'ready', array_fill(1, ARRAY[384])::vector FROM candidates"
        ))
        db.execute(text(
            "INSERT INTO subscriptions (id, candidate_id, resume_id, filters, secret) "
            """SELECT gen_random_uuid(), candidate_id, id, '{"q": "go", "industry": "Tech"}', 's' FROM resumes"""
        ))

    command.upgrade(config, "head")

    with engine.connect() as db:
        def rows(query: str) -> list:
            return db.execute(text(query)).tuples().all()

        assert rows("SELECT source_id, work_model FROM jobs ORDER BY 1") == [("a", None), ("b", "remote"), ("c", "hybrid")]
        assert rows("SELECT source_id, place FROM job_places JOIN jobs ON jobs.id = job_id ORDER BY 1, 2") == [
            ("a", "Bengaluru"), ("a", "India"), ("b", "India"), ("b", "Noida"), ("b", "Pune"), ("b", "Remote"),
        ]
        # Old vectors stay in use until their turn comes.
        assert rows("SELECT source_id FROM jobs WHERE vector_key = 'shared-words:old'") == [("b",)]
        assert rows("SELECT vector_key FROM resumes") == [("shared-words:old",)]
        assert rows("SELECT tier, paid, state FROM scrape_runs ORDER BY 1") == [("free", False, "done"), ("paid", True, "done")]
        assert rows("SELECT filters FROM subscriptions") == [({"q": "go"},)]


def test_texts_of_old_resumes_go_and_nothing_else(engine, config):
    command.upgrade(config, "0008")
    with engine.begin() as db:
        db.execute(text("INSERT INTO candidates (id, email, full_name) VALUES (gen_random_uuid(), 'a@example.com', 'A')"))
        for name, uploaded in [("a.pdf", "2026-12-24 23:59+05:30"), ("b.pdf", "2026-12-25 00:00+05:30")]:
            db.execute(text(
                "INSERT INTO resumes (id, candidate_id, file_name, file_path, status, raw_text, parsed_data, embedding, created_at) "
                """SELECT gen_random_uuid(), id, :name, '', 'ready', 'My address', '{"technical_skills": ["Go"]}', """
                "array_fill(1, ARRAY[384])::vector, CAST(:uploaded AS timestamptz) FROM candidates"
            ), dict(name=name, uploaded=uploaded))

    def resumes(what: str) -> list:
        with engine.connect() as db:
            return db.execute(text(f"SELECT {what} FROM resumes r ORDER BY file_name")).scalars().all()

    everything_else = resumes("to_jsonb(r) - 'raw_text'")
    command.upgrade(config, "0009")
    assert resumes("raw_text") == [None, "My address"]  # the limit is midnight in India
    command.upgrade(config, "0010")
    assert resumes("raw_text") == [None, None]
    assert resumes("to_jsonb(r) - 'raw_text'") == everything_else


def test_unused_columns_go_and_every_row_stays(engine, config):
    command.upgrade(config, "0010")
    with engine.begin() as db:
        for row in (
            "candidates (id, email, full_name, api_token_hash) VALUES (gen_random_uuid(), 'a@example.com', 'A', 'old')",
            "resumes (id, candidate_id, file_name, file_path, status) SELECT gen_random_uuid(), id, 'cv.pdf', '', 'ready' FROM candidates",
            "jobs (id, title, company, description, source, source_id) VALUES (gen_random_uuid(), 'SRE', 'Acme', 'x', 'Acme', '1')",
            "job_matches (id, resume_id, job_id, match_score, hard_filter_passed) SELECT gen_random_uuid(), r.id, j.id, 50, true FROM resumes r, jobs j",
            "job_boards (id, name, label) VALUES (gen_random_uuid(), 'acme', 'Acme')",
            "scrape_runs (id, tier, returned) VALUES (gen_random_uuid(), 'free', 5)",
        ):
            db.execute(text(f"INSERT INTO {row}"))

    def rows() -> list:
        """Everything that is left, without the columns that go."""
        gone = "'{api_token_hash,raw_text,is_remote,industry,company_rating,company_size,returned,inserted,updated}'::text[]"
        with engine.connect() as db:
            return [db.execute(text(f"SELECT to_jsonb(t) - {gone} FROM {table} t")).scalar_one()
                    for table in ("candidates", "resumes", "jobs", "scrape_runs")]

    before = rows()
    command.upgrade(config, "0011")
    assert rows() == before


def test_every_step_can_be_undone_and_repeated(engine, config):
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")


def test_models_and_migrations_describe_the_same_tables(engine, config):
    command.upgrade(config, "head")
    with engine.connect() as db:
        context = MigrationContext.configure(db, opts={"compare_type": True})
        found = compare_metadata(context, Base.metadata)
    differences = set()
    for difference in found:
        if isinstance(difference, list):  # changes to a column: type, default, "may be empty"
            differences |= {(kind, table, column) for kind, _, table, column, *_ in difference if kind != "modify_nullable"}
        else:
            kind, item = difference[0], difference[-1]
            table = getattr(item, "table", None)
            differences.add((kind, table.name if table is not None else item.name, item.name))
    assert differences == set()
