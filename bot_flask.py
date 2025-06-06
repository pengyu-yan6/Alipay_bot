#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os
import logging
import time
import asyncio
import threading
import requests
import sqlite3  # 添加这行导入
from flask import Flask, render_template, request, redirect, url_for, jsonify, flash
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from bot_common import (
    init_db, generate_alipay_url, generate_qr_code, get_orders, update_order, get_order_by_id,
    get_products, add_product, update_product, delete_product, get_product_by_id, create_order
)
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_GROUP_ID, CUSTOMER_SERVICE_URL, CUSTOMER_SERVICE_PHONE, CUSTOMER_SERVICE_EMAIL

# 创建Flask应用实例
app = Flask(__name__, template_folder='wbe/templates', static_folder='wbe/static')
app.secret_key = 'your-secret-key-here'  # 用于flash消息

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

@app.route('/')
def index():
    """显示订单管理页面"""
    try:
        orders = get_orders()
        products = get_products()
        return render_template('index.html', orders=orders, products=products)
    except Exception as e:
        logging.error(f"首页加载失败: {e}")
        # 尝试修复数据库
        try:
            init_db()
            orders = get_orders()
            products = get_products()
            return render_template('index.html', orders=orders, products=products)
        except Exception as e2:
            return f"页面加载失败，请运行数据库修复脚本: {str(e2)}", 500

@app.route('/products')
def products_page():
    """商品管理页面 - 重定向到主页面的商品管理标签"""
    try:
        # 重定向到主页，用户可以在那里管理商品
        return redirect(url_for('index') + '#manage')
    except Exception as e:
        logging.error(f"商品页面重定向失败: {e}")
        return redirect(url_for('index'))
    try:
        products = get_products()
        return render_template('products.html', products=products)
    except Exception as e:
        logging.error(f"商品页面加载失败: {e}")
        return f"页面加载失败: {str(e)}", 500

@app.route('/add_product', methods=['POST'])
def add_product_route():
    """添加商品"""
    try:
        name = request.form['name'].strip()
        description = request.form.get('description', '').strip()
        price = float(request.form['price'])
        category = request.form.get('category', '').strip()
        
        if not name or price <= 0:
            return "商品名称不能为空，价格必须大于0", 400
        
        product_id = add_product(name, description, price, category)
        
        return redirect(url_for('products_page'))
        
    except ValueError:
        return "请输入有效的价格", 400
    except Exception as e:
        logging.error(f"添加商品失败: {e}")
        return f"添加商品失败: {str(e)}", 500

@app.route('/update_product/<int:product_id>', methods=['POST'])
def update_product_route(product_id):
    """更新商品"""
    try:
        name = request.form['name'].strip()
        description = request.form.get('description', '').strip()
        price = float(request.form['price'])
        category = request.form.get('category', '').strip()
        
        if not name or price <= 0:
            return "商品名称不能为空，价格必须大于0", 400
        
        update_product(product_id, name, description, price, category)
        
        return redirect(url_for('products_page'))
        
    except ValueError:
        return "请输入有效的价格", 400
    except Exception as e:
        logging.error(f"更新商品失败: {e}")
        return f"更新商品失败: {str(e)}", 500

@app.route('/delete_product/<int:product_id>', methods=['POST'])
def delete_product_route(product_id):
    """删除商品"""
    try:
        delete_product(product_id)
        return redirect(url_for('products_page'))
    except Exception as e:
        logging.error(f"删除商品失败: {e}")
        return f"删除商品失败: {str(e)}", 500

