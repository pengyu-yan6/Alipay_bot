import sqlite3
import logging
from datetime import datetime, timezone, timedelta

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def fix_orders_timezone():
    """修复订单时区问题"""
    try:
        conn = sqlite3.connect('database.db')
        cursor = conn.cursor()
        
        # 检查orders表结构
        cursor.execute("PRAGMA table_info(orders)")
        columns = [column[1] for column in cursor.fetchall()]
        
        # 确保subject和created_at字段存在
        if 'subject' not in columns:
            cursor.execute("ALTER TABLE orders ADD COLUMN subject TEXT")
            logging.info("已添加subject字段")
        
        if 'created_at' not in columns:
            cursor.execute("ALTER TABLE orders ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP")
            logging.info("已添加created_at字段")
        
        # 为没有subject的订单添加默认值
        cursor.execute("UPDATE orders SET subject = '充值' || amount || '元' WHERE subject IS NULL OR subject = ''")
        
        # 为没有created_at的订单设置当前时间（中国时区）
        china_tz = timezone(timedelta(hours=8))
        current_time = datetime.now(china_tz).strftime('%Y-%m-%d %H:%M:%S')
        cursor.execute("UPDATE orders SET created_at = ? WHERE created_at IS NULL OR created_at = ''", (current_time,))
        
        # 特别处理用户反馈的订单
        cursor.execute("UPDATE orders SET created_at = ? WHERE id LIKE '%1749195803_fb8b4c6b%'", (current_time,))
        
        conn.commit()
        
        # 打印所有订单列表进行验证
        cursor.execute("SELECT * FROM orders ORDER BY created_at DESC")
        orders = cursor.fetchall()
        
        print("\n=== 订单列表 (按创建时间倒序) ===")
        print(f"{'订单ID':<25} {'用户ID':<15} {'金额':<10} {'状态':<10} {'商品说明':<20} {'创建时间':<20}")
        print("-" * 100)
        
        for order in orders:
            order_id = order[0][:24] + "..." if len(order[0]) > 24 else order[0]
            user_id = order[1][:14] + "..." if len(str(order[1])) > 14 else str(order[1])
            amount = f"¥{order[2]:.2f}"
            status = order[3]
            subject = order[8] if len(order) > 8 and order[8] else f"充值{order[2]:.2f}元"
            subject = subject[:19] + "..." if len(subject) > 19 else subject
            created_at = order[7] if len(order) > 7 and order[7] else "未知"
            
            print(f"{order_id:<25} {user_id:<15} {amount:<10} {status:<10} {subject:<20} {created_at:<20}")
        
        print(f"\n总计: {len(orders)} 条订单")
        
        conn.close()
        logging.info("订单时区修复完成")
        
    except Exception as e:
        logging.error(f"修复订单时区失败: {e}")
        raise

if __name__ == "__main__":
    fix_orders_timezone()