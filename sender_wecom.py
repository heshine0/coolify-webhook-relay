"""企业微信群机器人 HTTP 发送器

独立发送，不影响钉钉和飞书平台。
企业微信 webhook 无需加签，仅通过 URL 中的 key 参数验证身份。
"""

import json
import logging
import os

import requests

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# 请求超时（秒）
TIMEOUT = 5


def send_wecom(message: dict) -> dict:
    """发送企业微信群机器人消息

    Args:
        message: 企业微信消息体 (含 msgtype 和对应内容)
                  例如: {"msgtype": "markdown", "markdown": {"content": "..."}}

    Returns:
        {"success": bool, "error": str|None}
    """
    webhook_url = os.environ.get("WECOM_WEBHOOK_URL", "")
    if not webhook_url:
        logger.warning("WECOM_WEBHOOK_URL 未配置，跳过企业微信发送")
        return {"success": False, "error": "WECOM_WEBHOOK_URL not configured"}

    try:
        resp = requests.post(
            webhook_url,
            json=message,
            headers={"Content-Type": "application/json"},
            timeout=TIMEOUT,
        )
        result = resp.json()

        # 企业微信返回 errcode=0 表示成功，非 0 为业务错误
        if resp.ok and result.get("errcode") == 0:
            logger.info("企业微信发送成功")
            return {"success": True, "error": None}
        else:
            error_msg = result.get("errmsg", f"HTTP {resp.status_code}")
            errcode = result.get("errcode", "N/A")
            logger.error(f"企业微信发送失败: errcode={errcode}, errmsg={error_msg}")
            return {"success": False, "error": f"WeCom API error: {error_msg}"}

    except requests.exceptions.Timeout:
        logger.error("企业微信发送超时")
        return {"success": False, "error": "Timeout"}
    except requests.exceptions.RequestException as e:
        logger.error(f"企业微信发送异常: {e}")
        return {"success": False, "error": str(e)}
    except Exception as e:
        logger.error(f"企业微信发送未知异常: {e}")
        return {"success": False, "error": str(e)}