@app.route('/buy_product/<int:product_id>', methods=['POST'])
def buy_product_route(product_id):
    """购买商品"""
    try:
        product = get_product_by_id(product_id)
        if not product:
            return "商品不存在", 404
        
        # 解析商品信息
        _, name, description, price, category, status, created_at, updated_at = product
        
        if status != 'active':
            return "商品已下架", 400
        
        # 生成商品说明
        subject = f"{name} - {description}" if description else name
        
        # 创建订单记录到数据库（关键修复！）
        order_id = create_order(
            user_id="web_user",  # Web端用户标识
            amount=float(price),
            chat_id=None,
            message_id=None,
            username="web_user",
            subject=subject
        )
        
        # 生成支付URL
        payment_url = generate_alipay_url(order_id, price, subject)
        
        if not payment_url:
            return "支付链接生成失败，请检查支付宝配置", 500
        
        # 生成二维码
        bio = generate_qr_code(payment_url)
        
        # 确保目录存在
        qr_dir = "wbe/static/qr_codes"
        os.makedirs(qr_dir, exist_ok=True)
        
        filename = f"{qr_dir}/product_{product_id}_{int(time.time())}.png"
        
        # 将字节流保存为文件
        with open(filename, 'wb') as f:
            bio.seek(0)
            f.write(bio.read())
        
        # 发送群组通知（如果配置了Telegram）
        try:
            if TELEGRAM_BOT_TOKEN and TELEGRAM_GROUP_ID:
                telegram_api_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
                message_data = {
                    'chat_id': TELEGRAM_GROUP_ID,
                    'text': f"商品购买请求（来自Web端）\n📦 商品：{name}\n💰 价格：{price}元\n🆔 订单号：{order_id}"
                }
                requests.post(telegram_api_url, data=message_data)
        except Exception as e:
            logging.error(f"发送群组通知失败: {e}")
        
        # 返回包含二维码的页面
        return render_template('show_qr.html',
                               qr_file=filename.replace('wbe/static/', ''),
                               amount=price,
                               subject=subject,
                               product_name=name,
                               payment_url=payment_url[:200] + '...' if len(payment_url) > 200 else payment_url)
        
    except Exception as e:
        logging.error(f"商品购买失败: {e}")
        return f"购买失败: {str(e)}", 500

@app.route('/send_qr', methods=['POST'])
def send_qr():
    """向群组发送二维码（从网页触发）"""
    try:
        # 从表单获取金额和商品说明
        amount = float(request.form['amount'])
        subject = request.form.get('subject', '').strip()
        
        if amount <= 0:
            return "金额必须大于0", 400
        
        # 如果没有提供商品说明，使用默认值
        if not subject:
            subject = f"充值{amount}元"
        else:
            # 限制长度
            subject = subject[:50]
        
        # 生成订单ID
        order_id = f"admin_{int(time.time())}"
        
        # 生成支付URL
        payment_url = generate_alipay_url(order_id, amount, subject)
        
        if not payment_url:
            return "支付链接生成失败，请检查支付宝配置", 500

        # 检查生成的URL是否包含支付宝域名
        if 'alipay' not in payment_url.lower():
            logging.warning(f"生成的URL可能不是有效的支付宝链接: {payment_url[:100]}...")

        # 生成二维码
        bio = generate_qr_code(payment_url)

        # 确保目录存在
        qr_dir = "wbe/static/qr_codes"
        os.makedirs(qr_dir, exist_ok=True)
        
        filename = f"{qr_dir}/admin_{int(time.time())}.png"

        # 将字节流保存为文件
        with open(filename, 'wb') as f:
            bio.seek(0)
            f.write(bio.read())

        # 发送群组通知（如果配置了Telegram）
        try:
            if TELEGRAM_BOT_TOKEN and TELEGRAM_GROUP_ID:
                telegram_api_url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
                message_data = {
                    'chat_id': TELEGRAM_GROUP_ID,
                    'text': f"管理员发起 {amount}元 充值请求（来自Web端）"
                }
                requests.post(telegram_api_url, data=message_data)
        except Exception as e:
            logging.error(f"发送群组通知失败: {e}")

        # 返回包含二维码的页面
        return render_template('show_qr.html',
                               qr_file=filename.replace('wbe/static/', ''),
                               amount=amount,
                               subject=subject,
                               payment_url=payment_url[:200] + '...' if len(payment_url) > 200 else payment_url)

    except ValueError:
        return "请输入有效的金额", 400
    except Exception as e:
        logging.error(f"群组二维码生成失败: {e}")
        import traceback
        traceback.print_exc()
        return f"操作失败: {str(e)}", 500

# 添加调试路由
@app.route('/debug/config')
def debug_config():
    """调试配置信息"""
    try:
        from config import alipay_config
        config_info = {
            'app_id': alipay_config.app_id,
            'server_url': alipay_config.server_url,
            'sign_type': alipay_config.sign_type,
            'has_private_key': bool(alipay_config.app_private_key),
            'has_public_key': bool(alipay_config.alipay_public_key)
        }
        return f"<pre>{config_info}</pre>"
    except Exception as e:
        return f"配置检查失败: {str(e)}"


