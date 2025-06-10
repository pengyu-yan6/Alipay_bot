from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_file, flash, make_response
from werkzeug.utils import secure_filename
import os
import sys
import logging
import threading
import time
import asyncio
import sqlite3  # 添加sqlite3导入
from datetime import datetime, timedelta
from functools import wraps
import random
import string
import io
import base64
from PIL import Image, ImageDraw, ImageFont

# 添加Telegram相关导入
# 添加Telegram相关导入
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_GROUP_ID
# 添加项目根目录到 Python 路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

app = Flask(__name__, template_folder='wbe/templates', static_folder='wbe/static')
app.secret_key = 'your-secret-key-here'  # 在生产环境中应该使用更安全的密钥

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 验证码存储（在生产环境中应该使用Redis等缓存系统）
captcha_store = {}

# 登录装饰器
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session or not session['logged_in']:
            return redirect(url_for('login'))
        
        # 检查会话是否过期
        if 'login_time' in session:
            from config import SESSION_TIMEOUT
            login_time = datetime.fromisoformat(session['login_time'])
            if datetime.now() - login_time > timedelta(seconds=SESSION_TIMEOUT):
                session.clear()
                flash('会话已过期，请重新登录', 'warning')
                return redirect(url_for('login'))
        
        return f(*args, **kwargs)
    return decorated_function

# 生成验证码
def generate_captcha():
    """生成验证码图片和文本"""
    from config import CAPTCHA_LENGTH
    
    # 生成随机验证码文本
    captcha_text = ''.join(random.choices(string.ascii_uppercase + string.digits, k=CAPTCHA_LENGTH))
    
    # 创建图片
    width, height = 120, 40
    image = Image.new('RGB', (width, height), color='white')
    draw = ImageDraw.Draw(image)
    
    # 尝试使用系统字体，如果失败则使用默认字体
    try:
        font = ImageFont.truetype('arial.ttf', 20)
    except:
        try:
            font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 20)
        except:
            font = ImageFont.load_default()
    
    # 绘制验证码文本
    text_width = draw.textlength(captcha_text, font=font)
    text_height = 20
    x = (width - text_width) // 2
    y = (height - text_height) // 2
    
    # 添加一些随机颜色
    colors = ['#FF6B6B', '#4ECDC4', '#45B7D1', '#96CEB4', '#FFEAA7']
    text_color = random.choice(colors)
    draw.text((x, y), captcha_text, fill=text_color, font=font)
    
    # 添加一些干扰线
    for _ in range(3):
        x1, y1 = random.randint(0, width), random.randint(0, height)
        x2, y2 = random.randint(0, width), random.randint(0, height)
        draw.line([(x1, y1), (x2, y2)], fill=random.choice(colors), width=1)
    
    # 转换为base64
    buffer = io.BytesIO()
    image.save(buffer, format='PNG')
    buffer.seek(0)
    image_base64 = base64.b64encode(buffer.getvalue()).decode()
    
    return captcha_text, f"data:image/png;base64,{image_base64}"

from config import ADMIN_PATH

@app.route(ADMIN_PATH)
def login():
    """登录页面"""
    if 'logged_in' in session and session['logged_in']:
        return redirect(url_for('index'))
    
    # 生成验证码
    captcha_text, captcha_image = generate_captcha()
    captcha_id = ''.join(random.choices(string.ascii_letters + string.digits, k=16))
    
    # 存储验证码（设置过期时间）
    from config import CAPTCHA_TIMEOUT
    captcha_store[captcha_id] = {
        'text': captcha_text,
        'created_at': datetime.now(),
        'expires_at': datetime.now() + timedelta(seconds=CAPTCHA_TIMEOUT)
    }
    
    return render_template('login.html', captcha_image=captcha_image, captcha_id=captcha_id)

