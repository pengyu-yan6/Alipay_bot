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

# 支付宝 SDK 必要导入
from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
from alipay.aop.api.request.AlipayTradeWapPayRequest import AlipayTradeWapPayRequest
from alipay.aop.api.domain.AlipayTradeWapPayModel import AlipayTradeWapPayModel


# ========== 数据库操作 ==========
# 在init_db函数中添加配置表创建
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
        
        # 如果id字段是INTEGER类型，需要重建表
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
                             id TEXT PRIMARY KEY,
                             user_id TEXT,
                             amount REAL,
                             status TEXT,
                             chat_id TEXT,
                             message_id INTEGER,
                             username TEXT,
                             created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                             subject TEXT
                         )''')
            
            # 迁移数据（为旧数据生成新的字符串ID）
            c.execute("SELECT * FROM orders_backup")
            old_orders = c.fetchall()
            
            for order in old_orders:
                old_id, user_id, amount, status, chat_id, message_id, username, created_at = order
                # 为旧订单生成新的字符串ID
                new_id = f"migrated_{old_id}_{int(time.time())}"
                c.execute("INSERT INTO orders (id, user_id, amount, status, chat_id, message_id, username, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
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
                         id TEXT PRIMARY KEY,
                         user_id TEXT,
                         amount REAL,
                         status TEXT,
                         chat_id TEXT,
                         message_id INTEGER,
                         username TEXT,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                         subject TEXT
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
                         id INTEGER PRIMARY KEY AUTOINCREMENT,
                         config_key TEXT UNIQUE NOT NULL,
                         config_value TEXT,
                         description TEXT,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                         updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
    c.execute("UPDATE products SET name = ?, description = ?, price = ?, category = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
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
        c.execute("INSERT INTO orders (id, user_id, amount, status, chat_id, message_id, username, subject, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                  (str(unique_order_id), str(user_id), float(amount), 'pending', 
                   str(chat_id) if chat_id else None, 
                   int(message_id) if message_id else None, 
                   str(username) if username else None,
                   str(subject), current_time))
        
        conn.commit()
        logging.info(f"创建新订单成功: {unique_order_id}, 用户: {user_id}, 金额: {amount}, 时间: {current_time}")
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


def update_order(order_id, status):
    """更新订单状态"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
    conn.commit()
    conn.close()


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
        
        # 生成支付链接（使用GET方法）
        response = client.page_execute(request, http_method="GET")
        
        logging.info(f"支付链接生成成功，订单号: {order_id}")
        return response
        
    except Exception as e:
        logging.error(f"生成支付宝支付链接失败: {e}")
        import traceback
        logging.error(traceback.format_exc())
        raise


# ========== Web界面辅助函数 ==========
def generate_qr_code(url):
    """生成二维码图片并返回字节流"""
    import qrcode
    from io import BytesIO
    
    # 优化二维码配置，减小文件大小
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,  # 最低纠错级别
        box_size=8,  # 减小盒子大小
        border=2,   # 减小边框
    )
    qr.add_data(url)
    qr.make(fit=True)
    
    # 生成图片
    img = qr.make_image(fill_color="black", back_color="white")
    bio = BytesIO()
    img.save(bio, 'PNG', optimize=True)  # 优化PNG
    bio.seek(0)
    return bio

# 配置管理函数
def get_config(key, default_value=None):
    """获取配置值"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("SELECT config_value FROM system_config WHERE config_key = ?", (key,))
    result = c.fetchone()
    conn.close()
    return result[0] if result else default_value

def set_config(key, value):
    """设置配置值"""
    conn = sqlite3.connect('database.db')
    c = conn.cursor()
    c.execute("UPDATE system_config SET config_value = ?, updated_at = CURRENT_TIMESTAMP WHERE config_key = ?", (value, key))
    if c.rowcount == 0:
        c.execute("INSERT INTO system_config (config_key, config_value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()

# 当前代码缺乏异常处理
def get_all_configs():
    try:
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("SELECT config_key, config_value FROM system_config")
        configs = c.fetchall()
        conn.close()
        return {config[0]: config[1] for config in configs}
    except sqlite3.Error as e:
        logging.error(f"数据库操作失败: {e}")
        return {}
    except Exception as e:
        logging.error(f"获取配置失败: {e}")
        return {}

def update_env_file(configs):
    """更新.env文件"""
    try:
        env_path = '.env'
        
        # 读取现有内容
        existing_content = {}
        if os.path.exists(env_path):
            with open(env_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#') and '=' in line:
                        key, value = line.split('=', 1)
                        existing_content[key] = value
        
        # 更新配置
        for key, value in configs.items():
            if value is not None:
                existing_content[key] = value
        
        # 写回文件
        with open(env_path, 'w', encoding='utf-8') as f:
            f.write("# 支付宝配置\n")
            f.write(f"ALIPAY_APP_ID={existing_content.get('ALIPAY_APP_ID', '')}\n")
            f.write(f"ALIPAY_SERVER_URL={existing_content.get('ALIPAY_SERVER_URL', 'https://openapi-sandbox.dl.alipaydev.com/gateway.do')}\n")
            f.write(f"ALIPAY_SIGN_TYPE={existing_content.get('ALIPAY_SIGN_TYPE', 'RSA2')}\n\n")
            
            # 私钥处理
            private_key = existing_content.get('ALIPAY_PRIVATE_KEY', '')
            if private_key and not private_key.startswith('"'):
                private_key = f'"{private_key}"'
            f.write(f"ALIPAY_PRIVATE_KEY={private_key}\n\n")
            
            # 公钥处理
            public_key = existing_content.get('ALIPAY_PUBLIC_KEY', '')
            if public_key and not public_key.startswith('"'):
                public_key = f'"{public_key}"'
            f.write(f"ALIPAY_PUBLIC_KEY={public_key}\n\n")
            
            f.write("# Telegram配置\n")
            f.write(f"TELEGRAM_BOT_TOKEN={existing_content.get('TELEGRAM_BOT_TOKEN', '')}\n")
            f.write(f"TELEGRAM_GROUP_ID={existing_content.get('TELEGRAM_GROUP_ID', '')}\n\n")
            
            f.write("# 网站配置\n")
            f.write(f"YOUR_DOMAIN={existing_content.get('YOUR_DOMAIN', '')}\n")
            f.write(f"ORDER_TIMEOUT={existing_content.get('ORDER_TIMEOUT', '2h')}\n")
            f.write(f"QR_TIMEOUT={existing_content.get('QR_TIMEOUT', '30m')}\n\n")
            
            f.write("# 支付宝回调配置\n")
            f.write(f"ALIPAY_NOTIFY_URL={existing_content.get('ALIPAY_NOTIFY_URL', '')}\n")
            f.write(f"ALIPAY_RETURN_URL={existing_content.get('ALIPAY_RETURN_URL', '')}\n")
        
        logging.info("已更新.env文件")
        return True
    except Exception as e:
        logging.error(f"更新.env文件失败: {e}")
        return False