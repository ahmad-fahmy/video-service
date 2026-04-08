import json
import logging
import requests
from datetime import datetime, timedelta, timezone
from app.config import settings

logger = logging.getLogger(__name__)

def get_wib_timestamp():
    """Return current timestamp in WIB (GMT+7)."""
    wib_tz = timezone(timedelta(hours=7))
    return datetime.now(wib_tz).strftime("%Y-%m-%d %H:%M:%S")

async def send_notification(template_code: str, title: str, params: list, settings=None):
    """
    Sends a notification via the REST API.
    """
    if not settings.notification_api_url or not settings.notification_api_key:
        logger.warning("[notification] API URL or Key not configured, skipping.")
        return

    # Use WIB (GMT+7) for consistency in logs/context
    wib_tz = timezone(timedelta(hours=7))
    timestamp = datetime.now(wib_tz).strftime("%Y-%m-%d %H:%M:%S")

    # Format payload as requested by the user for support-service
    payload = {
        "channel": "email",
        "templateCode": template_code,
        "target": {
            "to": settings.notification_email_receivers.split(",") if settings.notification_email_receivers else []
        },
        "data": {
            "title": title,
            "params": params
        }
    }

    headers = {
        "x-api-key": settings.notification_api_key,
        "Content-Type": "application/json"
    }
    try:
        response = requests.post(
            settings.notification_api_url,
            json=payload,
            headers=headers,
            timeout=10
        )
        
        print(f"[notification] status_code: {response.status_code}", flush=True)
        print(f"[notification] response_body: {response.text}", flush=True)

        if response.status_code in [200, 201]:
            logger.info(f"[notification] API Success ({response.status_code}): {template_code} sent at {timestamp}")
        else:
            logger.error(f"[notification] API Failed ({response.status_code}): {response.text}")
            
    except Exception as e:
        print(f"[notification] Critical Error: {str(e)}", flush=True)
        logger.error(f"[notification] Error sending request: {str(e)}")