@app.route('/test-config')
def test_config():
    """测试配置信息"""
    try:
        from config import ALIPAY_NOTIFY_URL, ALIPAY_RETURN_URL
        config_info = {
            'notify_url': ALIPAY_NOTIFY_URL,
            'return_url': ALIPAY_RETURN_URL,
            'telegram_token': TELEGRAM_BOT_TOKEN[:10] + '...' if TELEGRAM_BOT_TOKEN else 'Not Set',
            'group_id': TELEGRAM_GROUP_ID
        }
        return f"<pre>{config_info}</pre>"
    except Exception as e:
        return f"配置检查失败: {str(e)}"


@app.route('/success')
def payment_success():
    """支付成功页面"""
    message = request.args.get('message', '支付成功！')
    return render_template('success.html', 
                         message=message,
                         customer_service_url=CUSTOMER_SERVICE_URL,
                         customer_service_phone=CUSTOMER_SERVICE_PHONE,
                         customer_service_email=CUSTOMER_SERVICE_EMAIL)


def send_payment_success_notification(order_id):
    """发送支付成功通知 - 完善版本"""
    try:
        # 获取订单信息
        order = get_order_by_id(order_id)
        if not order:
            logging.error(f"订单不存在，无法发送通知: {order_id}")
            return
        
        user_id, amount, status, chat_id, message_id, username = order[1], order[2], order[3], order[4], order[5], order[6]
        
        # 只处理已完成的订单
        if status != 'completed':
            logging.warning(f"订单状态不是已完成，跳过通知: {order_id}, 状态: {status}")
            return
        
        async def send_telegram_notification():
            try:
                bot = Bot(token=TELEGRAM_BOT_TOKEN)
                
                # 1. 删除原二维码消息（如果存在）
                if chat_id and message_id:
                    try:
                        await bot.delete_message(chat_id=int(chat_id), message_id=int(message_id))
                        logging.info(f"已删除二维码消息: chat_id={chat_id}, message_id={message_id}")
                    except Exception as e:
                        logging.warning(f"删除二维码消息失败: {e}")
                
                # 2. 发送支付成功消息给用户（包含返回菜单按钮）
                if chat_id:
                    success_keyboard = [
                        [InlineKeyboardButton("🔄 返回菜单", callback_data='back_to_menu')],
                        [InlineKeyboardButton("💰 继续充值", callback_data='continue_recharge')]
                    ]
                    success_markup = InlineKeyboardMarkup(success_keyboard)
                    
                    success_message = f"✅ 支付成功！\n\n💰 充值金额: {amount} RMB\n📝 订单号: {order_id}\n⏰ 完成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}\n\n感谢您的使用！"
                    
                    await bot.send_message(
                        chat_id=int(chat_id),
                        text=success_message,
                        reply_markup=success_markup
                    )
                    logging.info(f"已发送支付成功消息给用户: {chat_id}")
                
                # 3. 通知群组管理员
                if TELEGRAM_GROUP_ID:
                    admin_message = f"💰 充值成功通知\n\n👤 用户: @{username or 'Unknown'}\n💵 金额: {amount} RMB\n📝 订单号: {order_id}\n⏰ 完成时间: {time.strftime('%Y-%m-%d %H:%M:%S')}"
                    
                    await bot.send_message(
                        chat_id=int(TELEGRAM_GROUP_ID),
                        text=admin_message
                    )
                    logging.info(f"已发送充值成功通知到群组: {TELEGRAM_GROUP_ID}")
                    
            except Exception as e:
                logging.error(f"Telegram通知发送失败: {e}")
                import traceback
                traceback.print_exc()
        
        # 在新线程中运行异步通知
        def run_async_notification():
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                loop.run_until_complete(send_telegram_notification())
                loop.close()
            except Exception as e:
                logging.error(f"异步通知执行失败: {e}")
        
        thread = threading.Thread(target=run_async_notification)
        thread.daemon = True
        thread.start()
        
    except Exception as e:
        logging.error(f"发送支付成功通知失败: {e}")
        import traceback
        traceback.print_exc()