@app.route(ADMIN_PATH, methods=['POST'])
def login_process():
    """处理登录请求"""
    username = request.form.get('username')
    password = request.form.get('password')
    captcha = request.form.get('captcha')
    captcha_id = request.form.get('captcha_id')
    
    # 验证验证码
    if not captcha_id or captcha_id not in captcha_store:
        flash('验证码已过期，请重新获取', 'error')
        return redirect(url_for('login'))
    
    captcha_data = captcha_store[captcha_id]
    if datetime.now() > captcha_data['expires_at']:
        del captcha_store[captcha_id]
        flash('验证码已过期，请重新获取', 'error')
        return redirect(url_for('login'))
    
    if captcha.upper() != captcha_data['text'].upper():
        flash('验证码错误', 'error')
        return redirect(url_for('login'))
    
    # 删除已使用的验证码
    del captcha_store[captcha_id]
    
    # 验证用户名和密码
    from config import ADMIN_USERNAME, ADMIN_PASSWORD
    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        session['logged_in'] = True
        session['username'] = username
        session['login_time'] = datetime.now().isoformat()
        flash('登录成功', 'success')
        return redirect(url_for('index'))
    else:
        flash('用户名或密码错误', 'error')
        return redirect(url_for('login'))

@app.route('/refresh_captcha')
def refresh_captcha():
    """刷新验证码"""
    captcha_text, captcha_image = generate_captcha()
    captcha_id = ''.join(random.choices(string.ascii_letters + string.digits, k=16))
    
    # 存储验证码
    from config import CAPTCHA_TIMEOUT
    captcha_store[captcha_id] = {
        'text': captcha_text,
        'created_at': datetime.now(),
        'expires_at': datetime.now() + timedelta(seconds=CAPTCHA_TIMEOUT)
    }
    
    return jsonify({
        'captcha_image': captcha_image,
        'captcha_id': captcha_id
    })

@app.route('/logout')
def logout():
    """登出"""
    session.clear()
    flash('已成功登出', 'info')
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    """主页 - 显示订单和商品管理页面"""
    try:
        from bot_common import get_products, get_orders
        
        # 获取活跃标签页参数
        active_tab = request.args.get('active_tab', 'products')
        
        # 获取分页参数
        page = request.args.get('page', 1, type=int)
        per_page = 24  # 每页显示8个商品
        
        # 获取所有商品
        all_products = get_products()
        total_products = len(all_products)
        
        # 计算分页
        total_pages = (total_products + per_page - 1) // per_page
        start_idx = (page - 1) * per_page
        end_idx = start_idx + per_page
        products = all_products[start_idx:end_idx]
        
        # 生成页码列表
        page_numbers = list(range(1, total_pages + 1))
        
        orders = get_orders()
        
        # 计算统计信息
        total_orders = len(orders)
        total_amount = sum(float(order[2]) for order in orders if order[3] == 'paid')
        pending_orders = len([order for order in orders if order[3] == 'pending'])
        
        return render_template('index.html', 
                             products=products,
                             all_products=all_products,  # 用于商品管理页面
                             orders=orders,
                             total_orders=total_orders,
                             total_amount=total_amount,
                             pending_orders=pending_orders,
                             # 分页相关
                             current_page=page,
                             total_pages=total_pages,
                             page_numbers=page_numbers,
                             has_prev=page > 1,
                             has_next=page < total_pages,
                             prev_page=page - 1 if page > 1 else None,
                             next_page=page + 1 if page < total_pages else None,
                             # 活跃标签页
                             active_tab=active_tab)
    except Exception as e:
        logger.error(f"Error in index route: {e}")
        return render_template('index.html', products=[], orders=[], active_tab='products')

@app.route('/products')
@login_required
def products_page():
    """商品页面 - 重定向到主页的商品管理标签"""
    return redirect(url_for('index') + '#products')

# 商品管理路由
@app.route('/add_product', methods=['POST'])
@login_required
def add_product_route():
    """添加商品"""
    try:
        from bot_common import add_product
        
        name = request.form.get('name')
        description = request.form.get('description')
        price = float(request.form.get('price'))
        category = request.form.get('category', '默认分类')
        
        if not name or not description or price <= 0:
            flash('请填写完整的商品信息', 'error')
            return redirect(url_for('index', active_tab='manage'))
        
        add_product(name, description, price, category)
        flash('商品添加成功', 'success')
        
    except Exception as e:
        logger.error(f"Error adding product: {e}")
        flash(f'添加商品失败: {str(e)}', 'error')
    
    # 重定向到商品管理标签页
    return redirect(url_for('index', active_tab='manage'))

