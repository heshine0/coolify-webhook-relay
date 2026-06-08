# coolify-webhook-relay

腾讯云 SCF 云函数，接收 [Coolify](https://coolify.io/) webhook 通知，格式化后转发到钉钉、飞书和企业微信自定义机器人。

## 功能

- **19 种 Coolify 事件全覆盖**：部署、备份、计划任务、Docker 清理、服务器监控、容器、Traefik
- **三平台推送**：钉钉 Markdown 消息 + 飞书 Interactive Card v1 + 企业微信 Markdown
- **智能 IP 识别**：自动从 `x-scf-remote-addr`（SCF 平台头部）获取客户端真实 IP，支持代理场景
- **IP 白名单**：来源 IP 验证，支持精确 IP 和 CIDR 格式
- **加签安全**：钉钉/飞书 HMAC-SHA256 签名（企业微信通过 URL key 验证）
- **独立容错**：一个平台发送失败不影响另一个，始终返回 200 给 Coolify

## 架构

```
Coolify → SCF HTTP Trigger → index.py
                               ├── 获取客户端 IP
                               │     └── 优先级: x-scf-remote-addr (最高)
                               │                 → X-Forwarded-For
                               │                 → X-Real-IP
                               │                 → requestContext.*
                               ├── IP 白名单验证（可选）
                               ├── formatter.py（消息格式化）
                               │     ├── 钉钉 Markdown
                               │     ├── 飞书 Interactive Card
                               │     └── 企业微信 Markdown
                               ├── sign.py（签名）
                               │     ├── 钉钉: HMAC-SHA256(timestamp+"\n"+secret)
                               │     └── 飞书: HMAC-SHA256(timestamp+"\n"+secret, "")
                               └── sender.py / sender_wecom.py（HTTP 发送）
                                     ├── 钉钉机器人
                                     ├── 飞书机器人
                                     └── 企业微信机器人
```

## 客户端 IP 获取机制

腾讯云 SCF 通过 HTTP 触发器接收请求时，客户端真实 IP 的获取优先级如下：

| 优先级 | 来源 | 说明 |
|--------|------|------|
| 0 | `x-scf-remote-addr` | SCF 平台自动添加，**最可靠，无法伪造** |
| 1 | `X-Forwarded-For` | 经过 CDN/代理时，取第一个 IP |
| 2 | `X-Real-IP` | Nginx 等反向代理设置 |
| 3 | `requestContext.http.sourceIp` | SCF HTTP 触发器（新版本） |
| 4 | `requestContext.sourceIp` | 旧版 API 网关 |
| 5 | `requestContext.identity.sourceIp` | API 网关身份标识 |

> **推荐配置**：保持 `ALLOWED_IPS` 为空（允许所有 IP），因为 `x-scf-remote-addr` 是平台级安全头部，客户端无法伪造。

## 环境变量

| 变量 | 必填 | 说明 |
|------|------|------|
| `DINGTALK_WEBHOOK_URL` | 否 | 钉钉机器人 webhook URL |
| `DINGTALK_SECRET` | 否 | 钉钉机器人加签密钥 |
| `FEISHU_WEBHOOK_URL` | 否 | 飞书机器人 webhook URL |
| `FEISHU_SECRET` | 否 | 飞书机器人加签密钥 |
| `WECOM_WEBHOOK_URL` | 否 | 企业微信机器人 webhook URL（含 key 参数） |
| `ALLOWED_IPS` | 否 | 允许的客户端 IP，逗号分隔，支持 CIDR |

> 不为某个平台配置 webhook URL 时，该平台的推送会被跳过。

## 部署

### 前提

1. 安装 [tccli](https://cloud.tencent.com/document/product/440/34011) 并配置凭证
2. 钉钉/飞书/企业微信群中创建自定义机器人，获取 webhook URL 和 secret

### 一键部署

```bash
# 设置环境变量（或修改 deploy.sh 中的默认值）
export DINGTALK_WEBHOOK_URL="https://oapi.dingtalk.com/robot/send?access_token=xxx"
export DINGTALK_SECRET="xxx"
export FEISHU_WEBHOOK_URL="https://open.feishu.cn/open-apis/bot/v2/hook/xxx"
export FEISHU_SECRET="xxx"
export WECOM_WEBHOOK_URL="https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"
export ALLOWED_IPS="1.2.3.4,10.0.0.0/8"

# 部署
bash deploy.sh
```

### 手动部署

```bash
# 1. 安装依赖
pip install -r requirements.txt -t ./vendor -q

# 2. 打包
zip -r function.zip *.py vendor/ -x "__pycache__/*" "*.pyc"

# 3. 创建云函数
tccli scf CreateFunction \
  --FunctionName "coolify-webhook-relay" \
  --Runtime "Python3.12" \
  --Handler "index.main_handler" \
  --Code "{\"ZipFile\": \"$(base64 -w0 function.zip)\"}" \
  --Timeout 30 \
  --MemorySize 128 \
  --Environment '{"Variables":[{"Key":"DINGTALK_WEBHOOK_URL","Value":"..."},...]}'

# 4. 创建 HTTP 触发器
tccli scf CreateTrigger \
  --FunctionName "coolify-webhook-relay" \
  --TriggerName "http-trigger" \
  --Type "http" \
  --TriggerDesc '{"AuthType":"NONE","NetConfig":{"EnableIntranet":false,"EnableExtranet":true}}'
```

## Coolify 配置

在 Coolify 中，将 SCF HTTP 触发器的 URL 配置为 webhook：

- **URL**: `https://<scf-trigger-url>`
- **Method**: POST
- **Content-Type**: application/json

## 事件映射

| 事件键 | 中文名 | 颜色 |
|--------|--------|------|
| `deployment_success` | 部署成功 | 绿 |
| `deployment_failed` | 部署失败 | 红 |
| `status_changed` | 状态变更 | 橙 |
| `backup_success` | 备份成功 | 绿 |
| `backup_failed` | 备份失败 | 红 |
| `backup_success_with_s3_warning` | 备份成功(S3警告) | 橙 |
| `task_success` | 任务成功 | 绿 |
| `task_failed` | 任务失败 | 红 |
| `docker_cleanup_success` | Docker清理成功 | 绿 |
| `docker_cleanup_failed` | Docker清理失败 | 红 |
| `server_reachable` | 服务器可达 | 绿 |
| `server_unreachable` | 服务器不可达 | 红 |
| `high_disk_usage` | 磁盘使用率高 | 橙 |
| `server_patch_check` | 服务器补丁检查 | 蓝 |
| `server_patch_check_error` | 补丁检查失败 | 红 |
| `traefik_version_outdated` | Traefik版本过旧 | 橙 |
| `container_stopped` | 容器已停止 | 橙 |
| `container_restarted` | 容器已重启 | 绿 |
| `test` | 测试通知 | 蓝 |

> 未知事件使用通用模板展示所有原始字段。

## 签名算法说明

钉钉和飞书的 HMAC 签名算法完全不同：

| | 钉钉 | 飞书 |
|------|------|------|
| 时间戳精度 | 毫秒 | 秒 |
| HMAC Key | `secret` | `timestamp\nsecret` |
| HMAC Data | `timestamp\nsecret` | 空字符串 |
| 输出编码 | Base64 → URLencode | Base64 |
| 签名位置 | URL 查询参数 | 请求体 JSON |

详见 `sign.py`。

## 文件结构

```
coolify-webhook-relay/
├── index.py           # SCF 入口 + IP 白名单验证
├── sign.py            # 钉钉/飞书签名算法
├── formatter.py       # 事件消息格式化（钉钉/飞书/企业微信）
├── sender.py          # 钉钉/飞书 HTTP 发送器
├── sender_wecom.py   # 企业微信 HTTP 发送器
├── events.py          # 事件元数据注册表
├── deploy.sh          # tccli 部署脚本
├── requirements.txt   # Python 依赖
└── README.md
```
