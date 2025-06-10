#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sqlite3
import logging
from datetime import datetime

def fix_database():
    """修复数据库结构"""
    try:
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        
        # 检查表结构
        c.execute("PRAGMA table_info(orders)")
        columns = [column[1] for column in c.fetchall()]
        print(f"当前表列: {columns}")
        
        # 如果缺少created_at列，添加它
        if 'created_at' not in columns:
            # SQLite不支持添加带有非常量默认值的列，所以我们先添加一个可为NULL的列
            c.execute("ALTER TABLE orders ADD COLUMN created_at TIMESTAMP")
            print("已添加created_at列")
            
            # 然后为所有现有记录设置当前时间戳
            current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            c.execute("UPDATE orders SET created_at = ? WHERE created_at IS NULL", (current_time,))
            updated_rows = c.rowcount
            if updated_rows > 0:
                print(f"已更新{updated_rows}条记录的created_at值")
        else:
            print("created_at列已存在")
            # 更新现有记录的created_at值（如果为NULL）
            current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            c.execute("UPDATE orders SET created_at = ? WHERE created_at IS NULL", (current_time,))
            updated_rows = c.rowcount
            if updated_rows > 0:
                print(f"已更新{updated_rows}条记录的created_at值")
        
        # 创建订单状态历史表
        c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='order_status_history'")
        history_table_exists = c.fetchone()
        
        if not history_table_exists:
            c.execute('''CREATE TABLE order_status_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                old_status TEXT,
                new_status TEXT NOT NULL,
                changed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                changed_by TEXT,
                # 将 reason TEXT 改为 change_reason TEXT
                change_reason TEXT,
                FOREIGN KEY (order_id) REFERENCES orders (id)
            )''')
            print("已创建order_status_history表")
            
            # 为现有订单创建初始状态历史记录
            c.execute("SELECT id, status, created_at FROM orders")
            existing_orders = c.fetchall()
            
            for order_id, status, created_at in existing_orders:
                c.execute(
                    "INSERT INTO order_status_history (order_id, old_status, new_status, changed_at, reason) VALUES (?, ?, ?, ?, ?)",
                    (order_id, None, status, created_at or datetime.now().strftime('%Y-%m-%d %H:%M:%S'), '初始状态')
                )
            
            if existing_orders:
                print(f"已为{len(existing_orders)}个现有订单创建状态历史记录")
        else:
            print("order_status_history表已存在")
        
        # 创建有效订单状态表
        c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='valid_order_statuses'")
        status_table_exists = c.fetchone()
        
        if not status_table_exists:
            c.execute('''CREATE TABLE valid_order_statuses (
                status TEXT PRIMARY KEY,
                description TEXT,
                is_final BOOLEAN DEFAULT 0
            )''')
            print("已创建valid_order_statuses表")
            
            # 插入有效状态
            valid_statuses = [
                ('pending', '待支付', 0),
                ('paid', '已支付', 1),
                ('cancelled', '已取消', 1),
                ('refunded', '已退款', 1)
            ]
            
            for status, description, is_final in valid_statuses:
                c.execute(
                    "INSERT INTO valid_order_statuses (status, description, is_final) VALUES (?, ?, ?)",
                    (status, description, is_final)
                )
            
            print("已插入有效订单状态数据")
        else:
            print("valid_order_statuses表已存在")
        
        conn.commit()
        conn.close()
        print("数据库修复完成")
        
    except Exception as e:
        print(f"数据库修复失败: {e}")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    fix_database()