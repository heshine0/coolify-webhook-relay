"""Coolify 事件消息格式化器

将 Coolify webhook 事件转换为：
1. 钉钉 Markdown 消息
2. 飞书 Interactive Card v1
3. 企业微信 Markdown 消息
"""

from events import get_event_meta

# 长字段截断阈值（超过此长度截断以避免飞书 20KB 限制）
MAX_FIELD_LENGTH = 4000

# Coolify 事件字段的中文名映射
FIELD_LABELS = {
    "application_name": "应用名称",
    "application_uuid": "应用ID",
    "deployment_uuid": "部署ID",
    "deployment_url": "部署URL",
    "project": "项目",
    "environment": "环境",
    "fqdn": "域名",
    "url": "详情链接",
    "pull_request_id": "PR编号",
    "preview_fqdn": "预览域名",
    "database_name": "数据库",
    "database_uuid": "数据库ID",
    "database_type": "数据库类型",
    "frequency": "备份频率",
    "error_output": "错误输出",
    "s3_error": "S3错误",
    "s3_storage_url": "S3存储地址",
    "task_name": "任务名称",
    "task_uuid": "任务ID",
    "output": "任务输出",
    "service_uuid": "服务ID",
    "server_name": "服务器",
    "server_uuid": "服务器ID",
    "cleanup_message": "清理信息",
    "disk_usage": "磁盘使用率",
    "threshold": "阈值",
    "container_name": "容器名称",
    "total_updates": "可用更新数",
    "os_id": "系统",
    "package_manager": "包管理器",
    "affected_servers_count": "受影响服务器数",
}

# 不在消息详情中展示的基础字段（已在标题/摘要中展示）
SKIP_FIELDS = {"success", "event", "message"}


def truncate(value: str, max_len: int = MAX_FIELD_LENGTH) -> str:
    """截断过长字符串"""
    if len(value) > max_len:
        return value[:max_len] + "...(已截断)"
    return value


def _app_name(payload: dict) -> str:
    """从 payload 中提取应用/资源名称"""
    return (
        payload.get("application_name")
        or payload.get("database_name")
        or payload.get("server_name")
        or payload.get("container_name")
        or payload.get("task_name")
        or ""
    )


def _event_header(payload: dict) -> dict:
    """从 payload 中提取事件 header 信息（共用逻辑）

    Returns:
        {"title": str, "title_text": str, "color": str, "message": str, "url": str,
         "project": str|None, "environment": str|None, "detail_fields": list}
    两个格式化函数复用同一份解析结果，保证一致性。
    """
    event_type = payload.get("event", "unknown")
    meta = get_event_meta(event_type)
    success = payload.get("success", True)
    message = payload.get("message", "")
    url = payload.get("url", "")

    # 当 success=False 时，强制将非红色事件标记为失败状态
    # 覆盖场景：deployment_success 但 success=False、container_restarted 但实际失败等
    if success is False and meta["color"] != "red":
        meta = dict(meta)
        meta["color"] = "red"
        meta["emoji"] = "❌"
        if "成功" in meta["name"]:
            meta["name"] = meta["name"].replace("成功", "失败")
        else:
            meta["name"] = meta["name"] + "（异常）"

    # 主标题
    app = _app_name(payload)
    title_text = f"{meta['emoji']} {meta['name']}"
    if app:
        title_text += f" — {app}"

    # 详情字段
    detail_fields = _extract_detail_fields(payload)

    return {
        "title": f"{meta['emoji']} {meta['name']}" + (f" — {app}" if app else ""),
        "title_text": title_text,
        "color": meta["color"],
        "message": message,
        "url": url,
        "project": payload.get("project"),
        "environment": payload.get("environment"),
        "detail_fields": detail_fields,
    }


def format_dingtalk(payload: dict) -> dict:
    """将 Coolify 事件格式化为钉钉 Markdown 消息"""
    h = _event_header(payload)

    lines = [f"### {h['title_text']}", ""]

    # 项目/环境信息
    if h["project"] or h["environment"]:
        parts = []
        if h["project"]:
            parts.append(f"**项目**: {h['project']}")
        if h["environment"]:
            parts.append(f"**环境**: {h['environment']}")
        lines.append("> " + " / ".join(parts))
        lines.append("")

    # 消息
    if h["message"]:
        lines.append(f"**消息**: {h['message']}")
        lines.append("")

    # 详情字段
    if h["detail_fields"]:
        lines.append("---")
        lines.append("")
        for label, value in h["detail_fields"]:
            value_str = truncate(str(value))
            lines.append(f"- **{label}**: {value_str}")
        lines.append("")

    # 链接
    if h["url"]:
        lines.append(f"[查看详情]({h['url']})")

    markdown_text = "\n".join(lines)

    return {
        "msgtype": "markdown",
        "markdown": {
            "title": h["title"],
            "text": markdown_text,
        },
    }


