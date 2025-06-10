#!/usr/bin/env python
# -*- coding: utf-8 -*-
import logging
import sqlite3
import qrcode
import time
import os
import traceback
from io import BytesIO
import config
from config import alipay_config, get_default_pay_model, get_alipay_client
from decimal import Decimal
import threading

# 支付宝 SDK 必要导入
from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
from alipay.aop.api.request.AlipayTradeWapPayRequest import AlipayTradeWapPayRequest
from alipay.aop.api.domain.AlipayTradeWapPayModel import AlipayTradeWapPayModel


# ========== 数据库操作 ==========
# 在init_db函数中添加状态历史表创建
def init_db():
    """初始化数据库，创建订单表和商品表"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    # 先检查表是否存在
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='orders'")
    table_exists = c.fetchone()

    if table_exists:
        # 检查id字段类型
        c.execute("PRAGMA table_info(orders)")
        columns = c.fetchall()
        id_column = next((col for col in columns if col[1] == 'id'), None)

        # 如果id字段是INTEGER类型，需要重建表结构
        if id_column and 'INTEGER' in id_column[2].upper():
            logging.info("检测到id字段为INTEGER类型，需要重建表结构")

            # 备份现有数据
            c.execute("CREATE TABLE orders_backup AS SELECT * FROM orders")

            # 删除原表
            c.execute("DROP TABLE orders")

            # 创建新表结构
            # 在init_db函数中，修改orders表创建语句
            c.execute('''CREATE TABLE orders
                         (
                             id         TEXT PRIMARY KEY,
                             user_id    TEXT,
                             amount     REAL,
                             status     TEXT,
                             chat_id    TEXT,
                             message_id INTEGER,
                             username   TEXT,
                             created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                             subject    TEXT
                         )''')

            # 迁移数据（为旧数据生成新的字符串ID）
            c.execute("SELECT * FROM orders_backup")
            old_orders = c.fetchall()

            for order in old_orders:
                old_id, user_id, amount, status, chat_id, message_id, username, created_at = order
                # 为旧订单生成新的字符串ID
                new_id = f"migrated_{old_id}_{int(time.time())}"
                c.execute(
                    "INSERT INTO orders (id, user_id, amount, status, chat_id, message_id, username, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (new_id, user_id, amount, status, chat_id, message_id, username, created_at))

            # 删除备份表
            c.execute("DROP TABLE orders_backup")
            logging.info("表结构重建完成，数据迁移成功")

        # 检查是否有新增的列
        c.execute("PRAGMA table_info(orders)")
        columns = [column[1] for column in c.fetchall()]

        # 添加商品说明字段
        if 'subject' not in columns:
            c.execute("ALTER TABLE orders ADD COLUMN subject TEXT")
            logging.info("已添加subject列到orders表")

        if 'created_at' not in columns:
            c.execute("ALTER TABLE orders ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            logging.info("已添加created_at列到orders表")

        if 'chat_id' not in columns:
            c.execute("ALTER TABLE orders ADD COLUMN chat_id TEXT")
            logging.info("已添加chat_id列到orders表")

        if 'message_id' not in columns:
            c.execute("ALTER TABLE orders ADD COLUMN message_id INTEGER")
            logging.info("已添加message_id列到orders表")

        if 'username' not in columns:
            c.execute("ALTER TABLE orders ADD COLUMN username TEXT")
            logging.info("已添加username列到orders表")
    else:
        # 创建新表（使用TEXT类型的id）
        c.execute('''CREATE TABLE orders
                     (
                         id         TEXT PRIMARY KEY,
                         user_id    TEXT,
                         amount     REAL,
                         status     TEXT,
                         chat_id    TEXT,
                         message_id INTEGER,
                         username   TEXT,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                         subject    TEXT
                     )''')
        logging.info("已创建orders表")

    # 创建商品表
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='products'")
    products_table_exists = c.fetchone()

    if not products_table_exists:
        c.execute('''CREATE TABLE products
                     (
                         id INTEGER PRIMARY KEY AUTOINCREMENT,
                         name TEXT NOT NULL,
                         description TEXT,
                         price REAL NOT NULL,
                         category TEXT,
                         status TEXT DEFAULT 'active',
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                         updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                     )''')
        logging.info("已创建products表")

        # 插入默认商品
        default_products = [
            ('VIP会员', '月度VIP会员服务', 30.0, '会员服务'),
            ('游戏点卡', '100点游戏点卡', 10.0, '游戏道具'),
            ('高级功能', '解锁高级功能包', 50.0, '功能服务')
        ]

        for product in default_products:
            c.execute("INSERT INTO products (name, description, price, category) VALUES (?, ?, ?, ?)", product)

        logging.info("已插入默认商品数据")

    # 创建系统配置表
    c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='system_config'")
    config_table_exists = c.fetchone()

    if not config_table_exists:
        c.execute('''CREATE TABLE system_config
                     (
                         id           INTEGER PRIMARY KEY AUTOINCREMENT,
                         config_key   TEXT UNIQUE NOT NULL,
                         config_value TEXT,
                         description  TEXT,
                         created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                         updated_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                     )''')
        logging.info("已创建system_config表")

        # 插入默认配置
        default_configs = [
            ('ALIPAY_APP_ID', '', '支付宝应用ID'),
            ('ALIPAY_APP_PRIVATE_KEY', '', '支付宝应用私钥'),
            ('ALIPAY_PUBLIC_KEY', '', '支付宝公钥'),
            ('ALIPAY_NOTIFY_URL', '', '支付宝异步通知地址'),
            ('ALIPAY_RETURN_URL', '', '支付宝同步跳转地址'),
            ('ALIPAY_SIGN_TYPE', 'RSA2', '支付宝签名类型'),
            ('ALIPAY_DEBUG', 'True', '支付宝调试模式'),
            ('ALIPAY_SERVER_URL', 'https://openapi.alipaydev.com/gateway.do', '支付宝服务器地址'),
            ('TELEGRAM_BOT_TOKEN', '', 'Telegram机器人Token'),
            ('TELEGRAM_GROUP_ID', '', 'Telegram群组ID')
        ]

        for config_key, config_value, description in default_configs:
            c.execute("INSERT INTO system_config (config_key, config_value, description) VALUES (?, ?, ?)",
                      (config_key, config_value, description))

        logging.info("已插入默认配置数据")

    # 创建订单状态历史表
    c.execute('''
        CREATE TABLE IF NOT EXISTS order_status_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT NOT NULL,
            old_status TEXT,
            new_status TEXT NOT NULL,
            changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            changed_by TEXT DEFAULT 'system',
            change_reason TEXT,
            FOREIGN KEY (order_id) REFERENCES orders (id)
        )
    ''')
    
    # 添加状态枚举约束
    c.execute('''
        CREATE TABLE IF NOT EXISTS valid_order_statuses (
            status TEXT PRIMARY KEY
        )
    ''')
    
    # 插入有效状态
    valid_statuses = ['pending', 'paid', 'cancelled', 'expired']
    for status in valid_statuses:
        c.execute('INSERT OR IGNORE INTO valid_order_statuses (status) VALUES (?)', (status,))
    
    logging.info("已创建订单状态历史表和状态约束表")

    conn.commit()
    conn.close()


# 商品管理函数
def get_products():
    """获取所有商品"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM products WHERE status = 'active' ORDER BY created_at DESC")
    products = c.fetchall()
    conn.close()
    return products


