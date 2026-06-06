"""钉钉和飞书 HTTP 发送器

独立发送，一个平台失败不影响另一个。
"""

import json
import logging
import os

import requests

from sign import build_dingtalk_url, sign_feishu

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)

# 请求超时（秒）
TIMEOUT = 5


def send_dingtalk(message: dict) -> dict:
    """发送钉钉机器人消息

    Args:
        message: 钉钉消息体 (含 msgtype 和对应内容)

    Returns:
        {"success": bool, "error": str|None}
    """
    webhook_url = os.environ.get("DINGTALK_WEBHOOK_URL", "")
    secret = os.environ.get("DINGTALK_SECRET", "")

    if not webhook_url:
        logger.warning("DINGTALK_WEBHOOK_URL 未配置，跳过钉钉发送")
        return {"success": False, "error": "DINGTALK_WEBHOOK_URL not configured"}

    try:
        # 构建带签名的 URL
        if secret:
            url = build_dingtalk_url(webhook_url, secret)
        else:
            url = webhook_url

        resp = requests.post(
            url,
            json=message,
            headers={"Content-Type": "application/json"},
            timeout=TIMEOUT,
        )
        result = resp.json()

        # 钉钉返回 errcode=0 表示成功，非 0 为业务错误
        if resp.ok and result.get("errcode") == 0:
            logger.info("钉钉发送成功")
            return {"success": True, "error": None}
        else:
            error_msg = result.get("errmsg", f"HTTP {resp.status_code}")
            errcode = result.get("errcode", "N/A")
            logger.error(f"钉钉发送失败: errcode={errcode}, errmsg={error_msg}")
            return {"success": False, "error": f"DingTalk API error: {error_msg}"}

    except requests.exceptions.Timeout:
        logger.error("钉钉发送超时")
        return {"success": False, "error": "Timeout"}
    except requests.exceptions.RequestException as e:
        logger.error(f"钉钉发送异常: {e}")
        return {"success": False, "error": str(e)}
    except Exception as e:
        logger.error(f"钉钉发送未知异常: {e}")
        return {"success": False, "error": str(e)}


def send_feishu(card: dict) -> dict:
    """发送飞书机器人消息

    Args:
        card: 飞书消息体 (含 msg_type 和 card)

    Returns:
        {"success": bool, "error": str|None}
    """
    webhook_url = os.environ.get("FEISHU_WEBHOOK_URL", "")
    secret = os.environ.get("FEISHU_SECRET", "")

    if not webhook_url:
        logger.warning("FEISHU_WEBHOOK_URL 未配置，跳过飞书发送")
        return {"success": False, "error": "FEISHU_WEBHOOK_URL not configured"}

    try:
        # 飞书签名放在请求体中
        body = dict(card)
        if secret:
            timestamp, sign = sign_feishu(secret)
            body["timestamp"] = timestamp
            body["sign"] = sign

        # 检查消息大小（飞书限制 20KB），超长时截断详情元素
        body_str = json.dumps(body, ensure_ascii=False)
        body_size = len(body_str.encode("utf-8"))
        if body_size > 20 * 1024:
            logger.warning(f"飞书消息体过大: {body_size} bytes, 截断详情")
            # 按倒序逐一移除卡片元素，从最非必要的开始
            elements = body.get("card", {}).get("elements", [])
            for idx in range(len(elements) - 1, -1, -1):
                elements.pop(idx)
                body_str = json.dumps(body, ensure_ascii=False)
                if len(body_str.encode("utf-8")) <= 20 * 1024:
                    break
            else:
                # 即便只剩 header 仍超长，截断 header title
                body["card"]["header"]["title"]["content"] = \
                    body["card"]["header"]["title"]["content"][:50] + "..."

        resp = requests.post(
            webhook_url,
            json=body,
            headers={"Content-Type": "application/json"},
            timeout=TIMEOUT,
        )
        result = resp.json()

        # 飞书返回 code=0 表示成功，非 0 为业务错误
        if resp.ok and result.get("code") == 0:
            logger.info("飞书发送成功")
            return {"success": True, "error": None}
        else:
            error_msg = result.get("msg", f"HTTP {resp.status_code}")
            code = result.get("code", "N/A")
            logger.error(f"飞书发送失败: code={code}, msg={error_msg}")
            return {"success": False, "error": f"Feishu API error: {error_msg}"}

    except requests.exceptions.Timeout:
        logger.error("飞书发送超时")
        return {"success": False, "error": "Timeout"}
    except requests.exceptions.RequestException as e:
        logger.error(f"飞书发送异常: {e}")
        return {"success": False, "error": str(e)}
    except Exception as e:
        logger.error(f"飞书发送未知异常: {e}")
        return {"success": False, "error": str(e)}
