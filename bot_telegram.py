#!/usr/bin/env python
# -*- coding: utf-8 -*-
import asyncio
import logging
import traceback
import re
from bot_common import init_db, create_order, generate_alipay_url, generate_qr_code, get_order_by_id, update_order
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_GROUP_ID
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackContext, CallbackQueryHandler, MessageHandler, filters
import sqlite3

# 配置日志
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# 用户状态管理
user_states = {}

# 状态常量
STATE_WAITING_AMOUNT = "waiting_amount"
STATE_WAITING_SUBJECT = "waiting_subject"

# ========== 命令处理函数 ==========
async def start(update: Update, context: CallbackContext):
    """处理/start命令"""
    user = update.message.from_user
    await update.message.reply_text(f'你好 {user.first_name}! 使用 /recharge 充值余额')

async def recharge(update: Update, context: CallbackContext):
    """处理/recharge命令 - 显示商品和充值选项"""
    from bot_common import get_products
    
    # 获取活跃商品
    products = get_products()
    
    keyboard = []
    
    # 添加商品按钮（每行最多2个）
    if products:
        keyboard.append([InlineKeyboardButton("🛍️ === 商品购买 === 🛍️", callback_data='products_header')])
        
        for i in range(0, len(products), 2):
            row = []
            for j in range(2):
                if i + j < len(products):
                    product = products[i + j]
                    product_id, name, description, price, category, status, created_at, updated_at = product
                    # 按钮文本：商品名 - 价格
                    button_text = f"🛒 {name} - ¥{price}"
                    callback_data = f"product_{product_id}"
                    row.append(InlineKeyboardButton(button_text, callback_data=callback_data))
            keyboard.append(row)
        
        # 添加分隔线
        keyboard.append([InlineKeyboardButton("💰 === 自定义充值 === 💰", callback_data='custom_header')])
    
    # 添加固定金额充值按钮
    keyboard.extend([
        [InlineKeyboardButton("💰 10 RMB", callback_data='10')],
        [InlineKeyboardButton("💰 20 RMB", callback_data='20')],
        [InlineKeyboardButton("💰 50 RMB", callback_data='50')],
        [InlineKeyboardButton("🎯 自定义金额", callback_data='custom_amount')]
    ])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    message_text = "🎉 欢迎使用充值系统！\n\n"
    if products:
        message_text += "📦 选择商品直接购买，或选择下方自定义充值："
    else:
        message_text += "💰 请选择充值金额："
    
    await update.message.reply_text(message_text, reply_markup=reply_markup)

async def button_click(update: Update, context: CallbackContext):
    """处理按钮点击事件"""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id

    # 在 button_click 函数开头添加
    if query.data.startswith('confirm_product_'):
        product_id = int(query.data.split('_')[2])
        await confirm_product_purchase(query, product_id, context)
        return

    # 处理商品购买
    if query.data.startswith('product_'):
        product_id = int(query.data.split('_')[1])
        await handle_product_purchase(query, product_id, context)
        return
    
    # 处理标题按钮（无操作）
    if query.data in ['products_header', 'custom_header']:
        await query.answer("请选择具体选项")
        return
    
    # 检查是否是返回菜单按钮
    if query.data == 'back_to_menu':
        from bot_common import get_products
        products = get_products()
        
        keyboard = []
        
        # 重新生成商品按钮
        if products:
            keyboard.append([InlineKeyboardButton("🛍️ === 商品购买 === 🛍️", callback_data='products_header')])
            
            for i in range(0, len(products), 2):
                row = []
                for j in range(2):
                    if i + j < len(products):
                        product = products[i + j]
                        product_id, name, description, price, category, status, created_at, updated_at = product
                        button_text = f"🛒 {name} - ¥{price}"
                        callback_data = f"product_{product_id}"
                        row.append(InlineKeyboardButton(button_text, callback_data=callback_data))
                keyboard.append(row)
            
            keyboard.append([InlineKeyboardButton("💰 === 自定义充值 === 💰", callback_data='custom_header')])
        
        keyboard.extend([
            # [InlineKeyboardButton("💰 10 RMB", callback_data='10')],
            # [InlineKeyboardButton("💰 20 RMB", callback_data='20')],
            # [InlineKeyboardButton("💰 50 RMB", callback_data='50')],
            [InlineKeyboardButton("🎯 自定义金额", callback_data='custom_amount')]
        ])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        message_text = "🎉 欢迎使用充值系统！\n\n"
        if products:
            message_text += "📦 选择商品直接购买，或选择下方自定义充值："
        else:
            message_text += "💰 请选择充值金额："
        
        await query.edit_message_text(message_text, reply_markup=reply_markup)
        # 清除用户状态
        user_states.pop(user_id, None)
        return
    
    # 处理自定义金额
    if query.data == 'custom_amount':
        user_states[user_id] = {'state': STATE_WAITING_AMOUNT}
        keyboard = [[InlineKeyboardButton("🔙 返回菜单", callback_data='back_to_menu')]]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            '请输入自定义充值金额（单位：元）\n\n💡 示例：88.88\n⚠️ 最小金额：0.01元，最大金额：999999999元',
            reply_markup=reply_markup
        )
        return
    
    # 处理固定金额
    try:
        amount = float(query.data)
        await process_payment(query, amount, f"充值{amount}元", context)
    except ValueError:
        await query.message.reply_text("无效的金额，请重新选择")

