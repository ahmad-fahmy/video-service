"""Cookie router — /instagram/cookie endpoint."""
import time
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.config import Settings, get_settings
from app.models import CookieRequest, CookieResponse
from app.services.instagram import parse_cookie_string, write_netscape_cookie_file

router = APIRouter(tags=["cookie"])

SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.post("/instagram/cookie", response_model=CookieResponse)
def set_instagram_cookie(body: CookieRequest, settings: SettingsDep) -> CookieResponse:
    """
    Persist a raw browser Cookie header string for Instagram.

    The cookie is written to `<COOKIES_DIR>/instagram.txt` in Netscape format
    and will be used by subsequent /metadata and /download requests.

    **How to get the cookie:**
    Open Instagram in Chrome → DevTools → Network → any request →
    Request Headers → copy the full `Cookie` header value.
    """
    raw = body.cookie.strip()
    if not raw:
        raise HTTPException(status_code=400, detail="cookie string must not be empty")

    cookie_path = write_netscape_cookie_file(raw, settings.cookies_dir)

    # Extract ds_user_id for response info
    cookies = parse_cookie_string(raw)
    user_id = cookies.get("ds_user_id", "")

    expires = int(time.time()) + 365 * 86400
    expires_at = datetime.fromtimestamp(expires, tz=timezone.utc).isoformat()

    print(f"[instagram/cookie] written to {cookie_path}, user_id={user_id}", flush=True)
    return CookieResponse(success=True, expires_at=expires_at, user_id=user_id)