@app.route('/notify', methods=['POST'])
def alipay_notify():
    """支付宝异步通知接口 - 修复版本"""
    try:
        # 获取支付宝通知参数
        out_trade_no = request.form.get('out_trade_no')
        trade_status = request.form.get('trade_status')
        total_amount = request.form.get('total_amount')
        trade_no = request.form.get('trade_no')  # 支付宝交易号
        
        logging.info(f"收到支付通知: 订单号={out_trade_no}, 状态={trade_status}, 金额={total_amount}, 支付宝交易号={trade_no}")
        
        # 验证必要参数
        if not all([out_trade_no, trade_status, total_amount]):
            logging.error("支付通知参数不完整")
            return 'fail'
        
        # 验证订单是否存在
        order = get_order_by_id(out_trade_no)
        if not order:
            logging.error(f"订单不存在: {out_trade_no}")
            return 'fail'
        
        # 检查订单状态，避免重复处理
        current_status = order[3]  # status字段
        if current_status == 'completed':
            logging.warning(f"订单已完成，忽略重复通知: {out_trade_no}")
            return 'success'
        
        if current_status == 'cancelled':
            logging.warning(f"订单已取消，忽略通知: {out_trade_no}")
            return 'fail'
        
        # 验证金额是否匹配
        order_amount = float(order[2])  # amount字段
        notify_amount = float(total_amount)
        if abs(order_amount - notify_amount) > 0.01:  # 允许0.01的误差
            logging.error(f"订单金额不匹配: 订单={order_amount}, 通知={notify_amount}")
            return 'fail'
        
        # 验证交易状态
        if trade_status in ['TRADE_SUCCESS', 'TRADE_FINISHED']:
            # 更新订单状态为已完成
            update_order(out_trade_no, 'completed')
            
            # 发送支付成功通知
            send_payment_success_notification(out_trade_no)
            
            logging.info(f"订单 {out_trade_no} 支付成功处理完成")
            return 'success'
        elif trade_status == 'WAIT_BUYER_PAY':
            logging.info(f"订单 {out_trade_no} 等待买家付款")
            return 'success'
        elif trade_status == 'TRADE_CLOSED':
            # 交易关闭，更新订单状态
            update_order(out_trade_no, 'cancelled')
            logging.info(f"订单 {out_trade_no} 交易关闭")
            return 'success'
        else:
            logging.warning(f"未处理的交易状态: {trade_status}")
            return 'wait'
            
    except Exception as e:
        logging.error(f"支付通知处理失败: {e}")
        import traceback
        traceback.print_exc()
        return 'fail'


# ========== 主程序 ==========
if __name__ == '__main__':
    # 初始化数据库
    init_db()

    # 启动Flask网页
    app.run(host='0.0.0.0', port=5000, debug=True)


# 发起充值
# /recharge
# 选择金额，获取二维码

# 查看订单
# http://127.0.0.1:5000/orders
# 查看所有订单状态

# 模拟支付成功
# 点击订单列表中的"测试支付"链接
# 或直接访问：`http://127.0.0.1:5000/test-payment/订单ID`

# 验证结果
# 检查Telegram是否收到支付成功消息
# 确认二维码消息是否被删除
# 查看群组是否收到管理员通知

# 🔧 进阶方案：自动支付检测
# 如果您想要更自动化的方案，可以添加定时检查：

# 添加定时任务（可选）
import threading
import time

def auto_check_payments():
    """定时检查支付状态（仅用于测试）"""
    while True:
        try:
            # 获取超过5分钟的pending订单
            import sqlite3
            conn = sqlite3.connect('database.db')
            cursor = conn.cursor()
            cursor.execute("""
                SELECT id FROM orders 
                WHERE status = 'pending' 
                AND datetime(created_at, '+5 minutes') < datetime('now')
            """)
            old_orders = cursor.fetchall()
            conn.close()
            
            for order in old_orders:
                order_id = order[0]
                logging.info(f"自动处理超时订单: {order_id}")
                # 这里可以添加实际的支付状态查询逻辑
                # 暂时跳过自动处理
                
        except Exception as e:
            logging.error(f"自动检查支付失败: {e}")
        
        time.sleep(60)  # 每分钟检查一次

# 启动后台检查线程（可选）
# threading.Thread(target=auto_check_payments, daemon=True).start()


