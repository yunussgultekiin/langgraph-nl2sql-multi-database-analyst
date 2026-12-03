from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(frozen=True)

    app_db_host: str
    app_db_port: int
    app_db_name: str
    app_db_user: str
    app_db_password: SecretStr
    backend_internal_url: str
    llm_api_key: SecretStr = SecretStr("")
    llm_base_url: str = ""
    llm_model: str = ""
    embedding_model: str = ""
