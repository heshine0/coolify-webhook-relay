#!/bin/bash
# 部署 coolify-webhook-relay 到腾讯云 SCF
# 使用前请先配置: tccli configure

set -e

FUNCTION_NAME="coolify-webhook-relay"
RUNTIME="Python3.12"
HANDLER="index.main_handler"
TIMEOUT=30
MEMORY=128
REGION="${REGION:-ap-shanghai}"

# ===== 环境变量（请修改为你的实际值）=====
DINGTALK_WEBHOOK_URL="${DINGTALK_WEBHOOK_URL:-https://oapi.dingtalk.com/robot/send?access_token=YOUR_DINGTALK_TOKEN}"
DINGTALK_SECRET="${DINGTALK_SECRET:-YOUR_DINGTALK_SECRET}"
FEISHU_WEBHOOK_URL="${FEISHU_WEBHOOK_URL:-https://open.feishu.cn/open-apis/bot/v2/hook/YOUR_FEISHU_HOOK}"
FEISHU_SECRET="${FEISHU_SECRET:-YOUR_FEISHU_SECRET}"
ALLOWED_IPS="${ALLOWED_IPS:-}"  # 逗号分隔的IP白名单，支持CIDR，例如: "1.2.3.4,10.0.0.0/8"
WECOM_WEBHOOK_URL="${WECOM_WEBHOOK_URL:-https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=YOUR_WECOM_KEY}"

echo "=== 部署 coolify-webhook-relay 到腾讯云 SCF ==="
echo "函数名: ${FUNCTION_NAME}"
echo "区域: ${REGION}"
echo ""

# Step 1: 安装依赖到 vendor 目录
echo "[1/4] 安装依赖..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "${SCRIPT_DIR}"

VENDOR_DIR="./vendor"
rm -rf "${VENDOR_DIR}"
python3 -m pip install -r requirements.txt -t "${VENDOR_DIR}" -q

# Step 2: 打包
echo "[2/4] 打包函数代码..."
ZIP_FILE="function.zip"
rm -f "${ZIP_FILE}"
zip -r "${ZIP_FILE}" \
    index.py \
    sign.py \
    formatter.py \
    sender.py \
    sender_wecom.py \
    events.py \
    -r "${VENDOR_DIR}/" \
    -x "**/__pycache__/*" "**/*.pyc" \
    -q

# Step 3: 检查函数是否已存在
echo "[3/4] 检查函数状态..."
FUNCTION_EXISTS=false
GET_RESULT=$(tccli scf GetFunction --FunctionName "${FUNCTION_NAME}" --Region "${REGION}" 2>&1) || true
if echo "${GET_RESULT}" | grep -q "\"FunctionName\""; then
    FUNCTION_EXISTS=true
    echo "函数已存在，将更新代码..."
else
    echo "函数不存在，将创建新函数..."
fi

# Step 4: 部署
echo "[4/4] 部署函数..."
ZIP_BASE64=$(base64 -w0 "${ZIP_FILE}")

ENV_VARS=$(cat <<EOF
{
    "Variables": [
        {"Key": "DINGTALK_WEBHOOK_URL", "Value": "${DINGTALK_WEBHOOK_URL}"},
        {"Key": "DINGTALK_SECRET", "Value": "${DINGTALK_SECRET}"},
        {"Key": "FEISHU_WEBHOOK_URL", "Value": "${FEISHU_WEBHOOK_URL}"},
        {"Key": "FEISHU_SECRET", "Value": "${FEISHU_SECRET}"},
        {"Key": "WECOM_WEBHOOK_URL", "Value": "${WECOM_WEBHOOK_URL}"},
        {"Key": "ALLOWED_IPS", "Value": "${ALLOWED_IPS}"}
    ]
}
EOF
)

if [ "$FUNCTION_EXISTS" = true ]; then
    # 更新代码
    tccli scf UpdateFunctionCode \
        --FunctionName "${FUNCTION_NAME}" \
        --Region "${REGION}" \
        --ZipFile "${ZIP_BASE64}"

    # 更新配置（含环境变量）
    tccli scf UpdateFunctionConfiguration \
        --FunctionName "${FUNCTION_NAME}" \
        --Region "${REGION}" \
        --Timeout "${TIMEOUT}" \
        --MemorySize "${MEMORY}" \
        --Environment "${ENV_VARS}"

    echo "函数代码和配置已更新"
else
    # 创建函数
    tccli scf CreateFunction \
        --FunctionName "${FUNCTION_NAME}" \
        --Region "${REGION}" \
        --Runtime "${RUNTIME}" \
        --Handler "${HANDLER}" \
        --Code "{\"ZipFile\": \"${ZIP_BASE64}\"}" \
        --Timeout "${TIMEOUT}" \
        --MemorySize "${MEMORY}" \
        --Environment "${ENV_VARS}"

    echo "函数已创建"

    # 创建 HTTP 触发器
    echo "创建 HTTP 触发器..."
    tccli scf CreateTrigger \
        --FunctionName "${FUNCTION_NAME}" \
        --Region "${REGION}" \
        --TriggerName "http-trigger" \
        --Type "http" \
        --TriggerDesc '{"AuthType":"NONE","NetConfig":{"EnableIntranet":false,"EnableExtranet":true}}'

    echo "HTTP 触发器已创建"
fi

# 获取触发器 URL
echo ""
echo "=== 部署完成 ==="
echo ""
echo "获取函数 URL:"
tccli scf ListTriggers \
    --FunctionName "${FUNCTION_NAME}" \
    --Region "${REGION}" \
    --output json 2>/dev/null | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    triggers = data.get('Triggers', [])
    for t in triggers:
        if t.get('Type') == 'http':
            print(f\"  URL: {t.get('AdditionArguments', {}).get('Url', 'N/A')}\")
except:
    print('  请在控制台查看函数 URL')
" 2>/dev/null || echo "  请在腾讯云控制台查看函数 URL"

echo ""
echo "=== Coolify Webhook 配置 ==="
echo "URL: <SCF_HTTP_TRIGGER_URL>"
echo "Method: POST"
echo "Content-Type: application/json"
echo ""
echo "=== IP 白名单 ==="
echo "Coolify 服务器出口 IP 需添加到 ALLOWED_IPS 环境变量"
echo "支持精确 IP 和 CIDR: \"1.2.3.4,10.0.0.0/8\""
echo "若 Coolify 服务器 IP 变更，需同步更新白名单"
echo ""
echo "=== 企业微信配置 ==="
echo "1. 在企业微信群中添加机器人"
echo "2. 复制 Webhook URL (含 key 参数)"
echo "3. 设置为 WECOM_WEBHOOK_URL 环境变量"