# 在文件末尾添加测试接口
@app.route('/test-payment-callback', methods=['GET', 'POST'])
def test_payment_callback():
    """测试支付回调接口"""
    try:
        # 从URL参数或表单数据获取订单ID
        order_id = request.args.get('order_id') or request.form.get('out_trade_no')
        
        if not order_id:
            return 'Missing order_id parameter', 400
        
        # 验证订单是否存在
        order = get_order_by_id(order_id)
        if not order:
            return f'Order {order_id} not found', 404
        
        # 检查订单状态
        if order[3] == 'completed':
            return f'Order {order_id} already completed', 200
        
        # 模拟支付成功
        logging.info(f"测试回调：处理订单 {order_id}")
        
        # 更新订单状态
        update_order(order_id, 'completed')
        
        # 发送支付成功通知
        send_payment_success_notification(order_id)
        
        return f'Order {order_id} payment success simulated', 200
        
    except Exception as e:
        logging.error(f"测试回调失败: {e}")
        return f'Error: {str(e)}', 500

@app.route('/orders')
def list_orders():
    """查看所有订单（用于测试）"""
    try:
        import sqlite3
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT 20")
        orders = cursor.fetchall()
        conn.close()
        
        html = "<h2>订单列表</h2><table border='1'>"
        html += "<tr><th>订单ID</th><th>用户ID</th><th>金额</th><th>状态</th><th>创建时间</th><th>操作</th></tr>"
        
        for order in orders:
            # 正确解包所有字段
            order_id, user_id, amount, status, chat_id, message_id, username, created_at, subject = order
            test_url = f"/test-payment-callback?order_id={order_id}"
            html += f"<tr><td>{order_id}</td><td>{user_id}</td><td>{amount}</td><td>{status}</td><td>{created_at}</td>"
            if status == 'pending':
                html += f"<td><a href='{test_url}' target='_blank'>测试支付</a></td>"
            else:
                html += f"<td>-</td>"
            html += "</tr>"
        
        html += "</table>"
        return html
        
    except Exception as e:
        return f"Error: {str(e)}"


@app.route('/clear_orders', methods=['POST'])
def clear_orders():
    """清除所有订单数据"""
    try:
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        
        # 获取清除前的订单数量
        c.execute("SELECT COUNT(*) FROM orders")
        count_before = c.fetchone()[0]
        
        # 清除所有订单
        c.execute("DELETE FROM orders")
        conn.commit()
        conn.close()
        
        logging.info(f"已清除 {count_before} 条订单记录")
        flash(f'成功清除 {count_before} 条订单记录', 'success')
        
    except Exception as e:
        logging.error(f"清除订单失败: {e}")
        flash(f'清除订单失败: {str(e)}', 'error')
    
    return redirect(url_for('index'))

@app.route('/clear_orders_confirm')
def clear_orders_confirm():
    """显示清除订单确认页面"""
    try:
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM orders")
        order_count = c.fetchone()[0]
        conn.close()
        
        return f"""
        <div style="text-align: center; padding: 50px; font-family: Arial, sans-serif;">
            <h2>确认清除订单数据</h2>
            <p>当前共有 <strong>{order_count}</strong> 条订单记录</p>
            <p style="color: red;"><strong>警告：此操作不可恢复！</strong></p>
            <form method="post" action="/clear_orders" style="margin: 20px;">
                <button type="submit" style="background-color: #dc3545; color: white; padding: 10px 20px; border: none; border-radius: 5px; font-size: 16px; cursor: pointer;">确认清除所有订单</button>
            </form>
            <a href="/" style="color: #007bff; text-decoration: none;">取消并返回</a>
        </div>
        """
    except Exception as e:
        return f"获取订单数量失败: {str(e)}", 500

# 在现有导入后添加
from bot_common import get_config, set_config, get_all_configs, update_env_file
import json

# 在现有路由后添加配置管理路由
@app.route('/config', methods=['GET'])
def config_page():
    """配置管理页面"""
    try:
        configs = get_all_configs()
        config_dict = {}
        for config in configs:
            key = config[1]  # config_key
            value = config[2] if config[2] else ''  # config_value
            is_sensitive = config[5]  # is_sensitive
            
            # 敏感信息脱敏显示
            if is_sensitive and value:
                if len(value) > 10:
                    display_value = value[:6] + '*' * (len(value) - 10) + value[-4:]
                else:
                    display_value = '*' * len(value)
            else:
                display_value = value
            
            config_dict[key] = {
                'value': value,
                'display_value': display_value,
                'description': config[4],  # description
                'is_sensitive': is_sensitive,
                'config_type': config[3]  # config_type
            }
        
        return render_template('config.html', configs=config_dict)
    except Exception as e:
        logging.error(f"配置页面加载失败: {e}")
        return f"配置页面加载失败: {str(e)}", 500

