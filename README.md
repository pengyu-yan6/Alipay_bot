# 充值机器人系统说明文档

# 启动使用
# 安装Nginx（推荐）
sudo apt update
sudo apt install nginx

# ### 1. fix_database.py
作用 ：

- 专门修复 created_at 字段问题
- 检查并添加缺失的 created_at 列
- 为现有的 NULL 值设置当前时间戳
- 功能相对简单，只处理时间字段

###  test_database.py
作用 ：

- 测试数据库升级和表结构
- 验证 subject 字段是否正确添加
- 测试订单创建功能
- 主要用于验证数据库修复效果

### fix_orders_table.py
作用 ：

- 最全面的修复脚本
- 同时处理 subject 和 created_at 字段
- 为缺失数据添加默认值
- 显示完整的订单列表用于验证
- 包含完整的错误处理和回滚机制


# 配置SSL证书
# 使用Let's Encrypt或购买SSL证书

# 配置反向代理
# /etc/nginx/sites-available/your-domain
server {
    listen 443 ssl;
    server_name 您的域名.com;
    
    ssl_certificate /path/to/your/cert.pem;
    ssl_certificate_key /path/to/your/key.pem;
    
    location / {
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}

# 启动Python服务（包含机器人）
python main.py 

## 项目概述

这是一个基于Python开发的Telegram充值机器人系统，集成了支付宝支付功能和Web管理界面。系统支持用户通过Telegram机器人进行充值操作，管理员可以通过Web界面管理订单和查看统计信息。

### 主要功能
- Telegram机器人交互界面
- 支付宝扫码支付集成
- 订单管理系统
- Web管理后台
- 二维码生成和展示
- 实时支付状态通知

## 项目架构
python-wbe-bot/
├── main.py                 # 主程序入口
├── config.py              # 配置管理
├── bot_common.py          # 公共函数库
├── bot_telegram.py        # Telegram机器人逻辑
├── bot_flask.py           # Flask Web服务
├── requirements.txt       # 项目依赖
├── database.db           # SQLite数据库
├── alipay/               # 支付宝SDK
│   └── aop/
│       └── api/
└── wbe/                  # Web前端
├── frontend/         # Vue.js前端项目
├── static/          # 静态文件
└── templates/       # HTML模板


## 核心文件详解

### 1. main.py - 主程序入口

**功能**: 系统启动入口，初始化数据库并启动服务

**主要函数**:
- `main()`: 主函数，初始化数据库，启动Telegram机器人和Flask服务

**执行流程**:
1. 调用 `create_tables()` 初始化数据库表结构
2. 在新线程中启动 Telegram 机器人
3. 启动 Flask Web 服务器

### 2. config.py - 配置管理

**功能**: 管理环境变量和系统配置

**主要函数**:
- `load_config()`: 加载环境变量配置
- `get_alipay_client()`: 获取配置好的支付宝客户端实例
- `get_default_payment_model()`: 获取默认支付模型配置

**配置项**:
- `TELEGRAM_BOT_TOKEN`: Telegram机器人令牌
- `TELEGRAM_GROUP_ID`: Telegram群组ID
- `ALIPAY_APP_ID`: 支付宝应用ID
- `ALIPAY_PRIVATE_KEY`: 支付宝私钥
- `ALIPAY_PUBLIC_KEY`: 支付宝公钥
- `ALIPAY_GATEWAY_URL`: 支付宝网关地址
- `NOTIFY_URL`: 支付回调地址
- `RETURN_URL`: 支付返回地址

### 3. bot_common.py - 公共函数库

**功能**: 提供数据库操作、支付处理、二维码生成等公共功能

**数据库操作函数**:
- `create_tables()`: 创建数据库表结构
- `create_order(user_id, username, amount, product_name)`: 创建新订单
- `update_order(order_id, status, trade_no=None)`: 更新订单状态
- `get_orders(limit=50)`: 获取订单列表
- `get_order_by_id(order_id)`: 根据ID获取订单

**支付相关函数**:
- `generate_alipay_url(order_id, amount, subject)`: 生成支付宝支付URL
- `generate_qr_code(data, filename)`: 生成二维码图片

**数据库表结构**:
```sql
CREATE TABLE orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    username TEXT,
    amount REAL NOT NULL,
    product_name TEXT NOT NULL,
    status TEXT DEFAULT 'pending',
    trade_no TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
)
4. bot_telegram.py - Telegram机器人逻辑
功能 : 处理Telegram机器人的所有交互逻辑

主要函数 :
 命令处理函数
- start(update, context) : 处理 /start 命令，显示主菜单
- help_command(update, context) : 处理 /help 命令，显示帮助信息 按钮交互函数
- button_click(update, context) : 处理所有按钮点击事件
  - 固定金额充值 (10元、20元、50元、100元)
  - 自定义金额充值
  - 产品选择
  - 购买确认
  - 返回主菜单 支付处理函数
- process_payment(update, context, amount, product_name) : 处理支付流程
  1. 创建订单记录
  2. 生成支付宝支付URL
  3. 生成支付二维码
  4. 发送二维码给用户
  5. 通知群组管理员 消息处理函数
- handle_message(update, context) : 处理用户文本消息
  - 自定义充值金额输入
  - 自定义产品信息输入
  - 根据用户状态进行相应处理 主函数
- main() : 初始化Telegram应用，设置处理器，启动机器人
用户状态管理 :

- WAITING_FOR_AMOUNT : 等待用户输入自定义金额
- WAITING_FOR_PRODUCT : 等待用户输入自定义产品信息
### 5. bot_flask.py - Flask Web服务
功能 : 提供Web界面和API接口

路由函数 :
 Web页面路由
- index() : 主页面，显示充值界面
- generate_qr() : 生成支付二维码页面
- success() : 支付成功页面
- debug_config() : 调试配置信息页面 API接口路由
- get_orders() : 获取订单列表API
- send_qr() : 生成支付二维码API
  
  1. 创建订单
  2. 生成支付URL
  3. 生成二维码图片
  4. 发送Telegram群组通知
  5. 返回二维码路径
- update_order_status(order_id) : 更新订单状态API
- alipay_notify() : 支付宝支付回调处理
  
  1. 验证回调签名
  2. 更新订单状态
  3. 发送Telegram通知
模板文件 :

- index.html : 主页面模板
- show_qr.html : 二维码显示模板
- success.html : 支付成功页面模板

# 6. 支付宝SDK详解 (alipay目录)
alipay/
├── __init__.py
└── aop/
    ├── __init__.py
    └── api/
        ├── AlipayClientConfig.py      # 客户端配置类
        ├── DefaultAlipayClient.py     # 默认客户端实现
        ├── request/                   # 请求类目录
        │   ├── AlipayTradePrecreateRequest.py    # 扫码支付请求
        │   ├── AlipayTradePagePayRequest.py      # 网页支付请求
        │   └── ...                    # 其他支付请求类
        ├── domain/                    # 数据模型目录
        │   ├── AlipayTradePrecreateModel.py      # 扫码支付模型
        │   ├── AlipayTradePagePayModel.py        # 网页支付模型
        │   └── ...                    # 其他数据模型
        ├── response/                  # 响应类目录
        ├── constant/                  # 常量定义
        ├── exception/                 # 异常类
        └── util/                      # 工具类
核心类说明 :
 AlipayClientConfig.py
功能 : 支付宝客户端配置类 主要属性 :

- app_id : 应用ID
- app_private_key : 应用私钥
- alipay_public_key : 支付宝公钥
- server_url : 服务器地址
- charset : 字符编码
- format : 数据格式 DefaultAlipayClient.py
功能 : 支付宝客户端默认实现 主要方法 :

- execute(request) : 执行支付请求
- page_execute(request) : 执行页面支付请求
- sdk_execute(request) : 执行SDK支付请求 AlipayTradePrecreateRequest.py
功能 : 扫码支付请求类 使用场景 : 生成支付二维码 主要属性 :

- biz_content : 业务参数
- notify_url : 异步通知地址
- return_url : 同步返回地址 AlipayTradePrecreateModel.py
功能 : 扫码支付数据模型 主要属性 :

- out_trade_no : 商户订单号
- total_amount : 订单总金额
- subject : 订单标题
- body : 订单描述
- timeout_express : 订单超时时间

# 数据流程
1. Telegram机器人充值流程
用户发送 /start
    ↓
显示充值选项菜单
    ↓
用户选择充值金额
    ↓
创建订单记录
    ↓
生成支付宝支付URL
    ↓
生成支付二维码
    ↓
发送二维码给用户
    ↓
通知群组管理员
    ↓
等待支付回调
    ↓
更新订单状态
#3. 支付回调处理流程
支付宝发送回调通知
    ↓
验证回调签名
    ↓
解析回调参数
    ↓
查找对应订单
    ↓
更新订单状态
    ↓
发送Telegram通知
    ↓
返回成功响应

#################################
## 技术特点
### 1. 多线程架构
- 主线程运行Flask Web服务
- 子线程运行Telegram机器人
- 确保两个服务互不干扰
### 2. 数据库设计
- 使用SQLite轻量级数据库
- 简单的订单表结构
- 支持订单状态跟踪
### 3. 支付集成
- 集成支付宝官方SDK
- 支持扫码支付和网页支付
- 完整的支付回调处理
### 4. 用户体验
- Telegram机器人提供便捷交互
- Web界面提供可视化操作
- 实时二维码生成和展示
### 5. 安全性
- 环境变量管理敏感配置
- 支付回调签名验证
- 订单状态严格控制
## 部署说明
### 1. 环境要求
- Python 3.7+
- pip 包管理器
- 支付宝开发者账号
- Telegram Bot Token

####  配置环境变量创建 .env 文件并配置以下变量
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_GROUP_ID=your_group_id
ALIPAY_APP_ID=your_app_id
ALIPAY_PRIVATE_KEY=your_private_key
ALIPAY_PUBLIC_KEY=alipay_public_key
ALIPAY_GATEWAY_URL=https://openapi.alipay.com/gateway.do
NOTIFY_URL=your_notify_url
RETURN_URL=your_return_url
