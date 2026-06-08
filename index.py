"""腾讯云 SCF 入口函数

接收 Coolify webhook HTTP 请求，验证来源 IP，格式化消息并转发到钉钉、飞书和企业微信。
"""

import json
import logging
import os

from formatter import format_dingtalk, format_feishu, format_wecom
from sender import send_dingtalk, send_feishu
from sender_wecom import send_wecom

logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


def _response(status_code: int, body: dict) -> dict:
    """构造 SCF HTTP 响应"""
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
        },
        "body": json.dumps(body, ensure_ascii=False),
    }


def _get_client_ip(event: dict) -> str:
    """从 SCF 事件中提取客户端真实 IP

    优先级:
    0. x-scf-remote-addr（SCF 平台设置，最可靠）⭐ 新增
    1. X-Forwarded-For 第一个 IP（经过 CDN/代理时）
    2. X-Real-IP
    3. requestContext.http.sourceIp（SCF HTTP 触发器）
    4. requestContext.sourceIp（旧版 API 网关）
    5. requestContext.identity.sourceIp（API 网关）
    """
    headers = event.get("headers", {}) or {}
    request_context = event.get("requestContext", {}) or {}

    # 调试：记录事件结构（脱敏）
    logger.info(f"Event keys: {list(event.keys())}")
    logger.info(f"Headers keys: {list(headers.keys())}")
    logger.info(f"RequestContext keys: {list(request_context.keys())}")

    # 0. x-scf-remote-addr（SCF 平台自动添加，最可靠）
    scf_remote_addr = headers.get("X-Scf-Remote-Addr") or headers.get("x-scf-remote-addr", "")
    if scf_remote_addr:
        logger.info(f"从 x-scf-remote-addr 获取 IP: {scf_remote_addr.strip()}")
        return scf_remote_addr.strip()

    # 1. X-Forwarded-For: client, proxy1, proxy2
    xff = headers.get("X-Forwarded-For") or headers.get("x-forwarded-for", "")
    if xff:
        client_ip = xff.split(",")[0].strip()
        logger.info(f"从 X-Forwarded-For 获取 IP: {client_ip}")
        return client_ip

    # 2. X-Real-IP
    real_ip = headers.get("X-Real-IP") or headers.get("x-real-ip", "")
    if real_ip:
        logger.info(f"从 X-Real-IP 获取 IP: {real_ip.strip()}")
        return real_ip.strip()

    # 3. SCF HTTP 触发器：requestContext.http.sourceIp
    http_context = request_context.get("http", {})
    if http_context and isinstance(http_context, dict):
        source_ip = http_context.get("sourceIp", "")
        if source_ip:
            logger.info(f"从 requestContext.http.sourceIp 获取 IP: {source_ip}")
            return source_ip.strip()

    # 4. 旧版 API 网关：requestContext.sourceIp
    source_ip = request_context.get("sourceIp", "")
    if source_ip:
        logger.info(f"从 requestContext.sourceIp 获取 IP: {source_ip}")
        return source_ip.strip()

    # 5. API 网关身份：requestContext.identity.sourceIp
    identity = request_context.get("identity", {})
    if identity and isinstance(identity, dict):
        source_ip = identity.get("sourceIp", "")
        if source_ip:
            logger.info(f"从 requestContext.identity.sourceIp 获取 IP: {source_ip}")
            return source_ip.strip()

    logger.warning(f"无法从事件中获取客户端 IP")
    return ""


def _verify_ip(event: dict) -> tuple[bool, str]:
    """验证请求来源 IP 是否在白名单中

    环境变量 ALLOWED_IPS: 逗号分隔的 IP 列表，支持 CIDR 格式
    例如: "1.2.3.4,10.0.0.0/8,192.168.1.0/24"
    未配置时允许所有 IP 访问。

    Returns:
        (是否允许, 客户端IP字符串)
    """
    allowed_ips_str = os.environ.get("ALLOWED_IPS", "")
    if not allowed_ips_str:
        return True, ""

    client_ip = _get_client_ip(event)
    if not client_ip:
        logger.warning("无法获取客户端 IP")
        return False, client_ip

    allowed_list = [ip.strip() for ip in allowed_ips_str.split(",") if ip.strip()]

    # 简单匹配：支持精确 IP 和 CIDR
    import ipaddress
    try:
        client = ipaddress.ip_address(client_ip)
    except ValueError:
        logger.warning(f"无效的客户端 IP: {client_ip}")
        return False, client_ip

    for item in allowed_list:
        try:
            if "/" in item:
                if client in ipaddress.ip_network(item, strict=False):
                    return True, client_ip
            else:
                if client == ipaddress.ip_address(item):
                    return True, client_ip
        except ValueError:
            logger.warning(f"ALLOWED_IPS 中包含无效条目: {item}")
            continue

    return False, client_ip


def main_handler(event: dict, context: dict) -> dict:
    """SCF 入口函数

    Args:
        event: SCF HTTP 触发器事件
        context: SCF 运行上下文

    Returns:
        HTTP 响应 dict
    """
    logger.info(f"收到请求: method={event.get('httpMethod')}, path={event.get('path')}")

    # 1. 验证 HTTP 方法
    if event.get("httpMethod") != "POST":
        return _response(405, {"error": "Method not allowed, use POST"})

    # 2. 验证来源 IP
    ip_allowed, client_ip = _verify_ip(event)
    logger.info(f"客户端 IP: {client_ip}")
    if not ip_allowed:
        logger.warning(f"IP 验证失败: {client_ip} 不在白名单中")
        return _response(403, {"error": f"Forbidden: IP {client_ip} is not allowed"})

    # 3. 解析请求体
    body_str = event.get("body", "")
    if not body_str:
        return _response(400, {"error": "Request body is empty"})

    try:
        # SCF 可能对 body 进行 base64 编码
        if event.get("isBase64Encoded"):
            import base64
            import binascii
            try:
                body_str = base64.b64decode(body_str).decode("utf-8")
            except (binascii.Error, UnicodeDecodeError) as e:
                logger.error(f"Base64 解码失败: {e}")
                return _response(400, {"error": f"Invalid base64 body: {e}"})
        payload = json.loads(body_str)
    except (json.JSONDecodeError, UnicodeDecodeError) as e:
        logger.error(f"JSON 解析失败: {e}")
        return _response(400, {"error": f"Invalid JSON: {e}"})

    event_type = payload.get("event", "unknown")
    success = payload.get("success", True)
    message = payload.get("message", "")
    logger.info(f"处理 Coolify 事件: {event_type}, success={success}, message={message}")

    # 4. 格式化消息
    dingtalk_msg = format_dingtalk(payload)
    feishu_msg = format_feishu(payload)
    wecom_msg = format_wecom(payload)

    # 5. 发送消息（独立错误处理，互不影响）
    dingtalk_result = send_dingtalk(dingtalk_msg)
    feishu_result = send_feishu(feishu_msg)
    wecom_result = send_wecom(wecom_msg)

    # 6. 返回结果（始终 200，避免 Coolify 重试）
    all_failed = (
        not dingtalk_result["success"]
        and not feishu_result["success"]
        and not wecom_result["success"]
    )
    if all_failed:
        logger.error("钉钉、飞书和企业微信均发送失败")
        return _response(200, {
            "status": "error",
            "event": event_type,
            "dingtalk": dingtalk_result,
            "feishu": feishu_result,
            "wecom": wecom_result,
        })

    return _response(200, {
        "status": "ok",
        "event": event_type,
        "dingtalk": dingtalk_result,
        "feishu": feishu_result,
        "wecom": wecom_result,
    })