def add_product(name, description, price, category):
    """添加新商品"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("INSERT INTO products (name, description, price, category) VALUES (?, ?, ?, ?)",
              (name, description, price, category))
    product_id = c.lastrowid
    conn.commit()
    conn.close()
    return product_id


def update_product(product_id, name, description, price, category):
    """更新商品信息"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute(
        "UPDATE products SET name = ?, description = ?, price = ?, category = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (name, description, price, category, product_id))
    conn.commit()
    conn.close()


def delete_product(product_id):
    """删除商品（软删除）"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("UPDATE products SET status = 'deleted', updated_at = CURRENT_TIMESTAMP WHERE id = ?", (product_id,))
    conn.commit()
    conn.close()


def get_product_by_id(product_id):
    """根据ID获取商品信息"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM products WHERE id = ?", (product_id,))
    product = c.fetchone()
    conn.close()
    return product


def generate_unique_order_id():
    """生成唯一的订单ID - 纯数字版本"""
    import time
    import random
    # 使用时间戳 + 随机数确保唯一性
    timestamp = int(time.time())
    random_num = random.randint(1000, 9999)  # 4位随机数
    return f"{timestamp}{random_num}"  # 纯数字字符串


# 在create_order函数中添加明确的时间戳
from datetime import datetime


# 在 create_order 函数的返回部分添加监控启动
def create_order(user_id, amount, chat_id=None, message_id=None, username=None, subject=None):
    """创建新订单 - 支持自定义商品说明"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    try:
        # 检查是否存在相同用户的未完成订单
        c.execute("SELECT id FROM orders WHERE user_id = ? AND status = 'pending'", (user_id,))
        existing_orders = c.fetchall()

        # 将所有未完成订单标记为取消
        if existing_orders:
            for order in existing_orders:
                c.execute("UPDATE orders SET status = 'cancelled' WHERE id = ?", (order[0],))
                logging.info(f"取消用户 {user_id} 的未完成订单: {order[0]}")

        # 始终创建新的唯一订单
        unique_order_id = generate_unique_order_id()

        # 默认商品说明
        if not subject:
            subject = f"充值{amount}元"

        # 获取当前本地时间
        from datetime import datetime, timezone, timedelta
        # 设置为中国时区 (UTC+8)
        china_tz = timezone(timedelta(hours=8))
        current_time = datetime.now(china_tz).strftime('%Y-%m-%d %H:%M:%S')

        # 确保所有参数类型正确，明确设置创建时间
        c.execute(
            "INSERT INTO orders (id, user_id, amount, status, chat_id, message_id, username, subject, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (str(unique_order_id), str(user_id), float(amount), 'pending',
             str(chat_id) if chat_id else None,
             int(message_id) if message_id else None,
             str(username) if username else None,
             str(subject), current_time))

        conn.commit()
        logging.info(f"创建新订单成功: {unique_order_id}, 用户: {user_id}, 金额: {amount}, 时间: {current_time}")
        
        # 🚀 立即启动超快速监控
        try:
            from bot_flask import start_ultra_fast_order_monitor
            start_ultra_fast_order_monitor(unique_order_id)
            logging.info(f"✅ 订单 {unique_order_id} 超快速监控已启动")
        except Exception as monitor_error:
            logging.error(f"启动订单监控失败: {monitor_error}")
            # 不影响订单创建，继续执行
        
        return unique_order_id

    except Exception as e:
        conn.rollback()
        logging.error(f"创建订单失败: {e}")
        import traceback
        logging.error(traceback.format_exc())
        raise
    finally:
        conn.close()


def get_order_by_id(order_id):
    """根据订单ID获取订单信息"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
    order = c.fetchone()
    conn.close()
    return order


