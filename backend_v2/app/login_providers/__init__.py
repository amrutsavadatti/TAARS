"""The ways an owner can sign in. Each one only answers "which owner is this?".

To add one, write a class that fits LoginProvider and add it to PROVIDERS.
The session, the cookie and the lockout are shared, in app/api/login.py.
"""

from app.login_providers.base import AccountExists, LoginProvider
from app.login_providers.password import PasswordProvider

PROVIDERS: tuple[LoginProvider, ...] = (PasswordProvider(),)

__all__ = ["PROVIDERS", "AccountExists", "LoginProvider"]
