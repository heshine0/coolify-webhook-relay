"""Coolify webhook 事件注册表

定义 19 种 Coolify 事件的元数据：emoji、颜色、中文名。
用于消息格式化时选择对应的展示风格。
"""

# 事件注册表：event -> {emoji, color, name}
EVENT_REGISTRY = {
    # === Application ===
    "deployment_success": {
        "emoji": "\U0001f680",
        "color": "green",
        "name": "部署成功",
    },
    "deployment_failed": {
        "emoji": "\u274c",
        "color": "red",
        "name": "部署失败",
    },
    "status_changed": {
        "emoji": "\u26a0\ufe0f",
        "color": "orange",
        "name": "状态变更",
    },
    # === Database Backups ===
    "backup_success": {
        "emoji": "\U0001f4be",
        "color": "green",
        "name": "备份成功",
    },
    "backup_failed": {
        "emoji": "\U0001f4a5",
        "color": "red",
        "name": "备份失败",
    },
    "backup_success_with_s3_warning": {
        "emoji": "\u26a0\ufe0f",
        "color": "orange",
        "name": "备份成功(S3警告)",
    },
    # === Scheduled Tasks ===
    "task_success": {
        "emoji": "\u2705",
        "color": "green",
        "name": "任务成功",
    },
    "task_failed": {
        "emoji": "\U0001f534",
        "color": "red",
        "name": "任务失败",
    },
    # === Docker Cleanup ===
    "docker_cleanup_success": {
        "emoji": "\U0001f9f9",
        "color": "green",
        "name": "Docker清理成功",
    },
    "docker_cleanup_failed": {
        "emoji": "\U0001f534",
        "color": "red",
        "name": "Docker清理失败",
    },
    # === Server ===
    "server_reachable": {
        "emoji": "\U0001f7e2",
        "color": "green",
        "name": "服务器可达",
    },
    "server_unreachable": {
        "emoji": "\U0001f534",
        "color": "red",
        "name": "服务器不可达",
    },
    "high_disk_usage": {
        "emoji": "\U0001f4c0",
        "color": "orange",
        "name": "磁盘使用率高",
    },
    "server_patch_check": {
        "emoji": "\U0001f527",
        "color": "blue",
        "name": "服务器补丁检查",
    },
    "server_patch_check_error": {
        "emoji": "\u274c",
        "color": "red",
        "name": "补丁检查失败",
    },
    "traefik_version_outdated": {
        "emoji": "\u26a0\ufe0f",
        "color": "orange",
        "name": "Traefik版本过旧",
    },
    # === Container ===
    "container_stopped": {
        "emoji": "\U0001f6d1",
        "color": "orange",
        "name": "容器已停止",
    },
    "container_restarted": {
        "emoji": "\U0001f504",
        "color": "green",
        "name": "容器已重启",
    },
    # === Test ===
    "test": {
        "emoji": "\U0001f9ea",
        "color": "blue",
        "name": "测试通知",
    },
}

# 未知事件的 fallback 配置
UNKNOWN_EVENT = {
    "emoji": "\U0001f4e1",
    "color": "blue",
    "name": "未知事件",
}


def get_event_meta(event_type: str) -> dict:
    """获取事件元数据，未知事件返回 fallback 配置"""
    return EVENT_REGISTRY.get(event_type, UNKNOWN_EVENT)