def update_order_with_audit(order_id, new_status, change_reason="system_update", changed_by="system"):
    """带审计功能的订单状态更新"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()

    try:
        # 开始事务
        conn.execute('BEGIN IMMEDIATE')

        # 获取当前状态（移除FOR UPDATE，SQLite不支持）
        c.execute("SELECT status FROM orders WHERE id = ?", (order_id,))
        result = c.fetchone()

        if not result:
            logging.error(f"订单 {order_id} 不存在")
            conn.rollback()
            return False

        old_status = result[0]

        # 幂等性检查
        if old_status == new_status:
            logging.info(f"订单 {order_id} 状态已为 {new_status}，跳过更新")
            conn.commit()
            return True

        # 验证状态转换合法性
        if not is_valid_status_transition(old_status, new_status):
            logging.error(f"非法状态转换: {old_status} -> {new_status}")
            conn.rollback()
            return False

        # 更新订单状态
        c.execute("UPDATE orders SET status = ? WHERE id = ?", (new_status, order_id))
        affected_rows = c.rowcount

        if affected_rows == 0:
            logging.error(f"订单 {order_id} 状态更新失败")
            conn.rollback()
            return False

        # 检查order_status_history表是否存在
        c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='order_status_history'")
        if c.fetchone():
            # 记录状态变更历史
            c.execute("""
                INSERT INTO order_status_history 
                (order_id, old_status, new_status, changed_by, change_reason)
                VALUES (?, ?, ?, ?, ?)
            """, (order_id, old_status, new_status, changed_by, change_reason))
        else:
            logging.warning("order_status_history表不存在，跳过历史记录")

        # 提交事务
        conn.commit()
        logging.info(f"订单 {order_id} 状态更新成功: {old_status} -> {new_status}")
        
        # 在状态更新成功后添加通知逻辑
        if new_status == 'paid':
            # 触发支付成功通知
            try:
                from bot_flask import enqueue_notification
                enqueue_notification(order_id)
                logging.info(f"已为订单 {order_id} 加入通知队列")
            except Exception as e:
                logging.warning(f"加入通知队列失败: {e}")
        
        return True

    except Exception as e:
        conn.rollback()
        logging.error(f"订单 {order_id} 状态更新异常: {e}")
        return False
    finally:
        conn.close()

def is_valid_status_transition(old_status, new_status):
    """验证状态转换合法性"""
    # 幂等性：相同状态转换总是允许的
    if old_status == new_status:
        return True
        
    valid_transitions = {
        'pending': ['paid', 'cancelled', 'expired'],
        'paid': [],  # 已支付状态不可变更（除了幂等操作）
        'cancelled': [],
        'expired': ['paid']  # 过期订单可以支付
    }
    return new_status in valid_transitions.get(old_status, [])

# 保持向后兼容
def update_order(order_id, status):
    """向后兼容的更新函数"""
    return update_order_with_audit(order_id, status)


def get_orders():
    """获取所有订单"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT * FROM orders ORDER BY created_at DESC")
    orders = c.fetchall()
    conn.close()
    return orders


