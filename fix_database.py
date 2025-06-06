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
        
        conn.commit()
        conn.close()
        print("数据库修复完成")
        
    except Exception as e:
        print(f"数据库修复失败: {e}")

if __name__ == '__main__':
    fix_database()