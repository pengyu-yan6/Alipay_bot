#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import sqlite3
import sys
import os

# 添加项目路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from bot_common import init_db, create_order

def test_database_upgrade():
    """测试数据库升级"""
    print("🔧 测试数据库升级...")
    
    try:
        # 初始化数据库
        init_db()
        
        # 检查表结构
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("PRAGMA table_info(orders)")
        columns = [column[1] for column in c.fetchall()]
        conn.close()
        
        print(f"✅ 数据库表字段: {columns}")
        
        # 检查是否包含subject字段
        if 'subject' in columns:
            print("✅ subject字段已成功添加")
        else:
            print("❌ subject字段缺失")
            return False
            
        return True
        
    except Exception as e:
        print(f"❌ 数据库测试失败: {e}")
        return False

def test_order_creation():
    """测试订单创建"""
    print("\n🔧 测试订单创建...")
    
    try:
        # 测试带商品说明的订单
        order_id = create_order(
            user_id="test_user",
            amount=88.88,
            chat_id="test_chat",
            username="test_user",
            subject="测试商品说明"
        )
        
        print(f"✅ 订单创建成功: {order_id}")
        
        # 验证订单数据
        conn = sqlite3.connect('database.db')
        c = conn.cursor()
        c.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
        order = c.fetchone()
        conn.close()
        
        if order:
            print(f"✅ 订单验证成功: {order}")
            return True
        else:
            print("❌ 订单验证失败")
            return False
            
    except Exception as e:
        print(f"❌ 订单创建测试失败: {e}")
        return False

if __name__ == '__main__':
    print("🚀 开始数据库功能测试\n")
    
    success = True
    success &= test_database_upgrade()
    success &= test_order_creation()
    
    print("\n" + "="*50)
    if success:
        print("✅ 所有测试通过！")
    else:
        print("❌ 部分测试失败，请检查错误信息")