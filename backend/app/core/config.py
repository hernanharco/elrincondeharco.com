import json
from typing import Any, List, Optional
from pydantic import Field, computed_field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuración agnóstica para elRincondeHarco."""

    # Base de Datos (Obligatorias en el entorno)
    pg_host: str = Field(..., alias="PGHOST")
    pg_port: int = Field(5432, alias="PGPORT")
    pg_database: str = Field(..., alias="PGDATABASE")
    pg_user: str = Field(..., alias="PGUSER")
    pg_password: str = Field(..., alias="PGPASSWORD")
    pg_schema: str = Field(..., alias="PGSCHEMA")
    pg_sslmode: str = Field("disable", alias="PGSSLMODE")

    # Seguridad y Aplicación
    debug: bool = Field(False, alias="DEBUG")
    secret_key: str = Field(..., alias="SECRET_KEY")

    # Cloudinary
    cloudinary_cloud_name: str = Field(..., alias="CLOUDINARY_CLOUD_NAME")
    cloudinary_api_key: str = Field(..., alias="CLOUDINARY_API_KEY")
    cloudinary_api_secret: str = Field(..., alias="CLOUDINARY_API_SECRET")

    # authCore — validación de JWT
    authcore_jwks_url: str = Field(
        "http://localhost:8000/.well-known/jwks.json",
        alias="AUTHCORE_JWKS_URL",
    )
    # Claim `aud` esperado en los tokens de authCore (opcional).
    # El hub emite `aud` sólo si él tiene JWT_AUDIENCE configurado, y si lo
    # emite TODOS sus tokens lo llevan. Sin esto configurado este servicio
    # no exige `aud`, pero tampoco lo rechaza (python-jose lanza
    # `Invalid audience` si el token lo lleva y el decode no lo declara).
    authcore_jwt_audience: Optional[str] = Field(None, alias="AUTHCORE_JWT_AUDIENCE")

    # Tenant — slug de este servicio (para validación de tenant)
    tenant_slug: str = Field("rincom", alias="TENANT_SLUG")

    # Qué usuario de authCore es el dueño de esta landing page
    company_user_id: str = Field("1", alias="COMPANY_USER_ID")

    # Radar — API key para que el servicio Radar pueda consultar datos
    radar_api_key: str = Field("", alias="RADAR_API_KEY")

    # Radar SSO (modo embebido) — URL del backend del Radar y su password
    # para obtener un token sin pedir login al usuario del CRM.
    radar_api_url: str = Field("", alias="RADAR_API_URL")
    radar_api_password: str = Field("", alias="RADAR_API_PASSWORD")

    # WhatsApp Cloud API — token de verificación del webhook
    webhook_verify_token: str = Field("", alias="WEBHOOK_VERIFY_TOKEN")

    @computed_field
    @property
    def database_url(self) -> str:
        """Construye la URL de conexión con aislamiento de Schema."""
        # El parámetro 'options' asegura que el proyecto viva en su propio mundo
        return (
            f"postgresql+psycopg://{self.pg_user}:{self.pg_password}@"
            f"{self.pg_host}:{self.pg_port}/{self.pg_database}?"
            f"options=-csearch_path%3D{self.pg_schema}&"
            f"sslmode={self.pg_sslmode}"
        )

    # CORS Configuration
    cors_origins: List[str] = Field(default_factory=list, alias="CORS_ORIGINS")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> List[str]:
        if isinstance(v, list):
            return v
        if isinstance(v, str):
            if v.startswith("["):
                return json.loads(v)
            return [i.strip() for i in v.split(",")]
        return []

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


# Instancia global
settings = Settings()
