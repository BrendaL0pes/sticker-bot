from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuração lida de variáveis de ambiente (ou do arquivo .env)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        str_strip_whitespace=True,
    )

    # Obrigatórias na Etapa 2
    verify_token: str  # texto que você inventa e cadastra no painel da Meta
    app_secret: str  # Configurações do app > Básico > Chave secreta do app

    # Serão usadas nas Etapas 3 e 4 (baixar mídia e enviar a figurinha)
    whatsapp_token: str = ""
    phone_number_id: str = ""
    graph_api_version: str = ""
    ffmpeg_path: str = "ffmpeg"

    # Ajuda no aprendizado: imprime o JSON completo de cada evento recebido.
    # Deixe false depois, porque o payload contém telefones.
    log_payloads: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