@app.route('/update_product/<int:product_id>', methods=['POST'])
@login_required
def update_product_route(product_id):
    """更新商品"""
    try:
        from bot_common import update_product
        
        name = request.form.get('name')
        description = request.form.get('description')
        price = float(request.form.get('price'))
        category = request.form.get('category', '默认分类')
        
        if not name or not description or price <= 0:
            flash('请填写完整的商品信息', 'error')
            return redirect(url_for('index', active_tab='manage'))  # 修改这里
        
        update_product(product_id, name, description, price, category)
        flash('商品更新成功', 'success')
        
    except Exception as e:
        logger.error(f"Error updating product: {e}")
        flash(f'更新商品失败: {str(e)}', 'error')
    
    return redirect(url_for('index', active_tab='manage'))  # 修改这里

@app.route('/delete_product/<int:product_id>', methods=['POST'])
@login_required
def delete_product_route(product_id):
    """删除商品"""
    try:
        from bot_common import delete_product
        delete_product(product_id)
        flash('商品删除成功', 'success')
    except Exception as e:
        logger.error(f"Error deleting product: {e}")
        flash(f'删除商品失败: {str(e)}', 'error')
    
    return redirect(url_for('index', active_tab='manage'))  # 修改这里

@app.route('/buy_product/<int:product_id>', methods=['POST'])
@login_required
def buy_product_route(product_id):
    """购买商品"""
    try:
        from bot_common import get_product_by_id, create_order, generate_alipay_url, generate_qr_code
        
        # 获取商品信息
        product = get_product_by_id(product_id)
        if not product:
            flash('商品不存在', 'error')
            return redirect(url_for('index'))
        
        # 获取用户输入的数量
        quantity = int(request.form.get('quantity', 1))
        if quantity <= 0:
            flash('购买数量必须大于0', 'error')
            return redirect(url_for('index'))
        
        # 计算总金额
        total_amount = product[3] * quantity  # product[3] 是价格
        
        # 创建订单
        user_id = request.form.get('user_id', 'web_user')
        subject = f"{product[1]} x{quantity}"  # product[1] 是商品名称
        
        order_id = create_order(
            user_id=user_id,
            amount=total_amount,
            subject=subject
        )
        
        if not order_id:
            flash('创建订单失败', 'error')
            return redirect(url_for('index'))
        
        # 生成支付宝支付链接
        pay_url = generate_alipay_url(order_id, total_amount, subject)
        
        if not pay_url:
            flash('生成支付链接失败', 'error')
            return redirect(url_for('index'))
        
        # 生成二维码
        qr_filename = generate_qr_code(pay_url)
        
        if not qr_filename:
            flash('生成二维码失败', 'error')
            return redirect(url_for('index'))
        
        # 返回支付页面
        return render_template('show_qr.html', 
                             qr_filename=qr_filename, 
                             order_id=order_id, 
                             amount=total_amount,
                             subject=subject,
                             pay_url=pay_url)
        
    except Exception as e:
        logger.error(f"Error in buy_product_route: {e}")
        flash(f'购买失败: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/send_qr', methods=['POST'])
@login_required
def send_qr():
    """发送二维码到Telegram"""
    try:
        order_id = request.form.get('order_id')
        qr_filename = request.form.get('qr_filename')
        
        if not order_id or not qr_filename:
            return jsonify({'success': False, 'message': '缺少必要参数'})
        
        # 这里可以添加发送到Telegram的逻辑
        # 目前只是返回成功响应
        
        return jsonify({
            'success': True, 
            'message': '二维码已发送到Telegram',
            'order_id': order_id
        })
        
    except Exception as e:
        logger.error(f"Error sending QR to Telegram: {e}")
        return jsonify({
            'success': False, 
            'message': f'发送失败: {str(e)}'
        })

