import os


def env_flag(name: str, default: bool = False) -> bool:
    """Прочитать логическое значение из переменной окружения."""
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


secret_key = os.getenv("SECRET_KEY")
if not secret_key or len(secret_key) < 32:
    raise RuntimeError("SECRET_KEY обязателен и должен содержать не менее 32 символов.")
SECRET_KEY: str = secret_key

database_url = os.getenv("DATABASE_URL")
if not database_url:
    raise RuntimeError(
        "Переменная DATABASE_URL обязательна. Пример: postgresql://lms:lms@localhost:5432/lms"
    )
DATABASE_URL: str = database_url

SEED_DEMO_DATA = env_flag("SEED_DEMO_DATA", default=True)
JWT_ISSUER = os.getenv("JWT_ISSUER", "library-lms")
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "library-lms-web")
JWT_TTL_MINUTES = int(os.getenv("JWT_TTL_MINUTES", "30"))
APP_VERSION = os.getenv("APP_VERSION", "development")
