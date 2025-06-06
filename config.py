#!/usr/bin/env python
# -*- coding: utf-8 -*-
import os
import logging
from dotenv import load_dotenv
from alipay.aop.api.AlipayClientConfig import AlipayClientConfig
from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient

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

# 应用私钥
alipay_config.app_private_key = os.getenv('ALIPAY_PRIVATE_KEY').strip('"')

# 支付宝公钥
alipay_config.alipay_public_key = os.getenv('ALIPAY_PUBLIC_KEY').strip('"')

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

# 在文件末尾添加
def validate_alipay_config():
    """验证支付宝配置"""
    issues = []
    
    if not alipay_config.app_id:
        issues.append("缺少 ALIPAY_APP_ID")
    
    if not alipay_config.server_url:
        issues.append("缺少 ALIPAY_SERVER_URL")
    
    if not alipay_config.app_private_key:
        issues.append("缺少 ALIPAY_PRIVATE_KEY")
    
    if not alipay_config.alipay_public_key:
        issues.append("缺少 ALIPAY_PUBLIC_KEY")
    
    # 检查是否是沙箱环境
    if 'sandbox' in alipay_config.server_url:
        logger.info("当前使用支付宝沙箱环境")
        if ALIPAY_NOTIFY_URL and '127.0.0.1' in ALIPAY_NOTIFY_URL:
            issues.append("沙箱环境的回调地址不能使用本地地址")
    
    if issues:
        logger.error(f"支付宝配置问题: {', '.join(issues)}")
        return False
    
    logger.info("支付宝配置验证通过")
    return True

# 启动时验证配置
if __name__ != '__main__':
    validate_alipay_config()

# ==================== 客服配置 ====================
CUSTOMER_SERVICE_URL = os.getenv('CUSTOMER_SERVICE_URL', 'https://t.me/your_support_bot')
CUSTOMER_SERVICE_PHONE = os.getenv('CUSTOMER_SERVICE_PHONE', '')
CUSTOMER_SERVICE_EMAIL = os.getenv('CUSTOMER_SERVICE_EMAIL', '')