# 调试和测试路由
@app.route('/debug/config')
@login_required
def debug_config():
    """调试配置信息"""
    try:
        from config import (
            ALIPAY_APP_ID, ALIPAY_GATEWAY, ALIPAY_RETURN_URL, ALIPAY_NOTIFY_URL,
            ORDER_TIMEOUT_MINUTES, QR_TIMEOUT_MINUTES
        )
        
        config_info = {
            'ALIPAY_APP_ID': ALIPAY_APP_ID[:10] + '...' if ALIPAY_APP_ID else 'Not set',
            'ALIPAY_GATEWAY': ALIPAY_GATEWAY,
            'ALIPAY_RETURN_URL': ALIPAY_RETURN_URL,
            'ALIPAY_NOTIFY_URL': ALIPAY_NOTIFY_URL,
            'ORDER_TIMEOUT_MINUTES': ORDER_TIMEOUT_MINUTES,
            'QR_TIMEOUT_MINUTES': QR_TIMEOUT_MINUTES
        }
        
        return jsonify(config_info)
    except Exception as e:
        return jsonify({'error': str(e)})

@app.route('/test-config')
@login_required
def test_config():
    """测试配置"""
    try:
        from config import validate_alipay_config
        
        is_valid, message = validate_alipay_config()
        
        return jsonify({
            'valid': is_valid,
            'message': message
        })
    except Exception as e:
        return jsonify({
            'valid': False,
            'message': f'配置测试失败: {str(e)}'
        })

@app.route('/success')
def payment_success():
    """支付成功页面"""
    order_id = request.args.get('order_id')
    status = request.args.get('status', 'pending')
    message = request.args.get('message', '')
    
    return render_template('success.html', 
                         order_id=order_id, 
                         status=status, 
                         message=message)

# 支付成功通知处理
def send_payment_success_notification(order_id):
    """发送支付成功通知"""
    try:
        # 这里可以添加发送通知的逻辑
        logger.info(f"Payment success notification sent for order: {order_id}")
        
        # 启动异步任务发送Telegram通知
        thread = threading.Thread(target=run_async_notification, args=(order_id,))
        thread.daemon = True
        thread.start()
        
    except Exception as e:
        logger.error(f"Error sending payment notification: {e}")

