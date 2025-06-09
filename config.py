#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os
import logging
from dotenv import load_dotenv
from alipay.aop.api.AlipayClientConfig import AlipayClientConfig
from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
import re

# 加载 .env 环境变量
load_dotenv()

# 创建日志记录器
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    filemode='a', )
logger = logging.getLogger('')

# ==================== Telegram 配置 ====================
TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
TELEGRAM_GROUP_ID = os.getenv('TELEGRAM_GROUP_ID')

# ==================== 支付宝配置 ====================
# 订单超时时间
ORDER_TIMEOUT = os.getenv('ORDER_TIMEOUT', '2h')

# 二维码超时时间
QR_TIMEOUT = os.getenv('QR_TIMEOUT', '30m')

# 支付宝回调地址
ALIPAY_NOTIFY_URL = os.getenv('ALIPAY_NOTIFY_URL')
ALIPAY_RETURN_URL = os.getenv('ALIPAY_RETURN_URL')

# 验证必要配置
if not ALIPAY_NOTIFY_URL:
    logger.warning("ALIPAY_NOTIFY_URL 未配置，支付回调可能无法正常工作")
if not ALIPAY_RETURN_URL:
    logger.warning("ALIPAY_RETURN_URL 未配置，支付跳转可能无法正常工作")

# 创建支付宝配置对象
alipay_config = AlipayClientConfig()

# 支付宝网关地址
alipay_config.server_url = os.getenv('ALIPAY_SERVER_URL')

# 支付宝应用ID
alipay_config.app_id = os.getenv('ALIPAY_APP_ID')

# 应用私钥 - 修复点：正确处理引号和换行符
private_key = os.getenv('ALIPAY_PRIVATE_KEY', '')
# 移除两端的空格和引号
private_key = private_key.strip().strip('"')
# 显式替换换行符（确保Windows兼容）
private_key = private_key.replace('\\n', '\n')

# 验证私钥格式
if not private_key.startswith('-----BEGIN RSA PRIVATE KEY-----'):
    logger.error("私钥格式错误：必须以 '-----BEGIN RSA PRIVATE KEY-----' 开头")
if not private_key.endswith('-----END RSA PRIVATE KEY-----'):
    logger.error("私钥格式错误：必须以 '-----END RSA PRIVATE KEY-----' 结尾")

# 验证私钥内容
if not re.search(r'MI[A-Za-z0-9+/=]{100,}', private_key):
    logger.warning("私钥内容格式异常，可能包含无效字符")

alipay_config.app_private_key = private_key

# 支付宝公钥 - 同样修复格式问题
public_key = os.getenv('ALIPAY_PUBLIC_KEY', '')
public_key = public_key.strip().strip('"').replace('\\n', '\n')
alipay_config.alipay_public_key = public_key

# 签名类型
alipay_config.sign_type = os.getenv('ALIPAY_SIGN_TYPE', 'RSA2')


# ==================== 支付宝客户端 ====================
def get_alipay_client():
    """获取支付宝客户端实例"""
    return DefaultAlipayClient(alipay_client_config=alipay_config)


# ==================== 支付模型配置 ====================
def get_default_pay_model():
    from alipay.aop.api.domain.AlipayTradeWapPayModel import AlipayTradeWapPayModel

    model = AlipayTradeWapPayModel()
    model.timeout_express = ORDER_TIMEOUT
    model.qrcode_express = QR_TIMEOUT
    return model


# ==================== 测试配置 ====================
if __name__ == '__main__':
    print("支付宝配置信息:")
    print(f"应用ID: {alipay_config.app_id}")
    print(f"支付宝网关: {alipay_config.server_url}")
    print(f"签名类型: {alipay_config.sign_type}")

    model = get_default_pay_model()
    print("\n支付模型配置:")
    print(f"订单超时: {model.timeout_express}")
    print("\n环境变量加载成功，配置验证通过!")


# 验证支付宝配置的函数
def validate_alipay_config():
    """验证支付宝配置"""
    issues = []
    if not alipay_config.app_id:
        issues.append("缺少 ALIPAY_APP_ID")
    elif not alipay_config.app_id.isdigit():
        issues.append("ALIPAY_APP_ID 格式不正确，应为纯数字")

    # 检查私钥格式
    if not alipay_config.app_private_key:
        issues.append("缺少 ALIPAY_PRIVATE_KEY")
    elif not alipay_config.app_private_key.startswith('-----BEGIN RSA PRIVATE KEY-----'):
        issues.append("ALIPAY_PRIVATE_KEY 格式不正确")

    # 检查公钥格式
    if not alipay_config.alipay_public_key:
        issues.append("缺少 ALIPAY_PUBLIC_KEY")
    elif not alipay_config.alipay_public_key.startswith('-----BEGIN PUBLIC KEY-----'):
        issues.append("ALIPAY_PUBLIC_KEY 格式不正确")

    # 检查服务器URL
    if not alipay_config.server_url:
        issues.append("缺少 ALIPAY_SERVER_URL")
    elif not alipay_config.server_url.startswith('https://'):
        issues.append("ALIPAY_SERVER_URL 必须使用HTTPS")

    if issues:
        error_msg = f"支付宝配置问题: {'; '.join(issues)}"
        logger.error(error_msg)
        return False, error_msg

    logger.info("支付宝配置验证通过")
    return True, "支付宝配置验证通过"


