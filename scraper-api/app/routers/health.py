"""Health router — dependency checks beyond liveness."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.config import Settings, get_settings
from app.sources.base import SourceError
from app.sources.instagram_graph import InstagramGraphAdapter

router = APIRouter(tags=["health"])


def get_graph_adapter(settings: Annotated[Settings, Depends(get_settings)]) -> InstagramGraphAdapter:
    return InstagramGraphAdapter(settings)


@router.get("/health/meta")
def health_meta(adapter: Annotated[InstagramGraphAdapter, Depends(get_graph_adapter)]) -> dict:
    """Verify META_ACCESS_TOKEN works and can read the linked IG business account."""
    try:
        return adapter.check()
    except SourceError as exc:
        print(f"[health/meta] {exc}", flush=True)
        raise HTTPException(status_code=503, detail=str(exc))
