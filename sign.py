"""钉钉和飞书自定义机器人签名算法

两种签名算法完全不同：
- 钉钉：毫秒时间戳 + secret 作为 HMAC key + 对 timestamp\\nsecret 签名 + Base64 + URLencode
- 飞书：秒时间戳 + timestamp\\nsecret 作为 HMAC key + 对空字符串签名 + Base64
"""

import hashlib
import hmac
import base64
import urllib.parse
import time


def sign_dingtalk(secret: str) -> tuple[str, str]:
    """生成钉钉机器人签名

    Args:
        secret: 钉钉机器人的加签密钥

    Returns:
        (timestamp, sign) 元组，timestamp 为毫秒级字符串

    算法:
        timestamp = 当前毫秒时间戳
        string_to_sign = f"{timestamp}\\n{secret}"
        sign = URLEncode(Base64(HMAC-SHA256(secret, string_to_sign)))
    """
    timestamp = str(int(time.time() * 1000))
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(
        secret.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha256,
    ).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
    return timestamp, sign


def build_dingtalk_url(webhook_url: str, secret: str) -> str:
    """构建带签名的钉钉 webhook URL

    Args:
        webhook_url: 基础 webhook URL (含 access_token)
        secret: 钉钉机器人的加签密钥

    Returns:
        带有 timestamp 和 sign 参数的完整 URL
    """
    timestamp, sign = sign_dingtalk(secret)
    separator = "&" if "?" in webhook_url else "?"
    return f"{webhook_url}{separator}timestamp={timestamp}&sign={sign}"


def sign_feishu(secret: str) -> tuple[str, str]:
    """生成飞书机器人签名

    Args:
        secret: 飞书机器人的加签密钥

    Returns:
        (timestamp, sign) 元组，timestamp 为秒级字符串

    算法:
        timestamp = 当前秒时间戳
        string_to_sign = f"{timestamp}\\n{secret}"  (用作 HMAC key!)
        sign = Base64(HMAC-SHA256(string_to_sign, b""))
    """
    timestamp = str(int(time.time()))
    string_to_sign = f"{timestamp}\n{secret}"
    hmac_code = hmac.new(
        string_to_sign.encode("utf-8"),
        b"",
        hashlib.sha256,
    ).digest()
    sign = base64.b64encode(hmac_code).decode("utf-8")
    return timestamp, sign
