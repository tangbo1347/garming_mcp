"""Shared Garmin login setup.

garminconnect 0.3.2 hardcodes the DI token endpoint to diauth.garmin.com. Service
tickets issued by sso.garmin.cn are rejected there ("invalid service ticket provided"),
so for China accounts the endpoint must point at diauth.garmin.cn.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv
import garminconnect.client as _gc
from garminconnect import Garmin

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

TOKEN_DIR = os.getenv("GARMIN_TOKEN_DIR", str(BASE_DIR / ".garmin_tokens"))
IS_CN = os.getenv("GARMIN_IS_CN", "true").lower() != "false"

if IS_CN:
    _gc.DI_TOKEN_URL = "https://diauth.garmin.cn/di-oauth2-service/oauth/token"


def make_client(prompt_mfa: Callable[[], str] | None = None) -> Garmin:
    """Create a logged-in client, reusing cached tokens from TOKEN_DIR when present."""
    g = Garmin(
        os.getenv("GARMIN_EMAIL"),
        os.getenv("GARMIN_PASSWORD"),
        is_cn=IS_CN,
        prompt_mfa=prompt_mfa,
    )
    g.login(TOKEN_DIR)
    return g