async def handle_message(update: Update, context: CallbackContext):
    """处理用户文本消息"""
    user_id = update.message.from_user.id
    text = update.message.text.strip()
    
    if user_id not in user_states:
        return
    
    state_info = user_states[user_id]
    
    # 处理金额输入
    if state_info['state'] == STATE_WAITING_AMOUNT:
        try:
            amount = float(text)
            if amount < 0.01:
                await update.message.reply_text("⚠️ 金额不能小于0.01元，请重新输入：")
                return
            if amount > 999999999999999:
                await update.message.reply_text("⚠️ 金额不能大于9999999999999元，请重新输入：")
                return
            
            # 保存金额，询问商品说明
            user_states[user_id] = {
                'state': STATE_WAITING_SUBJECT,
                'amount': amount
            }
            
            keyboard = [
                [InlineKeyboardButton("使用默认说明", callback_data=f'default_subject_{amount}')],
                [InlineKeyboardButton("🔙 返回菜单", callback_data='back_to_menu')]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(
                f'✅ 充值金额：{amount}元\n\n请输入商品说明（可选）：\n\n💡 示例：\n• 会员充值\n• 游戏点卡\n• VIP服务\n\n或点击下方按钮使用默认说明',
                reply_markup=reply_markup
            )
            
        except ValueError:
            await update.message.reply_text("⚠️ 请输入有效的数字金额（如：88.88）：")
    
    # 处理商品说明输入
    elif state_info['state'] == STATE_WAITING_SUBJECT:
        amount = state_info['amount']
        subject = text[:80]  # 限制长度
        
        # 清除用户状态
        user_states.pop(user_id, None)
        
        # 创建支付订单
        await create_payment_order(update, amount, subject, context)

async def create_payment_order(update, amount, subject, context):
    """创建支付订单"""
    user_id = update.message.from_user.id
    chat_id = update.message.chat_id
    username = update.message.from_user.username or update.message.from_user.first_name
    
    try:
        # 创建订单，保存聊天信息和商品说明
        order_id = create_order(str(user_id), amount, str(chat_id), None, username, subject)
        
        # 生成支付链接
        payment_url = generate_alipay_url(order_id, amount, subject)
        
        if not payment_url:
            await update.message.reply_text("支付链接生成失败，请稍后再试")
            return
        
        # 生成二维码
        bio = generate_qr_code(payment_url)
        
        # 发送二维码给用户
        qr_message = await update.message.reply_photo(
            photo=bio,
            caption=f"📦 商品：{subject}\n💰 金额：{amount}元\n🆔 订单号：{order_id}\n\n⏰ 请在30分钟内完成支付"
        )
        
        # 更新订单的二维码消息ID
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("UPDATE orders SET message_id = ? WHERE id = ?", (qr_message.message_id, order_id))
        conn.commit()
        conn.close()
        
        # 通知群组管理员
        await context.bot.send_message(
            chat_id=int(TELEGRAM_GROUP_ID),
            text=f"📦 用户 @{username} 发起充值请求\n💰 金额：{amount}元\n📝 说明：{subject}\n🆔 订单号：{order_id}"
        )
        
    except Exception as e:
        logger.error(f"支付处理失败: {e}")
        traceback.print_exc()
        await update.message.reply_text("系统错误，请稍后再试")

async def process_payment(query, amount, subject, context):
    """处理支付流程（固定金额）"""
    user_id = query.from_user.id
    chat_id = query.message.chat_id
    username = query.from_user.username or query.from_user.first_name
    
    try:
        # 创建订单，保存聊天信息
        order_id = create_order(str(user_id), amount, str(chat_id), None, username, subject)
        
        # 生成支付链接
        payment_url = generate_alipay_url(order_id, amount, subject)
        
        if not payment_url:
            await query.message.reply_text("支付链接生成失败，请稍后再试")
            return
        
        # 生成二维码
        bio = generate_qr_code(payment_url)
        
        # 发送二维码给用户
        qr_message = await query.message.reply_photo(
            photo=bio,
            caption=f"📦 商品：{subject}\n💰 金额：{amount}元\n🆔 订单号：{order_id}\n\n⏰ 请在30分钟内完成支付"
        )
        
        # 更新订单的二维码消息ID
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("UPDATE orders SET message_id = ? WHERE id = ?", (qr_message.message_id, order_id))
        conn.commit()
        conn.close()
        
        # 删除选择金额的消息
        try:
            await query.delete_message()
        except Exception as e:
            logger.warning(f"删除选择消息失败: {e}")
        
        # 通知群组管理员
        await context.bot.send_message(
            chat_id=int(TELEGRAM_GROUP_ID),
            text=f"📦 用户 @{username} 发起充值请求\n💰 金额：{amount}元\n📝 说明：{subject}\n🆔 订单号：{order_id}"
        )
        
    except Exception as e:
        logger.error(f"支付处理失败: {e}")
        traceback.print_exc()
        await query.message.reply_text("系统错误，请稍后再试")

async def handle_product_purchase(query, product_id, context):
    """处理商品购买"""
    from bot_common import get_product_by_id
    
    try:
        # 获取商品信息
        product = get_product_by_id(product_id)
        if not product:
            await query.edit_message_text("❌ 商品不存在或已下架")
            return
        
        _, name, description, price, category, status, created_at, updated_at = product
        
        if status != 'active':
            await query.edit_message_text("❌ 商品已下架")
            return
        
        # 显示商品详情和确认按钮
        product_info = f"📦 商品详情\n\n"
        product_info += f"🏷️ 名称：{name}\n"
        if description:
            product_info += f"📝 描述：{description}\n"
        if category:
            product_info += f"🏪 分类：{category}\n"
        product_info += f"💰 价格：¥{price}\n\n"
        product_info += f"确认购买此商品吗？"
        
        keyboard = [
            [InlineKeyboardButton(f"✅ 确认购买 ¥{price}", callback_data=f"confirm_product_{product_id}")],
            [InlineKeyboardButton("🔙 返回菜单", callback_data='back_to_menu')]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await query.edit_message_text(product_info, reply_markup=reply_markup)
        
    except Exception as e:
        logger.error(f"处理商品购买失败: {e}")
        await query.edit_message_text("❌ 处理失败，请稍后重试")

async def confirm_product_purchase(query, product_id, context):
    """确认商品购买并生成支付"""
    from bot_common import get_product_by_id
    
    try:
        product = get_product_by_id(product_id)
        if not product:
            await query.edit_message_text("❌ 商品不存在")
            return
        
        _, name, description, price, category, status, created_at, updated_at = product
        
        # 生成商品说明
        subject = f"{name}"
        if description:
            subject += f" - {description}"
        
        # 调用支付处理
        await process_payment(query, float(price), subject, context)
        
    except Exception as e:
        logger.error(f"确认商品购买失败: {e}")
        await query.edit_message_text("❌ 处理失败，请稍后重试")

# ========== 主程序 ==========
def main():
    # 初始化数据库
    init_db()
    
    # 创建 Telegram Application
    application = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    
    # 添加处理器
    application.add_handler(CommandHandler('start', start))
    application.add_handler(CommandHandler('recharge', recharge))
    application.add_handler(CallbackQueryHandler(button_click))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # 启动 Bot
    logger.info("Telegram Bot 启动中...")
    application.run_polling()

if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        logger.error(f"Telegram Bot 启动失败: {e}")
        traceback.print_exc()