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

def run_flask_app():
    """在独立线程中运行Flask应用"""
    try:
        logger.info("启动Flask Web服务...")
        app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)
    except Exception as e:
        logger.error(f"Flask应用启动失败: {e}")

def main():
    """主启动函数"""
    # 1. 首先初始化数据库（会自动修复表结构）
    init_db()

    # 2. 启动Flask应用线程
    flask_thread = threading.Thread(target=run_flask_app, daemon=True)
    flask_thread.start()
    
    # 给Flask一点时间启动
    import time
    time.sleep(2)

    # 3. 在主线程中启动Telegram机器人
    logger.info("Telegram Bot 启动中...")
    telegram_main()

if __name__ == '__main__':
    main()