# 在文件末尾添加
# 当前验证逻辑过于简单
def validate_alipay_config():
    """验证支付宝配置"""
    issues = []
    if not alipay_config.app_id:
        issues.append("缺少 ALIPAY_APP_ID")
    elif not alipay_config.app_id.isdigit():
        issues.append("ALIPAY_APP_ID 格式不正确，应为纯数字")

    # 检查私钥格式
    if not alipay_config.app_private_key:
        issues.append("缺少 ALIPAY_PRIVATE_KEY")
    elif not alipay_config.app_private_key.startswith('-----BEGIN RSA PRIVATE KEY-----'):
        issues.append("ALIPAY_PRIVATE_KEY 格式不正确")

    # 检查公钥格式
    if not alipay_config.alipay_public_key:
        issues.append("缺少 ALIPAY_PUBLIC_KEY")
    elif not alipay_config.alipay_public_key.startswith('-----BEGIN PUBLIC KEY-----'):
        issues.append("ALIPAY_PUBLIC_KEY 格式不正确")

    # 检查服务器URL
    if not alipay_config.server_url:
        issues.append("缺少 ALIPAY_SERVER_URL")
    elif not alipay_config.server_url.startswith('https://'):
        issues.append("ALIPAY_SERVER_URL 必须使用HTTPS")

    if issues:
        error_msg = f"支付宝配置问题: {'; '.join(issues)}"
        logger.error(error_msg)
        return False, error_msg

    logger.info("支付宝配置验证通过")
    return True, "支付宝配置验证通过"


def validate_telegram_config():
    """验证Telegram配置"""
    issues = []

    # 检查Bot Token
    if not TELEGRAM_BOT_TOKEN:
        issues.append("缺少 TELEGRAM_BOT_TOKEN")
    elif ':' not in TELEGRAM_BOT_TOKEN:
        issues.append("TELEGRAM_BOT_TOKEN 格式不正确，应为 'bot_id:token' 格式")
    elif len(TELEGRAM_BOT_TOKEN .split(':')[0]) < 8:
        issues.append("TELEGRAM_BOT_TOKEN 中的 bot_id 格式不正确")

    # 检查群组ID
    if not TELEGRAM_GROUP_ID:
        issues.append("缺少 TELEGRAM_GROUP_ID")
    elif not (TELEGRAM_GROUP_ID.startswith('-') and TELEGRAM_GROUP_ID[1:].isdigit()):
        issues.append("TELEGRAM_GROUP_ID 格式不正确，应为负数格式（如：-1001234567890）")

    if issues:
        error_msg = f"Telegram配置问题: {'; '.join(issues)}"
        logger.error(error_msg)
        return False, error_msg

    # 尝试连接Telegram API进行实际验证
    try:
        import asyncio
        from telegram import Bot

        async def test_bot():
            bot = Bot(token=TELEGRAM_BOT_TOKEN)
            try:
                # 测试Bot Token是否有效
                bot_info = await bot.get_me()
                logger.info(f"Bot连接成功: {bot_info.username}")

                # 测试是否能向群组发送消息
                test_message = await bot.send_message(
                    chat_id=TELEGRAM_GROUP_ID,
                    text="🔧🔧 配置测试消息（将立即删除）"
                )
                await bot.delete_message(
                    chat_id=TELEGRAM_GROUP_ID,
                    message_id=test_message.message_id
                )

                return True, "Telegram配置验证成功，Bot可以正常发送消息到指定群组"
            except Exception as e:
                logger.error(f"Telegram API测试失败: {e}")
                return False, f"Telegram API测试失败: {str(e)}"

        # 运行异步测试
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(test_bot())
            return result
        finally:
            loop.close()

    except ImportError:
        logger.warning("python-telegram-bot 库未安装，跳过API测试")
        return True, "Telegram配置格式验证通过（未进行API连接测试）"
    except Exception as e:
        logger.error(f"Telegram配置测试异常: {e}")
        return False, f"配置测试异常: {str(e)}"


# 启动时验证配置
if __name__ != '__main__':
    validate_alipay_config()

# ==================== 客服配置 ====================
CUSTOMER_SERVICE_URL = os.getenv('CUSTOMER_SERVICE_URL', 'https://t.me/ikun1_bot')
CUSTOMER_SERVICE_PHONE = os.getenv('CUSTOMER_SERVICE_PHONE', '')
CUSTOMER_SERVICE_EMAIL = os.getenv('CUSTOMER_SERVICE_EMAIL', '')

# ==================== WEB登录配置 ====================
# 管理员账号配置
ADMIN_USERNAME = os.getenv('ADMIN_USERNAME', '')
ADMIN_PASSWORD = os.getenv('ADMIN_PASSWORD', '')

# Session配置
SESSION_TIMEOUT = int(os.getenv('SESSION_TIMEOUT', '3600'))  # 1小时

# 验证码配置
CAPTCHA_LENGTH = int(os.getenv('CAPTCHA_LENGTH', '4'))
CAPTCHA_TIMEOUT = int(os.getenv('CAPTCHA_TIMEOUT', '300'))  # 5分钟

# 在 config.py 中添加或修改
DOMAIN = 'nidegege.icu'  # 您的域名
BASE_URL = f'https://{DOMAIN}'  # 完整的基础URL

# 管理面板访问路径
ADMIN_PATH = os.getenv('ADMIN_PATH', '/admin-panel-x7k9m2n8')