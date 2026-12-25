from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from morning_paper.config import Settings

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def now():
    return datetime(2026, 12, 25, 8, 0, tzinfo=ZoneInfo("America/New_York"))


@pytest.fixture
def settings():
    return Settings(postal_code="10001", feeds=[{"name": "Sample Gazette", "url": "https://news.example/rss"}])


@pytest.fixture
def mails():
    base = {"inbox": "Personal inbox", "domain": "example.com"}
    return [
        {**base, "id": 0, "sender": "Shop", "subject": "Big sale", "body": "Save now.", "bulk": True},
        {**base, "id": 1, "sender": "Sam", "subject": "Lunch?", "body": "Are you free at noon?", "bulk": False},
        {**base, "id": 2, "sender": "Parcel", "subject": "Action required: package held", "body": "Sign by Saturday.", "bulk": False},
    ]
