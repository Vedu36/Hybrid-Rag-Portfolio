"""GitHub webhook receiver with HMAC verification and incremental reindexing.

Authentication is the GitHub HMAC signature, not the service token: GitHub
cannot send the service token. The route fails closed when no webhook secret is
configured. Bodies are never logged.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status

from portfolio_ai.api.deps import get_rag, get_settings
from portfolio_ai.config import Settings
from portfolio_ai.rag.service import RagService, RagServiceError

logger = logging.getLogger(__name__)

router = APIRouter()

SettingsDep = Annotated[Settings, Depends(get_settings)]
OptionalRagDep = Annotated[RagService | None, Depends(get_rag)]

_REINDEX_EVENTS = {"push", "release"}


@router.post("/webhooks/github")
async def github_webhook(
    request: Request,
    settings: SettingsDep,
    rag: OptionalRagDep,
) -> dict[str, Any]:
    secret = settings.github_webhook_secret
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub webhooks are not configured.",
        )
    body = await _read_limited_body(request, settings.github_webhook_max_bytes)
    signature = request.headers.get("x-hub-signature-256", "")
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    if not signature or not secrets_compare(signature, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature.",
        )

    event = request.headers.get("x-github-event", "")
    if event == "ping":
        return {"accepted": True, "reason": "ping"}
    if event not in _REINDEX_EVENTS and event != "repository":
        return {"accepted": False, "reason": "ignored_event", "event": event}

    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed webhook payload.",
        ) from exc
    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Malformed webhook payload.",
        )

    repository = payload.get("repository")
    if not isinstance(repository, dict):
        return {"accepted": False, "reason": "missing_repository", "event": event}
    name = repository.get("name")
    if not isinstance(name, str) or not name.strip():
        return {"accepted": False, "reason": "missing_repository", "event": event}
    repo_name = name.strip()

    owner = repository.get("owner")
    owner_login = owner.get("login") if isinstance(owner, dict) else None
    configured_owner = (settings.rag_github_username or "").lower()
    if configured_owner and (
        not isinstance(owner_login, str) or owner_login.lower() != configured_owner
    ):
        return {"accepted": False, "reason": "repository_owner_mismatch", "event": event}

    if rag is None or not rag.configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hybrid RAG is not configured.",
        )

    action = payload.get("action")
    if event == "repository" and action == "deleted":
        result = await rag.invalidate_dependencies(("github", f"github:{repo_name}"))
        return {
            "accepted": True,
            "reason": "repository_deleted",
            "repository": repo_name,
            "invalidation": result,
        }

    try:
        rag.reindex_in_background(repo_name)
    except RagServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    logger.info("GitHub webhook accepted: event=%s repo=%s", event, repo_name)
    return {"accepted": True, "repository": repo_name, "event": event}


async def _read_limited_body(request: Request, max_bytes: int) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            if int(declared) > max_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail="Webhook payload is too large.",
                )
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Content-Length.",
            ) from None
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail="Webhook payload is too large.",
            )
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty webhook payload.",
        )
    return bytes(data)


def secrets_compare(provided: str, expected: str) -> bool:
    return hmac.compare_digest(provided.encode("utf-8"), expected.encode("utf-8"))
