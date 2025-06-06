#!/usr/bin/env python
# -*- coding: utf-8 -*-
import asyncio
import threading
import logging
from bot_common import init_db
from bot_flask import app
from bot_telegram import main as telegram_main

# 配置日志
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

def run_telegram_bot():
    """在独立线程中运行Telegram机器人"""
    try:
        # 为新线程创建新的事件循环
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        telegram_main()
    except Exception as e:
        logger.error(f"Telegram机器人启动失败: {e}")

def main():
    """主启动函数"""
    # 1. 首先初始化数据库（会自动修复表结构）
    init_db()

    # 2. 启动Telegram机器人线程
    telegram_thread = threading.Thread(target=run_telegram_bot, daemon=True)
    telegram_thread.start()

    # 3. 启动Flask应用
    logger.info("启动Flask Web服务...")
    app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)

if __name__ == '__main__':
    main()