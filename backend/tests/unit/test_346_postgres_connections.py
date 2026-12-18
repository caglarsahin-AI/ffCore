"""FOLLOWUP-346: the product compose sets Postgres's `max_connections`, 200 unless told otherwise.

The FFCore processes open up to 95 connections and LiteLLM its own (docs/kurulum.md, "Database
connections"); Postgres's default of 100 was raised by hand after each installation."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]


def test_346_compose_gives_postgres_its_connection_limit():
    compose = yaml.safe_load((ROOT / "deploy/docker-compose.yml").read_text(encoding="utf-8"))
    assert compose["services"]["postgres"]["command"] == [
        "postgres",
        "-c",
        "max_connections=${POSTGRES_MAX_CONNECTIONS:-200}",
    ]


def test_346_the_manual_step_is_gone_and_the_setting_is_documented():
    guide = (ROOT / "docs/kurulum.md").read_text(encoding="utf-8")
    assert "ALTER SYSTEM SET" not in guide
    assert "POSTGRES_MAX_CONNECTIONS" in guide
