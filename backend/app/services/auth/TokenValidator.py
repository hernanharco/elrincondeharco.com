"""
TokenValidator — Valida JWT emitidos por authCore.

Flujo:
1. Al primer uso, fetchea el JWKS desde authCore
2. Construye la clave pública RSA desde el JWK
3. Verifica el JWT con esa clave pública
4. Cachea la clave para futuras verificaciones
"""

import logging
import time
from typing import Dict, Any, Optional
from jose import jwk, jwt, JWTError
from app.core.config import settings

logger = logging.getLogger(__name__)

# Cache de la clave pública RSA construida desde JWKS
_rsa_key_cache: Optional[jwk.RSAKey] = None
_rsa_key_cache_time: float = 0.0
_JWKS_CACHE_TTL: int = 3600  # 1 hora


async def _fetch_jwks() -> dict:
    """
    Obtiene el JWKS desde authCore.
    Lanza RuntimeError si no puede conectar (ej: authCore no está corriendo).
    """
    import httpx

    async with httpx.AsyncClient(timeout=5.0) as client:
        logger.info("🔑 Fetching JWKS desde %s", settings.authcore_jwks_url)
        try:
            response = await client.get(settings.authcore_jwks_url)
            response.raise_for_status()
            return response.json()
        except httpx.ConnectError:
            raise RuntimeError(
                f"No se puede conectar a authCore en {settings.authcore_jwks_url}. "
                "Asegurate de que authCore esté corriendo."
            )


def _build_rsa_key_from_jwks(jwks: dict) -> jwk.RSAKey:
    """
    Construye una clave RSA desde el primer JWK en el set.
    """
    if "keys" not in jwks or not jwks["keys"]:
        raise ValueError("JWKS vacío o sin keys")

    jwk_data = jwks["keys"][0]
    return jwk.construct(jwk_data, algorithm="RS256")


async def get_rsa_key() -> jwk.RSAKey:
    """
    Retorna la clave pública RSA (con caché con TTL de 1 hora).
    Si el caché expiró, refetchea el JWKS para soportar rotación de claves.
    """
    global _rsa_key_cache, _rsa_key_cache_time
    now = time.time()
    if _rsa_key_cache is None or (now - _rsa_key_cache_time) > _JWKS_CACHE_TTL:
        jwks = await _fetch_jwks()
        _rsa_key_cache = _build_rsa_key_from_jwks(jwks)
        _rsa_key_cache_time = now
        logger.info("✅ Clave RSA cargada desde authCore JWKS")
    return _rsa_key_cache


async def verify_token(token: str) -> Optional[Dict[str, Any]]:
    """
    Verifica un JWT firmado por authCore.

    En desarrollo (DEBUG=true), si authCore no está disponible,
    intenta verificar el token con la SECRET_KEY local (HS256).

    Returns:
        Dict con los claims del token (sub, username, role, etc.)
        o None si el token es inválido/expirado.
    """
    # 1. Intentar con authCore (JWKS) — producción
    try:
        key = await get_rsa_key()
        # `aud` condicional: si el hub tiene JWT_AUDIENCE configurado, TODOS
        # sus tokens llevan ese `aud`. python-jose lanza `Invalid audience`
        # si el token lo lleva y el decode no lo declara (y esa excepción es
        # subclase de JWTError, así que aquí se tragaba y devolvíamos None →
        # 401 en todas las rutas). Sin audiencia configurada no la exigimos,
        # pero tampoco rechazamos el token por traerla.
        if settings.authcore_jwt_audience:
            payload = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                audience=settings.authcore_jwt_audience,
            )
        else:
            payload = jwt.decode(
                token, key, algorithms=["RS256"], options={"verify_aud": False}
            )
        return payload
    except (RuntimeError, JWTError) as e:
        if not settings.debug:
            logger.warning("Token inválido y no estamos en debug: %s", e)
            return None
        logger.info("authCore no disponible, probando verificación local (debug)")

    # 2. Fallback local (solo debug) — HS256 con SECRET_KEY
    try:
        from jose import jwt as jose_jwt

        payload = jose_jwt.decode(
            token,
            settings.secret_key,
            algorithms=["HS256"],
            options={"verify_exp": True},
        )
        logger.info("✅ Token verificado localmente (debug mode)")
        return payload
    except JWTError as e:
        logger.warning("Token inválido incluso con fallback local: %s", e)
        return None


def invalidate_cache():
    """Invalida el caché (útil si authCore rota las claves)."""
    global _rsa_key_cache, _rsa_key_cache_time
    _rsa_key_cache = None
    _rsa_key_cache_time = 0.0