def format_feishu(payload: dict) -> dict:
    """将 Coolify 事件格式化为飞书 Interactive Card v1 消息"""
    h = _event_header(payload)

    elements = []

    # 消息摘要
    if h["message"]:
        elements.append({
            "tag": "div",
            "text": {"tag": "lark_md", "content": f"**{h['message']}**"},
        })

    # 项目/环境
    if h["project"] or h["environment"]:
        parts = []
        if h["project"]:
            parts.append(f"项目: {h['project']}")
        if h["environment"]:
            parts.append(f"环境: {h['environment']}")
        elements.append({
            "tag": "div",
            "text": {"tag": "lark_md", "content": " | ".join(parts)},
        })

    # 详情字段
    if h["detail_fields"]:
        detail_lines = []
        for label, value in h["detail_fields"]:
            value_str = truncate(str(value))
            detail_lines.append(f"**{label}**: {value_str}")
        if detail_lines:
            elements.append({
                "tag": "div",
                "text": {"tag": "lark_md", "content": "\n".join(detail_lines)},
            })

    # 分隔线 + 按钮
    if h["url"]:
        elements.append({"tag": "hr"})
        elements.append({
            "tag": "action",
            "actions": [{
                "tag": "button",
                "text": {"tag": "plain_text", "content": "查看详情"},
                "url": h["url"],
                "type": "primary",
            }],
        })

    card = {
        "header": {
            "title": {"tag": "plain_text", "content": h["title_text"]},
            "template": h["color"],
        },
        "elements": elements,
    }

    return {
        "msg_type": "interactive",
        "card": card,
    }


def _extract_detail_fields(payload: dict) -> list[tuple[str, str]]:
    """从 payload 中提取需要展示的详情字段

    跳过基础字段 (success, event, message) 和已单独展示的项目/环境字段，
    其余字段按 FIELD_LABELS 映射中文名。
    """
    skip = SKIP_FIELDS | {"project", "environment"}
    fields = []
    for key, value in payload.items():
        if key in skip:
            continue
        if value is None or value == "":
            continue
        label = FIELD_LABELS.get(key, key)
        fields.append((label, value))
    return fields


# 企业微信字体颜色映射
WECOM_COLOR_MAP = {
    "green": "info",
    "red": "warning",
    "orange": "comment",
    "blue": "comment",
}


def format_wecom(payload: dict) -> dict:
    """将 Coolify 事件格式化为企业微信 Markdown 消息

    企业微信 markdown 支持有限语法：
    - 1-6 级标题
    - 加粗 **bold**
    - 链接 [文本](url)
    - 引用 > 引用内容
    - 字体颜色：<font color="info">绿</font>、<font color="comment">灰</font>、
                   <font color="warning">橙红</font>
    """
    h = _event_header(payload)
    color = WECOM_COLOR_MAP.get(h["color"], "comment")

    lines = []

    # 标题（二级标题）
    lines.append(f"## {h['title_text']}")
    lines.append("")

    # 状态（用字体颜色标记）
    status_text = "成功" if h["color"] == "green" else "失败"
    lines.append(f"> **状态**: <font color=\"{color}\">{status_text}</font>")
    lines.append("")

    # 项目/环境信息
    if h["project"] or h["environment"]:
        parts = []
        if h["project"]:
            parts.append(f"**项目**: {h['project']}")
        if h["environment"]:
            parts.append(f"**环境**: {h['environment']}")
        lines.append(" | ".join(parts))
        lines.append("")

    # 消息
    if h["message"]:
        lines.append(f"**消息**: {h['message']}")
        lines.append("")

    # 详情字段
    if h["detail_fields"]:
        lines.append("---")
        lines.append("")
        for label, value in h["detail_fields"]:
            value_str = truncate(str(value))
            lines.append(f"- **{label}**: {value_str}")
        lines.append("")

    # 链接
    if h["url"]:
        lines.append(f"[查看详情]({h['url']})")

    markdown_content = "\n".join(lines)

    return {
        "msgtype": "markdown",
        "markdown": {
            "content": markdown_content,
        },
    }
