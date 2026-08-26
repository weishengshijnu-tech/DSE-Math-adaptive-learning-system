# DSE 刷题系统 - 微信小程序设计方案

## 概述

将现有 DSE 数学刷题系统的学生端功能移植为微信小程序，使用 uni-app 框架开发，后端通过微信云托管（Docker 容器）部署现有 Flask 服务。

## 决策摘要

| 决策项 | 选择 | 理由 |
|--------|------|------|
| 目标用户 | 仅学生端 | 教师功能保留原有 Web 端 |
| 数学公式 | TOWXML | 支持 KaTeX，uni-app 生态有适配版本 |
| 登录方式 | 微信一键登录 | 无感登录，体验最好 |
| 开发框架 | uni-app + Vue3 | 跨平台，团队熟悉 Vue |
| 后端部署 | 微信云托管 Docker | 免域名备案，后端代码几乎不改 |
| 排行规则 | 答题总数主排序，正确率次排序 | 鼓励多练，兼顾质量 |

## 整体架构

```
┌─────────────────────────────────────┐
│         微信小程序 (uni-app)          │
│  ┌─────┬──────┬──────┬──────┬─────┐│
│  │图谱页│练习页│排行榜│历史页│我的页││
│  └──┬───┴──┬───┴──┬───┴──┬──┴──┬──┘│
│  ┌──┴──────┴──────┴──────┴─────┴──┐│
│  │     API 层 (api.js)             ││
│  │  wx.request + token 自动续期     ││
│  └──────────────┬──────────────────┘│
│  ┌──────────────┴──────────────────┐│
│  │   TOWXML 公式渲染引擎            ││
│  └─────────────────────────────────┘│
└──────────────┬──────────────────────┘
               │ HTTPS
┌──────────────┴──────────────────────┐
│      微信云托管 (Docker)              │
│  ┌──────────────────────────────┐   │
│  │     Flask 后端 (现有代码)      │   │
│  │  + 微信登录接口 (新增)         │   │
│  │  + 排行榜接口 (新增)           │   │
│  └──────────────────────────────┘   │
└─────────────────────────────────────┘
```

## 功能模块

### 1. 微信一键登录

- 用户打开小程序 → 自动调用 `wx.login()` 获取 code
- 前端将 code 发送到 `POST /api/auth/wx-login`
- 后端用 code + appid + secret 调用微信 `jscode2session` 接口换取 openid
- 根据 openid 查找或创建用户，返回 token + 用户信息
- token 存储到 `wx.setStorageSync`，后续请求通过 `Authorization: Bearer <token>` 鉴权
- token 过期（401）时自动重新登录并重发请求

### 2. 知识图谱页（首页）

**布局**：
- 顶部标题栏：「DSE 數學刷題」+ 用户头像
- 中部：14 个知识点节点，按 DAG 依赖关系排列
- 底部：TabBar（图谱/练习/排行/历史/我的）

**节点展示**：
- 显示知识点代号（如 A-01）+ 中文名称
- 进度条显示掌握度（基于正确率百分比）
- 已解锁节点高亮可点击，未解锁节点灰色

**交互**：
- 点击已解锁节点 → 弹出底部操作面板
- 面板内容：知识点详情 + 「開始練習」按钮
- 点击「開始練習」→ 跳转练习页，自动选中该知识点

**技术方案**：
- 节点用 absolute 定位布局（或 Canvas/SVG 绘制）
- 连线用 Canvas 绘制
- 数据来源：`GET /api/knowledge-graph`

### 3. 练习页

**顶部信息栏**：
- 返回按钮 + 知识点名称 + 题号进度（如「第2/5題」）

**题目展示区域**：
- 题目文本 + 数学公式（TOWXML 渲染）
- 题目图片（如有）

**选项区域**：
- 四个选项 A/B/C/D，纵向排列
- 点击选中高亮，再点取消
- 提交后不可更改

