# Database commands:  flask --app run init-db | seed | reset-db | copy-staff
# (staff/customer import commands are in staff_import.py)
import click
from flask import current_app
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url

from .extensions import db


# ---- Helpers ----
def create_database_if_missing():
    """MySQL only: CREATE DATABASE so you don't have to do it by hand."""
    url = make_url(current_app.config["SQLALCHEMY_DATABASE_URI"])
    if not url.drivername.startswith("mysql"):
        return
    # same server/login, but no database selected (it may not exist yet)
    server = create_engine(URL.create(url.drivername, url.username, url.password, url.host, url.port, query=url.query))
    with server.connect() as conn:
        conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{url.database}` "
                          "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
    server.dispose()
    click.echo(f"Database '{url.database}' is ready.")


def add_missing_columns():
    """create_all() never changes existing tables; add any new model columns so old databases keep working."""
    insp = inspect(db.engine)
    with db.engine.begin() as conn:
        for table in db.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            existing = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in existing:
                    continue
                ddl = f"ALTER TABLE {table.name} ADD COLUMN {col.name} {col.type.compile(db.engine.dialect)}"
                if col.unique and db.engine.dialect.name != "sqlite":
                    ddl += " UNIQUE"
                conn.execute(text(ddl))
                click.echo(f"Added column {table.name}.{col.name}")


def lock_public_api():
    """Postgres (Supabase) only: turn on row level security for every table.

    Supabase also publishes the tables through its own REST API using the public "anon" key. With RLS on and
    no policies, that API sees nothing; the Flask app connects as the table owner, which RLS doesn't restrict."""
    if db.engine.dialect.name != "postgresql":
        return
    with db.engine.begin() as conn:
        for table in db.metadata.sorted_tables:
            conn.execute(text(f'ALTER TABLE "{table.name}" ENABLE ROW LEVEL SECURITY'))
    click.echo("Row level security is on for all tables.")


# ---- Copy staff from the old MySQL database (e.g. into Supabase) ----
def copy_staff(source_url):
    """Copy staff accounts from another database into this one, by employee no.

    Copied: employee no., names, job title, email, phone, department and role, plus department names, role names
    and Settings values. NOT copied: passwords (staff create one at first login, confirming their surname),
    orders, wallet top-ups, client companies/contractors and photos. Safe to run again: existing staff are updated."""
    from .models import Company, Department, Role, Setting, User
    from .seed import seed
    from .staff_import import register_employees

    src = create_engine(source_url)
    with src.connect() as conn:
        users = conn.execute(text("SELECT u.employee_no, u.full_name, u.last_name, u.job_title, u.email, u.phone, "
                                  "u.department, u.role, c.code AS company FROM users u "
                                  "LEFT JOIN companies c ON c.id = u.company_id")).mappings().all()
        depts = conn.execute(text("SELECT name FROM departments")).scalars().all()
        roles = conn.execute(text("SELECT name FROM roles")).scalars().all()
        settings = dict(conn.execute(text("SELECT `key`, value FROM settings" if src.dialect.name == "mysql"
                                          else 'SELECT "key", value FROM settings')).all())
    src.dispose()

    if not User.query.first():
        seed()  # LADOL company, staff menu, roles, default settings and the Administrator from .env
    companies = {c.code: c for c in Company.query}
    ladol = companies["LADOL"]

    # names used by staff / top-ups / Settings
    have = set(db.session.scalars(db.select(Department.name)))
    db.session.add_all(Department(name=n) for n in depts if n not in have)
    have = set(db.session.scalars(db.select(Role.name)))
    db.session.add_all(Role(name=n) for n in roles if n not in have)
    for key, value in settings.items():
        row = db.session.get(Setting, key)
        if row:
            row.value = value
        else:
            db.session.add(Setting(key=key, value=value))

    # staff accounts (matched by employee no.; passwords on this side are left alone)
    added = updated = 0
    existing = {u.employee_no: u for u in User.query}
    for r in users:
        u = existing.get(r["employee_no"])
        if u:
            updated += 1
        else:
            u = User(employee_no=r["employee_no"], username=r["employee_no"])
            db.session.add(u)
            added += 1
        u.full_name, u.last_name, u.job_title = r["full_name"], r["last_name"], r["job_title"]
        u.email, u.phone, u.department, u.role = r["email"], r["phone"], r["department"], r["role"]
        u.company = companies.get(r["company"]) or ladol
    db.session.flush()
    register_employees()  # LADOL Staff List entry for every employee
    db.session.commit()
    click.echo(f"Staff copied: {added} added, {updated} updated ({len(users)} in the source). "
               f"Total staff here: {User.query.count()}.")


# ---- Command registration ----
def register_cli(app):
    from . import staff_import
    staff_import.register(app)

    # Safe to run any time: creates what's missing, never deletes data
    @app.cli.command("init-db")
    def init_db():
        """Create the MySQL database (if needed), all tables, and any new columns (+ RLS on Postgres)."""
        create_database_if_missing()
        db.create_all()
        add_missing_columns()
        lock_public_api()
        click.echo("Tables created.")

    @app.cli.command("copy-staff")
    @click.option("--source", default=None, help="SQLAlchemy URL of the old database (default: the MYSQL_* values)")
    def copy_staff_cmd(source):
        """Copy staff (employee no., names, department, role) from the old MySQL database into DATABASE_URL."""
        from .config import _mysql_url
        target = make_url(current_app.config["SQLALCHEMY_DATABASE_URI"])
        source = source or _mysql_url()
        if make_url(source).render_as_string(hide_password=False) == target.render_as_string(hide_password=False):
            raise click.ClickException("Source and target are the same database. Set DATABASE_URL to the new one.")
        click.echo(f"From: {make_url(source).render_as_string()}")
        click.echo(f"To:   {target.render_as_string()}")
        db.create_all()
        add_missing_columns()
        lock_public_api()
        copy_staff(source)

    @app.cli.command("seed")
    def seed_cmd():
        """Fill an empty database with sample data."""
        from .seed import seed
        seed()

    # DANGER: wipes the whole database (asks for confirmation)
    @app.cli.command("reset-db")
    @click.confirmation_option(prompt="This drops ALL tables and data. Continue?")
    def reset_db():
        """Drop everything, recreate tables and reseed."""
        from .seed import seed
        create_database_if_missing()
        db.drop_all()
        db.create_all()
        lock_public_api()
        seed()
