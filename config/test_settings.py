"""Configuração isolada para testes; não se conecta ao banco do bar."""

import os

os.environ.setdefault("DB_PASSWORD", "somente-testes")

from .settings import *  # noqa: F403,F401

DATABASES = {
    "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
}