**答题反馈**：
- 提交后立即显示对错状态
- 展示：你的答案 + 正确答案
- 展示：DSE 常见陷阱分析（TOWXML 渲染公式）
- 展示：详细解题步骤（TOWXML 渲染公式）
- 「下一題」按钮

**练习结束**：
- 全部答完自动跳转结果页
- 结果页显示：正确率、答题数、theta 变化、DSE 等级估算
- 操作按钮：「重練全部」「重練錯題」「返回圖譜」

**交互细节**：
- 支持左右滑动切换题目
- 顶部进度条可视化当前进度

**数据来源**：
- 创建 session：`POST /api/sessions`
- 获取题目：`GET /api/sessions/{id}/questions`
- 提交答案：`POST /api/questions/{id}/answer`
- 完成 session：`POST /api/sessions/{id}/complete`

### 4. 刷题排行榜

**顶部筛选**：
- 周期切换 Tab：「本週」「本月」「全部」

**我的排名卡片**：
- 高亮显示当前用户排名、正确率、答题数

**排行榜列表**：
- 前 50 名用户列表
- 显示：排名（🥇🥈🥉前三名特殊图标）+ 昵称 + 正确率 + 答题数
- 当前用户行高亮背景色

**排序规则**：
- 主排序：答题总数（多者排前）
- 次排序：正确率（高者排前）

**数据来源**：`GET /api/leaderboard?period=week|month|all`

### 5. 学习仪表盘

**顶部统计卡片**：
- 三列：练习次数 / 答题总数 / 整体正确率

**DSE 等级估算**：
- 大字显示预估等级（U / 1 / 2 / 3 / 4 / 5 / 5* / 5**）
- 进度条可视化等级位置

**各知识点掌握度**：
- 列表形式，每个知识点一行
- 显示：知识点名称 + 正确率百分比 + 进度条

**数据来源**：`GET /api/dashboard`

### 6. 练习历史 + 错题本

**Tab 切换**：「練習歷史」/「錯題本」

**练习历史列表**：
- 每条记录：知识点名称 + 题数 + 正确率 + 完成时间
- 进度条可视化正确率
- 「加载更多」分页按钮

**错题本列表**：
- 每条错题：知识点 + 题目摘要 + 错误次数 + 最近错误时间
- 「重新練習」按钮 → 跳转练习页，只练该知识点错题

**数据来源**：
- 练习历史：`GET /api/dashboard`（包含 session 列表）
- 错题数据：从 dashboard 中提取错误 session 的题目

## 页面结构

```
miniprogram/
├── pages/
│   ├── index/              # 知识图谱页（首页）
│   ├── practice/           # 练习页
│   ├── result/             # 练习结果页
│   ├── leaderboard/        # 排行榜
│   ├── history/            # 练习历史 + 错题本
│   └── dashboard/          # 学习仪表盘
├── components/
│   ├── towxml/             # TOWXML 公式渲染组件
│   ├── knowledge-node.vue  # 知识点节点组件
│   ├── question-card.vue   # 题目卡片组件
│   ├── option-item.vue     # 选项组件
│   └── session-card.vue    # 练习记录卡片组件
├── utils/
│   ├── api.js              # 封装 wx.request，统一鉴权
│   ├── auth.js             # 微信登录逻辑
│   ├── storage.js          # wx.setStorageSync 封装
│   └── i18n.js             # 双语支持（繁中 + 英文）
├── static/
│   └── towxml/             # TOWXML 静态资源
├── App.vue
├── main.js
├── manifest.json
├── pages.json              # 路由 + tabBar 配置
└── uni.scss
```

## TabBar 配置

5 个 Tab：图谱 / 练习 / 排行 / 历史 / 我的

```json
{
  "tabBar": {
    "color": "#999999",
    "selectedColor": "#4A90D9",
    "list": [
      { "pagePath": "pages/index/index", "text": "圖譜" },
      { "pagePath": "pages/practice/practice", "text": "練習" },
      { "pagePath": "pages/leaderboard/leaderboard", "text": "排行" },
      { "pagePath": "pages/history/history", "text": "歷史" },
      { "pagePath": "pages/dashboard/dashboard", "text": "我的" }
    ]
  }
}
```

