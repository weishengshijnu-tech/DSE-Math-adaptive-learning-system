# HKDSE 数学自适应刷题系统 - 设计规格书

## 概述
基于设计方案文档，构建一个前后端分离的 DSE 数学自适应刷题系统。前端 Vue 3 + KaTeX，后端 Flask + PostgreSQL，LLM 默认 DeepSeek V4 且可自定义，预置题库兜底。

## 技术栈
- **前端**: Vue 3 (CDN) + KaTeX + 原生 CSS
- **后端**: Flask + SQLAlchemy + psycopg2
- **数据库**: PostgreSQL
- **LLM**: DeepSeek V4 (默认)，OpenAI 兼容接口，支持自定义模型/API/Key
- **数学渲染**: KaTeX auto-render

## 项目结构
```
DSE刷题系统/
├── backend/
│   ├── app.py              # Flask 主应用 + API 路由
│   ├── config.py            # 配置管理 (DB/LLM 参数)
│   ├── models.py            # SQLAlchemy 数据库模型
│   ├── adaptive_engine.py   # IRT 1PL 自适应算法
│   ├── llm_service.py       # LLM 调用层 (DeepSeek + 自定义)
│   ├── question_bank.py     # 预置题库 (降级兜底)
│   ├── knowledge_graph.py   # 知识图谱 DAG 定义
│   ├── seed_db.py           # 数据库初始化脚本
│   └── requirements.txt
├── frontend/
│   ├── index.html           # SPA 入口
│   ├── css/style.css        # 全局样式
│   └── js/
│       ├── app.js           # Vue 3 根组件 + 路由
│       ├── components/
│       │   ├── KnowledgeMap.js      # 知识图谱可视化
│       │   ├── QuizView.js          # 答题界面
│       │   ├── QuestionCard.js      # 题目卡片组件
│       │   ├── ResultPanel.js       # 结果面板
│       │   └── SettingsPanel.js     # LLM 设置面板
│       └── utils/
│           ├── api.js               # API 请求封装
│           └── katex.js             # KaTeX 渲染工具
└── README.md
```

## 数据库表结构
沿用设计方案中的 4 张表：
1. `dse_knowledge_graph` - 知识图谱拓扑
2. `student_knowledge_states` - 学生能力值 θ + 解锁状态
3. `practice_sessions` - 练习会话
4. `session_questions` - 题目流水记录

## API 端点
| 方法 | 路径 | 功能 |
|------|------|------|
| GET | /api/knowledge-graph | 获取知识图谱及学生解锁状态 |
| POST | /api/sessions | 创建练习会话 |
| GET | /api/sessions/<id>/next-question | 获取下一题 |
| POST | /api/questions/<id>/answer | 提交答案 |
| GET | /api/sessions/<id>/result | 获取会话结果 |
| GET/POST | /api/settings/llm | 获取/更新 LLM 配置 |

## 核心功能
1. **知识图谱视图**: 展示 DAG 依赖关系，已解锁/未解锁状态高亮
2. **自适应出题**: IRT 1PL 模型动态调整难度
3. **即时反馈**: 每题提交后显示答案、陷阱剖析、港式步骤解析
4. **智能分流**: 5 题一组，≥90% 解锁下一知识点
5. **LLM 配置**: 支持自定义 API URL、Key、模型名
6. **降级兜底**: LLM 失败时自动切换预置题库
