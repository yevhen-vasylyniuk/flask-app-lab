"""CLI-команди: flask make-admin <username>, flask seed-demo."""
import click

from app import db
from app.users.models import User, ROLE_ADMIN, ROLE_USER


def register_commands(app):
    @app.cli.command("make-admin")
    @click.argument("username")
    @click.option("--revoke", is_flag=True, help="Забрати права адміністратора.")
    def make_admin(username, revoke):
        """Призначає користувачу роль адміністратора."""
        user = db.session.scalar(db.select(User).where(User.username == username))
        if user is None:
            raise click.ClickException(f"Користувача {username} не знайдено.")
        user.role = ROLE_USER if revoke else ROLE_ADMIN
        db.session.commit()
        click.echo(f"{username}: роль {user.role}")

    @app.cli.command("seed-demo")
    def seed_demo_command():
        """Наповнює базу демонстраційними користувачами, постами, коментарями та лайками."""
        from app.demo import seed_demo, DEMO_PASSWORD
        stats = seed_demo()
        click.echo("Демо-дані додано: " + ", ".join(f"{key}={value}" for key, value in stats.items()))
        click.echo(f"Пароль нових демо-користувачів: {DEMO_PASSWORD}")