## TOWXML 集成方案

1. 后端返回的题目 JSON 中 LaTeX 格式保持不变（如 `$x^2+1$`）
2. 前端将题目内容组装为 Markdown 字符串（保留 `$...$` 和 `$$...$$` 语法）
3. TOWXML 组件解析 Markdown 并渲染 KaTeX 公式
4. 渲染失败时降级显示原始 LaTeX 文本

```vue
<template>
  <view class="question">
    <towxml :nodes="parsedContent" />
  </view>
</template>

<script>
import towxml from '@/components/towxml/towxml'
export default {
  components: { towxml },
  props: ['question'],
  computed: {
    parsedContent() {
      const md = this.question.question_text  // 含 $...$ 的文本
      return towxml(md, 'markdown')
    }
  }
}
</script>
```

## 后端改动

### 新增接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/auth/wx-login` | 微信登录，接收 code，返回 token + 用户信息 |
| GET | `/api/leaderboard` | 排行榜数据，支持 ?period=week/month/all |

### wx-login 接口逻辑

```python
@app.route('/api/auth/wx-login', methods=['POST'])
def wx_login():
    code = request.json.get('code')
    # 调用微信 jscode2session 接口
    resp = requests.get('https://api.weixin.qq.com/sns/jscode2session', params={
        'appid': WX_APPID,
        'secret': WX_SECRET,
        'js_code': code,
        'grant_type': 'authorization_code'
    })
    openid = resp.json()['openid']
    # 查找或创建用户
    user = User.query.filter_by(wx_openid=openid).first()
    if not user:
        user = User(username=openid, wx_openid=openid, role='student',
                     display_name='微信用户')
        db.session.add(user)
        db.session.commit()
    # 生成 token
    token = generate_token(user.id)
    return jsonify({'token': token, 'user': user.to_dict()})
```

### 排行榜接口逻辑

```python
@app.route('/api/leaderboard')
def leaderboard():
    period = request.args.get('period', 'all')
    # 根据 period 计算时间范围
    # 查询 practice_sessions + session_questions
    # 聚合每个学生的答题总数和正确率
    # 排序返回前 50 名
```

### 配置变更

`config.py` 新增：
```python
WX_APPID = os.environ.get('WX_APPID', '')
WX_SECRET = os.environ.get('WX_SECRET', '')
```

`users` 表新增字段：
```python
wx_openid = db.Column(db.String(64), unique=True, nullable=True)
```

## Docker 部署

```dockerfile
FROM python:3.10-slim
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ .
RUN python seed_db.py
EXPOSE 5001
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:5001", "app:app"]
```

## 交互流程

### 练习流程

```
选择知识点 → 创建 session → 逐题展示 → 选择答案 → 提交 → 显示解析 → 下一题 → 完成 → 结果页
```

### 错题重练

```
错题本 → 点击「重新練習」→ POST /api/sessions/{id}/retry-wrong → 跳转练习页
```

### Token 续期

```
API 返回 401 → wx.login() 获取新 code → POST /api/auth/wx-login → 更新 storage → 重发原请求
```

### 离线容错

| 场景 | 处理 |
|------|------|
| 网络断开 | 显示"網絡連接失敗"提示 + 重试按钮 |
| 请求超时 | 10 秒超时，自动重试 1 次 |
| 公式渲染失败 | 降级显示原始 LaTeX 文本 |

## 范围说明

### 包含

- 学生端全部功能：知识图谱、自适应练习、排行榜、练习历史、错题本、学习仪表盘
- 微信一键登录
- TOWXML 数学公式渲染
- 后端 Docker 部署配置
- 排行榜接口

### 不包含

- 教师端功能（保留原 Web 端）
- 题目上传/管理功能
- AI 审题/查重功能
- LLM/MinerU 设置功能
- 图片上传功能
- 双语切换（默认繁体中文，移除英文切换以简化开发）