@app.route('/config/update', methods=['POST'])
def update_config():
    """更新配置"""
    try:
        # 获取表单数据
        config_updates = {}
        for key in request.form:
            if key.startswith('config_'):
                config_key = key[7:]  # 移除'config_'前缀
                config_value = request.form[key].strip()
                config_updates[config_key] = config_value
                
                # 更新数据库
                set_config(config_key, config_value)
        
        # 更新.env文件
        if update_env_file(config_updates):
            flash('配置更新成功！重启应用后生效。', 'success')
        else:
            flash('配置更新成功，但.env文件更新失败。', 'warning')
        
        return redirect(url_for('config_page'))
    except Exception as e:
        logging.error(f"配置更新失败: {e}")
        flash(f'配置更新失败: {str(e)}', 'error')
        return redirect(url_for('config_page'))

@app.route('/config/test', methods=['POST'])
def test_config_api():
    """测试配置"""
    try:
        test_type = request.form.get('test_type')
        result = {'success': False, 'message': ''}
        
        if test_type == 'alipay':
            # 测试支付宝配置
            try:
                from config import alipay_config
                if alipay_config.app_id and alipay_config.app_private_key:
                    result['success'] = True
                    result['message'] = '支付宝配置验证成功'
                else:
                    result['message'] = '支付宝配置不完整'
            except Exception as e:
                result['message'] = f'支付宝配置测试失败: {str(e)}'
        
        elif test_type == 'telegram':
            # 测试Telegram配置
            try:
                if TELEGRAM_BOT_TOKEN:
                    import requests
                    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/getMe"
                    response = requests.get(url, timeout=10)
                    if response.status_code == 200:
                        result['success'] = True
                        result['message'] = 'Telegram Bot配置验证成功'
                    else:
                        result['message'] = 'Telegram Bot Token无效'
                else:
                    result['message'] = 'Telegram Bot Token未配置'
            except Exception as e:
                result['message'] = f'Telegram配置测试失败: {str(e)}'
        
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'message': f'测试失败: {str(e)}'})

@app.route('/config/backup', methods=['GET'])
def backup_config():
    """备份配置"""
    try:
        configs = get_all_configs()
        backup_data = {}
        for config in configs:
            backup_data[config[1]] = config[2]  # key: value
        
        from flask import Response
        import json
        from datetime import datetime
        
        backup_json = json.dumps(backup_data, indent=2, ensure_ascii=False)
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        return Response(
            backup_json,
            mimetype='application/json',
            headers={'Content-Disposition': f'attachment; filename=config_backup_{timestamp}.json'}
        )
    except Exception as e:
        flash(f'配置备份失败: {str(e)}', 'error')
        return redirect(url_for('config_page'))

@app.route('/config/restore', methods=['POST'])
def restore_config():
    """恢复配置"""
    try:
        if 'backup_file' not in request.files:
            flash('请选择备份文件', 'error')
            return redirect(url_for('config_page'))
        
        file = request.files['backup_file']
        if file.filename == '':
            flash('请选择备份文件', 'error')
            return redirect(url_for('config_page'))
        
        if file and file.filename.endswith('.json'):
            try:
                backup_data = json.loads(file.read().decode('utf-8'))
                
                # 恢复配置
                for key, value in backup_data.items():
                    set_config(key, value)
                
                # 更新.env文件
                if update_env_file(backup_data):
                    flash('配置恢复成功！重启应用后生效。', 'success')
                else:
                    flash('配置恢复成功，但.env文件更新失败。', 'warning')
                    
            except json.JSONDecodeError:
                flash('备份文件格式错误', 'error')
            except Exception as e:
                flash(f'配置恢复失败: {str(e)}', 'error')
        else:
            flash('请选择有效的JSON备份文件', 'error')
        
        return redirect(url_for('config_page'))
    except Exception as e:
        flash(f'配置恢复失败: {str(e)}', 'error')
        return redirect(url_for('config_page'))