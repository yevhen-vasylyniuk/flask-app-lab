"""CLI-команди: flask make-admin <username>."""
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