# 在 get_orders 函数后添加以下函数

def clear_all_orders():
    """清空所有订单数据"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("DELETE FROM orders")
    conn.commit()
    conn.close()
    logging.info("All orders have been cleared from database")


# ========== 支付宝支付 ==========
def generate_alipay_url(order_id, amount, subject):
    """生成支付宝手机网站支付链接"""
    try:
        # 创建手机网站支付请求
        request = AlipayTradeWapPayRequest()

        # 设置业务参数
        model = get_default_pay_model()
        model.out_trade_no = str(order_id)
        model.total_amount = str(amount)
        model.subject = subject
        model.product_code = "QUICK_WAP_PAY"  # 手机网站支付产品码

        request.biz_model = model

        # 设置回调地址（只在配置了且可访问时设置）
        from config import ALIPAY_NOTIFY_URL, ALIPAY_RETURN_URL

        # 只有在回调地址不是本地地址时才设置
        if ALIPAY_NOTIFY_URL and not ALIPAY_NOTIFY_URL.startswith('http://127.0.0.1'):
            request.notify_url = ALIPAY_NOTIFY_URL
            logging.info(f"设置异步通知地址: {ALIPAY_NOTIFY_URL}")
        else:
            logging.warning("跳过异步通知地址设置（本地地址或未配置）")

        if ALIPAY_RETURN_URL and not ALIPAY_RETURN_URL.startswith('http://127.0.0.1'):
            request.return_url = ALIPAY_RETURN_URL
            logging.info(f"设置同步跳转地址: {ALIPAY_RETURN_URL}")
        else:
            logging.warning("跳过同步跳转地址设置（本地地址或未配置）")

        # 获取支付宝客户端
        client = get_alipay_client()

        # 添加调试日志 - 修复点：详细记录私钥信息
        logging.info(f"Alipay config: app_id={alipay_config.app_id}")
        logging.info(f"Private key length: {len(alipay_config.app_private_key)}")
        logging.info(f"Private key prefix: {alipay_config.app_private_key[:100]}")

        # 验证私钥格式
        if not alipay_config.app_private_key.startswith('-----BEGIN RSA PRIVATE KEY-----'):
            logging.error("Invalid private key format! Missing BEGIN marker")
        if not alipay_config.app_private_key.endswith('-----END RSA PRIVATE KEY-----'):
            logging.error("Invalid private key format! Missing END marker")

        # 生成支付链接（使用GET方法）
        response = client.page_execute(request, http_method="GET")

        logging.info(f"支付链接生成成功，订单号: {order_id}")
        return response

    except Exception as e:
        # 修复点：更详细的错误日志记录
        logging.error(f"生成支付宝支付链接失败: {e}")
        logging.error(f"私钥长度: {len(alipay_config.app_private_key)}")
        logging.error(f"私钥开头: {alipay_config.app_private_key[:100]}")
        logging.error(f"完整错误: {traceback.format_exc()}")
        return None  # 返回None而不是抛出异常


# ========== Web界面辅助函数 ==========
def generate_qr_code(url):
    """生成二维码图片并返回字节流"""
    import qrcode
    from io import BytesIO

    try:
        # 优化二维码配置，减小文件大小
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_L,  # 最低纠错级别
            box_size=8,  # 减小盒子大小
            border=2,  # 减小边框
        )

        # 添加数据并生成二维码
        qr.add_data(url)
        qr.make(fit=True)

        # 创建二维码图片 - 修复：通过qr对象调用make_image
        img = qr.make_image(fill_color="black", back_color="white")

        # 保存到字节流
        bio = BytesIO()
        img.save(bio, format='PNG')
        bio.seek(0)  # 重置指针到开头

        return bio

    except Exception as e:
        logging.error(f"生成二维码失败: {e}")
        return None

# ========== 配置管理函数 ==========
def get_all_configs():
    """获取所有配置项"""
    try:
        import config
        configs = {
            'alipay_appid': getattr(config, 'ALIPAY_APP_ID', ''),
            'alipay_gateway': getattr(config, 'ALIPAY_GATEWAY', 'https://openapi.alipay.com/gateway.do'),
            'alipay_return_url': getattr(config, 'ALIPAY_RETURN_URL', ''),
            'alipay_notify_url': getattr(config, 'ALIPAY_NOTIFY_URL', ''),
            'alipay_app_private_key': getattr(config, 'ALIPAY_APP_PRIVATE_KEY', ''),
            'alipay_public_key': getattr(config, 'ALIPAY_PUBLIC_KEY', ''),
            'telegram_bot_token': getattr(config, 'TELEGRAM_BOT_TOKEN', ''),
            'telegram_group_id': getattr(config, 'TELEGRAM_GROUP_ID', ''),  # ✅ 修复：使用正确变量名
        }
        return configs
    except Exception as e:
        logging.error(f"获取配置失败: {e}")
        return {}

def set_config(key, value):
    """设置配置项"""
    try:
        import config
        # 将配置键转换为大写
        config_key = key.upper()
        setattr(config, config_key, value)
        logging.info(f"配置项 {config_key} 已更新")
        return True
    except Exception as e:
        logging.error(f"设置配置失败: {e}")
        return False

def update_env_file(configs):
    """更新.env文件"""
    try:
        env_file = '.env'
        env_lines = []
        
        # 读取现有.env文件
        if os.path.exists(env_file):
            with open(env_file, 'r', encoding='utf-8') as f:
                env_lines = f.readlines()
        
        # 更新配置项
        updated_keys = set()
        for i, line in enumerate(env_lines):
            line = line.strip()
            if '=' in line and not line.startswith('#'):
                key = line.split('=')[0].strip()
                config_key = key.lower()
                if config_key in configs:
                    env_lines[i] = f"{key}={configs[config_key]}\n"
                    updated_keys.add(config_key)
        
        # 添加新的配置项
        for key, value in configs.items():
            if key not in updated_keys:
                env_key = key.upper()
                env_lines.append(f"{env_key}={value}\n")
        
        # 写入.env文件
        with open(env_file, 'w', encoding='utf-8') as f:
            f.writelines(env_lines)
        
        logging.info("环境变量文件已更新")
        return True
    except Exception as e:
        logging.error(f"更新环境变量文件失败: {e}")
        return False


def get_payment_statistics():
    """获取支付统计信息"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    
    # 今日支付统计
    c.execute("""
        SELECT 
            COUNT(*) as total_orders,
            COUNT(CASE WHEN status = 'paid' THEN 1 END) as paid_orders,
            COUNT(CASE WHEN status = 'pending' THEN 1 END) as pending_orders,
            COUNT(CASE WHEN status = 'cancelled' THEN 1 END) as cancelled_orders
        FROM orders 
        WHERE DATE(created_at) = DATE('now', 'localtime')
    """)
    
    stats = c.fetchone()
    
    # 状态变更延迟统计
    c.execute("""
        SELECT 
            AVG(JULIANDAY(changed_at) - JULIANDAY(o.created_at)) * 24 * 60 as avg_delay_minutes
        FROM order_status_history h
        JOIN orders o ON h.order_id = o.id
        WHERE h.new_status = 'paid' 
        AND DATE(h.changed_at) = DATE('now', 'localtime')
    """)
    
    delay_stats = c.fetchone()
    conn.close()
    
    return {
        'total_orders': stats[0],
        'paid_orders': stats[1], 
        'pending_orders': stats[2],
        'cancelled_orders': stats[3],
        'avg_payment_delay_minutes': delay_stats[0] if delay_stats[0] else 0
    }

def check_payment_anomalies():
    """检查支付异常"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    
    # 检查长时间未支付订单
    c.execute("""
        SELECT id, created_at 
        FROM orders 
        WHERE status = 'pending' 
        AND JULIANDAY('now', 'localtime') - JULIANDAY(created_at) > 0.5
    """)
    
    overdue_orders = c.fetchall()
    
    # 检查状态更新失败
    c.execute("""
        SELECT COUNT(*) 
        FROM orders 
        WHERE status = 'pending' 
        AND JULIANDAY('now', 'localtime') - JULIANDAY(created_at) > 0.1
    """)
    
    stuck_orders = c.fetchone()[0]
    conn.close()
    
    return {
        'overdue_orders': len(overdue_orders),
        'stuck_orders': stuck_orders
    }