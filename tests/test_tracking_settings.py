from app.core.config import Settings


def test_tracking_settings():

    test_settings = Settings(
        database_url="sqlite:///./test.db",
        secret_key="test-secret-key",
        _env_file=None,
    )

    assert test_settings.tracking_api_base_url == "https://api.easypost.com/v2"