# 修改函数签名和实现
async def send_telegram_notification(order_id):
    """发送Telegram通知并删除二维码消息（异步）- 增强版"""
    try:
        # 创建Bot实例
        bot = Bot(token=TELEGRAM_BOT_TOKEN)
        
        # 从数据库获取订单信息
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("SELECT chat_id, message_id, username, amount, subject FROM orders WHERE id = ?", (order_id,))
        order = c.fetchone()
        
        if order and order[0]:  # 确保有chat_id
            chat_id, message_id, username, amount, subject = order
            
            # 删除二维码消息（如果存在）
            if message_id:
                try:
                    await bot.delete_message(chat_id=int(chat_id), message_id=int(message_id))
                    logger.info(f"已删除订单 {order_id} 的二维码消息")
                    
                    # 清除数据库中的message_id
                    c.execute("UPDATE orders SET message_id = NULL WHERE id = ?", (order_id,))
                    
                except Exception as e:
                    logger.warning(f"删除二维码消息失败: {e}")
            
            # 发送支付成功通知
            success_message = f"✅ 支付成功！\n💰 金额：{amount}元\n📝 商品：{subject}\n🆔 订单号：{order_id}\n\n感谢您的购买！"
            
            try:
                keyboard = [[InlineKeyboardButton("🔙 返回菜单", callback_data='back_to_menu')]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await bot.send_message(
                    chat_id=int(chat_id),
                    text=success_message,
                    reply_markup=reply_markup
                )
                logger.info(f"支付成功通知已发送给用户 {chat_id}")
                
            except Exception as e:
                logger.error(f"发送支付成功通知失败: {e}")
                # 即使发送失败，也尝试发送简单文本消息
                try:
                    await bot.send_message(
                        chat_id=int(chat_id),
                        text=success_message
                    )
                    logger.info(f"简化版支付成功通知已发送给用户 {chat_id}")
                except Exception as e2:
                    logger.error(f"发送简化版通知也失败: {e2}")
        else:
            logger.warning(f"订单 {order_id} 缺少chat_id信息，无法发送通知")
            
        conn.commit()
        conn.close()
        
    except Exception as e:
        logger.error(f"Telegram通知处理异常: {e}")
        import traceback
        logger.error(traceback.format_exc())

def run_async_notification(order_id):
    """运行异步通知任务"""
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop.run_until_complete(send_telegram_notification(order_id))  # 传递order_id参数
        loop.close()
    except Exception as e:
        logger.error(f"Error running async notification: {e}")

# 支付宝回调处理
@app.route('/alipay/notify', methods=['POST'])
def alipay_notify():
    """支付宝异步通知处理 - 修复版本"""
    # 添加详细的请求日志
    logger.info("=== 收到支付宝异步通知请求 ===")
    logger.info(f"请求方法: {request.method}")
    logger.info(f"请求来源IP: {request.remote_addr}")
    logger.info(f"User-Agent: {request.headers.get('User-Agent', 'Unknown')}")
    logger.info(f"Content-Type: {request.headers.get('Content-Type', 'Unknown')}")
    logger.info(f"请求数据: {request.form.to_dict()}")
    
    try:
        from bot_common import update_order, get_order_by_id
        from alipay import AliPay
        import os
        
        # 获取支付宝回调数据
        data = request.form.to_dict()
        logger.info(f"Received Alipay notification for order: {data.get('out_trade_no')}")
        
        # 基本参数验证
        required_fields = ['out_trade_no', 'trade_status', 'total_amount', 'trade_no']
        for field in required_fields:
            if not data.get(field):
                logger.error(f"Missing required field: {field}")
                return 'fail'
        
        out_trade_no = data.get('out_trade_no')
        trade_status = data.get('trade_status')
        total_amount = float(data.get('total_amount'))
        
        # 检查订单是否存在且状态正确
        order = get_order_by_id(out_trade_no)
        if not order:
            logger.error(f"Order {out_trade_no} not found")
            return 'fail'
            
        # 修复：正确的字段索引
        # order结构: [id, user_id, amount, status, chat_id, message_id, username, created_at, subject]
        order_status = order[3]  # status字段是索引3
        order_amount = float(order[2])  # amount字段是索引2
        
        # 防止重复处理已支付订单
        if order_status == 'paid':
            logger.info(f"Order {out_trade_no} already paid, ignoring")
            return 'success'
        
        # 验证订单金额
        if abs(total_amount - order_amount) > 0.01:  # 允许1分钱误差
            logger.error(f"Amount mismatch for order {out_trade_no}: expected {order_amount}, got {total_amount}")
            return 'fail'
        
        # 初始化支付宝客户端
        from config import alipay_config
        alipay = AliPay(
            appid=alipay_config.app_id,
            app_notify_url=None,
            app_private_key_string=alipay_config.app_private_key,
            alipay_public_key_string=alipay_config.alipay_public_key,
            sign_type="RSA2",
            debug=False
        )
        
        # 验证签名 - 关键安全步骤
        sign = data.pop('sign', None)
        if not sign:
            logger.error("Missing signature in notification")
            return 'fail'
            
        if not alipay.verify(data, sign):
            logger.error(f"Invalid signature for order {out_trade_no}")
            return 'fail'
        
        # 只处理成功的交易状态
        if trade_status in ['TRADE_SUCCESS', 'TRADE_FINISHED']:
            try:
                # 使用事务确保数据一致性
                update_order(out_trade_no, 'paid')
                logger.info(f"Order {out_trade_no} marked as paid successfully")
                
                # 发送支付成功通知
                send_payment_success_notification(out_trade_no)
                
                return 'success'
            except Exception as e:
                logger.error(f"Error updating order {out_trade_no}: {str(e)}")
                return 'fail'
        else:
            logger.info(f"Unhandled trade status {trade_status} for order {out_trade_no}")
            return 'success'
            
    except Exception as e:
        # 不要在日志中暴露敏感信息
        logger.error(f"Error processing Alipay notification: {type(e).__name__}")
        return 'fail'

# 自动检查支付状态
def auto_check_payments():
    """自动检查支付状态"""
    try:
        from bot_common import get_orders, update_order
        
        # 获取所有待支付订单
        orders = get_orders()
        pending_orders = [order for order in orders if order[3] == 'pending']
        
        for order in pending_orders:
            order_id = order[0]
            created_time = datetime.fromisoformat(order[7])
            
            # 检查订单是否超时（这里设置为30分钟）
            if datetime.now() - created_time > timedelta(minutes=30):
                update_order(order_id, 'expired')
                logger.info(f"Order {order_id} marked as expired")
        
    except Exception as e:
        logger.error(f"Error in auto_check_payments: {e}")

# 测试支付回调
@app.route('/test-payment-callback', methods=['GET', 'POST'])
@login_required
def test_payment_callback():
    """测试支付回调"""
    if request.method == 'GET':
        return '''
        <form method="POST">
            <input type="text" name="out_trade_no" placeholder="订单号" required><br>
            <input type="text" name="trade_no" placeholder="支付宝交易号" required><br>
            <input type="text" name="total_amount" placeholder="金额" required><br>
            <select name="trade_status">
                <option value="TRADE_SUCCESS">TRADE_SUCCESS</option>
                <option value="TRADE_FINISHED">TRADE_FINISHED</option>
                <option value="TRADE_CLOSED">TRADE_CLOSED</option>
            </select><br>
            <button type="submit">发送测试回调</button>
        </form>
        '''
    else:
        # 模拟支付宝回调
        return alipay_notify()

# 订单管理路由
@app.route('/orders')
@login_required
def list_orders():
    """订单列表页面"""
    try:
        from bot_common import get_orders
        orders = get_orders()
        
        # 按创建时间倒序排列
        orders.sort(key=lambda x: x[5], reverse=True)
        
        # 计算统计信息
        total_orders = len(orders)
        paid_orders = len([order for order in orders if order[3] == 'paid'])
        pending_orders = len([order for order in orders if order[3] == 'pending'])
        expired_orders = len([order for order in orders if order[3] == 'expired'])
        
        total_amount = sum(float(order[2]) for order in orders if order[3] == 'paid')
        
        stats = {
            'total_orders': total_orders,
            'paid_orders': paid_orders,
            'pending_orders': pending_orders,
            'expired_orders': expired_orders,
            'total_amount': total_amount
        }
        
        return render_template('index.html', orders=orders, stats=stats, active_tab='orders')
        
    except Exception as e:
        logger.error(f"Error listing orders: {e}")
        flash(f'获取订单列表失败: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/clear_orders', methods=['POST'])
@login_required
def clear_orders():
    """清空订单（需要确认）"""
    # 重定向到确认页面
    return redirect(url_for('clear_orders_confirm'))

@app.route('/clear_orders_confirm')
@login_required
def clear_orders_confirm():
    """确认清空订单页面"""
    return '''
    <div style="text-align: center; margin-top: 100px; font-family: Arial;">
        <h2>确认清空所有订单？</h2>
        <p style="color: red;">此操作不可恢复！</p>
        <form method="POST" action="/clear_orders_execute" style="margin: 20px;">
            <button type="submit" style="background: red; color: white; padding: 10px 20px; border: none; margin: 10px;">确认清空</button>
            <a href="/" style="background: gray; color: white; padding: 10px 20px; text-decoration: none; margin: 10px;">取消</a>
        </form>
    </div>
    '''

# 配置管理路由
@app.route('/config', methods=['GET'])
@login_required
def config_page():
    """配置页面"""
    try:
        from bot_common import get_all_configs
        configs = get_all_configs()
        return render_template('config.html', configs=configs)
    except Exception as e:
        logger.error(f"Error loading config page: {e}")
        flash(f'加载配置页面失败: {str(e)}', 'error')
        return redirect(url_for('index'))

@app.route('/config/update', methods=['POST'])
@login_required
def update_config():
    """更新配置"""
    try:
        from bot_common import set_config, update_env_file
        
        # 获取表单数据
        configs = {}
        for key in request.form:
            if key.startswith('config_'):
                config_key = key[7:]  # 移除 'config_' 前缀
                configs[config_key] = request.form[key]
        
        # 更新配置
        for key, value in configs.items():
            set_config(key, value)
        
        # 更新 .env 文件
        update_env_file(configs)
        
        flash('配置更新成功', 'success')
        
    except Exception as e:
        logger.error(f"Error updating config: {e}")
        flash(f'配置更新失败: {str(e)}', 'error')
    
    return redirect(url_for('config_page'))

@app.route('/config/test', methods=['POST'])
@login_required
def test_config_api():
    """测试配置API"""
    try:
        test_type = request.form.get('test_type', 'alipay')
        
        if test_type == 'alipay':
            from config import validate_alipay_config
            is_valid, message = validate_alipay_config()
            return jsonify({'success': is_valid, 'message': message})
                
        elif test_type == 'telegram':
            from config import validate_telegram_config
            is_valid, message = validate_telegram_config()
            return jsonify({'success': is_valid, 'message': message})
            
        else:
            return jsonify({'success': False, 'message': f'不支持的测试类型: {test_type}'})
            
    except Exception as e:
        logger.error(f"Error testing config: {e}")
        return jsonify({'success': False, 'message': f'配置测试失败: {str(e)}'})

@app.route('/config/backup', methods=['GET'])
@login_required
def backup_config():
    """备份配置"""
    try:
        from bot_common import get_all_configs
        import json
        from datetime import datetime
        
        configs = get_all_configs()
        
        # 创建备份数据
        backup_data = {
            'timestamp': datetime.now().isoformat(),
            'configs': {config[0]: config[1] for config in configs}
        }
        
        # 生成文件名
        filename = f"config_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        # 创建响应
        response = make_response(json.dumps(backup_data, indent=2, ensure_ascii=False))
        response.headers['Content-Type'] = 'application/json; charset=utf-8'
        response.headers['Content-Disposition'] = f'attachment; filename={filename}'
        
        return response
        
    except Exception as e:
        logger.error(f"Error backing up config: {e}")
        flash(f'配置备份失败: {str(e)}', 'error')
        return redirect(url_for('config_page'))

@app.route('/config/restore', methods=['POST'])
@login_required
def restore_config():
    """恢复配置"""
    try:
        from bot_common import set_config, update_env_file
        import json
        
        # 检查是否有上传的文件
        if 'backup_file' not in request.files:
            flash('请选择备份文件', 'error')
            return redirect(url_for('config_page'))
        
        file = request.files['backup_file']
        if file.filename == '':
            flash('请选择备份文件', 'error')
            return redirect(url_for('config_page'))
        
        # 读取并解析备份文件
        backup_data = json.loads(file.read().decode('utf-8'))
        configs = backup_data.get('configs', {})
        
        # 恢复配置
        for key, value in configs.items():
            set_config(key, value)
        
        # 更新 .env 文件
        update_env_file(configs)
        
        flash(f'配置恢复成功，共恢复 {len(configs)} 项配置', 'success')
        return redirect(url_for('config_page'))
        
    except Exception as e:
        flash(f'配置恢复失败: {str(e)}', 'error')
        return redirect(url_for('config_page'))

# 支付宝同步返回处理
@app.route('/clientarea')
def alipay_return():
    """处理支付宝同步返回"""
    try:
        from alipay import AliPay
        import os
        
        # 获取返回参数
        data = request.args.to_dict()
        logger.info(f"收到支付宝同步返回: {data}")
        
        out_trade_no = data.get('out_trade_no')
        if not out_trade_no:
            return redirect('/success?status=error&message=订单号缺失')
        
        # 初始化支付宝客户端进行验签
        alipay = AliPay(
            appid=os.getenv('ALIPAY_APP_ID'),
            app_notify_url=None,
            app_private_key_string=os.getenv('ALIPAY_PRIVATE_KEY'),
            alipay_public_key_string=os.getenv('ALIPAY_PUBLIC_KEY'),
            sign_type="RSA2",
            debug=False
        )
        
        # 验证签名
        sign = data.pop('sign', None)
        if sign and alipay.verify(data, sign):
            # 签名验证成功，主动查询支付状态
            payment_status = check_and_update_payment_status(out_trade_no)
            return redirect(f'/success?order_id={out_trade_no}&status={payment_status}')
        else:
            logger.warning(f"同步返回签名验证失败: {out_trade_no}")
            return redirect(f'/success?order_id={out_trade_no}&status=pending')
            
    except Exception as e:
        logger.error(f"处理同步返回时出错: {e}")
        return redirect('/success?status=error&message=处理失败')

# 主动查询支付状态
def check_and_update_payment_status(order_id):
    """主动查询支付宝接口检查支付状态"""
    try:
        from alipay import AliPay
        from bot_common import get_order_by_id, update_order
        import os
        
        # 获取订单信息
        order = get_order_by_id(order_id)
        if not order:
            logger.error(f"订单 {order_id} 不存在")
            return 'not_found'
        
        # 如果订单已经是已支付状态，直接返回
        if order[3] == 'paid':
            return 'paid'
        
        # 初始化支付宝客户端
        alipay = AliPay(
            appid=os.getenv('ALIPAY_APP_ID'),
            app_notify_url=None,
            app_private_key_string=os.getenv('ALIPAY_PRIVATE_KEY'),
            alipay_public_key_string=os.getenv('ALIPAY_PUBLIC_KEY'),
            sign_type="RSA2",
            debug=False
        )
        
        # 调用支付宝查询接口
        result = alipay.api_alipay_trade_query(out_trade_no=order_id)
        logger.info(f"支付宝查询结果: {result}")
        
        if result.get('code') == '10000':  # 查询成功
            trade_status = result.get('trade_status')
            
            if trade_status in ['TRADE_SUCCESS', 'TRADE_FINISHED']:
                # 支付成功，更新订单状态
                update_order(order_id, 'paid')
                logger.info(f"订单 {order_id} 支付状态更新为已支付")
                
                # 发送支付成功通知
                send_payment_success_notification(order_id)
                
                return 'paid'
            elif trade_status in ['WAIT_BUYER_PAY']:
                return 'pending'
            elif trade_status in ['TRADE_CLOSED']:
                update_order(order_id, 'cancelled')
                return 'cancelled'
            else:
                logger.warning(f"未知的交易状态: {trade_status}")
                return 'unknown'
        else:
            logger.error(f"查询支付状态失败: {result}")
            return 'query_failed'
            
    except Exception as e:
        logger.error(f"查询支付状态时出错: {e}")
        return 'error'

# API接口：检查支付状态
@app.route('/api/check-payment-status', methods=['POST'])
def api_check_payment_status():
    """API接口：检查支付状态"""
    try:
        data = request.get_json()
        order_id = data.get('order_id')
        
        if not order_id:
            return jsonify({'success': False, 'message': '订单号不能为空'})
        
        status = check_and_update_payment_status(order_id)
        
        return jsonify({
            'success': True,
            'status': status,
            'message': {
                'paid': '支付成功',
                'pending': '等待支付',
                'cancelled': '订单已取消',
                'not_found': '订单不存在',
                'query_failed': '查询失败',
                'error': '系统错误',
                'unknown': '未知状态'
            }.get(status, '未知状态')
        })
        
    except Exception as e:
        logger.error(f"API检查支付状态时出错: {e}")
        return jsonify({'success': False, 'message': '系统错误'})

@app.route('/clear_orders_execute', methods=['POST'])
@login_required
def clear_orders_execute():
    """执行清空订单操作"""
    try:
        from bot_common import clear_all_orders
        clear_all_orders()
        flash('所有订单已成功清空', 'success')
        logger.info("All orders cleared successfully")
    except Exception as e:
        logger.error(f"Error clearing orders: {e}")
        flash(f'清空订单失败: {str(e)}', 'error')
    
    return redirect(url_for('index'))

@app.route('/api/orders/status', methods=['GET'])
@login_required
def check_orders_status():
    """检查订单状态是否有更新"""
    try:
        from bot_common import get_orders
        
        # 获取所有待支付订单
        orders = get_orders()
        pending_orders = [order for order in orders if order[3] == 'pending']
        
        updated = False
        
        # 检查每个待支付订单的状态
        for order in pending_orders:
            order_id = order[0]
            # 主动查询支付状态
            status = check_and_update_payment_status(order_id)
            if status == 'paid':
                updated = True
        
        return jsonify({
            'success': True,
            'updated': updated,
            'pending_count': len(pending_orders)
        })
        
    except Exception as e:
        logger.error(f"检查订单状态时出错: {e}")
        return jsonify({'success': False, 'message': '系统错误'})

if __name__ == '__main__':
    # 初始化数据库
    try:
        from bot_common import init_db
        init_db()
        logger.info("Database initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
    
    # 启动Flask应用
    app.run(host='0.0.0.0', port=5000, debug=True)
