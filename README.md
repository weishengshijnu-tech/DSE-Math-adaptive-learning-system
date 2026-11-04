# HKDSE 数学自适应刷题系统 🎓

**HKDSE Math Adaptive Practice System** — 一个开源的香港中学文凭考试（HKDSE）数学自适应练习平台。AI 自动解析真题入库，IRT（项目反应理论）引擎按学生能力动态选题，逐题即时反馈，精确量化每个知识点的掌握度，并按官方 2:3:3:2 难度分布组织题库。

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3-000000?logo=flask)](https://flask.palletsprojects.com/)
[![Vue](https://img.shields.io/badge/Vue-3-4FC08D?logo=vue.js&logoColor=white)](https://vuejs.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![IRT](https://img.shields.io/badge/Engine-IRT%203PL-blueviolet)](#附录a面向数学教师的核心原理与公式精讲latex)

---

## ✨ 核心特性

- **🤖 AI 真题解析**：上传 PDF / 图片 / Markdown / 文本，Vision 模型或 MinerU OCR 自动提取题目、选项、答案、陷阱分析，并标注 DSE 官方四档难度（1浅/2a普通/2b偏难/3深）
- **📊 IRT 自适应引擎**：三参数 Logistic（3PL）模型逐题估计学生能力 θ（无偏的随机梯度更新），按信息量最优难度 b*≈θ−0.31 从题库选题；θ 越高，下一组题越难
- **🎯 即时反馈**：每题提交后立刻显示正确答案、DSE 经典陷阱剖析、港式分步解析（KaTeX 公式渲染）；答案在作答前不会下发到浏览器
- **🗺️ DAG 知识图谱闯关**：23 个知识点（覆盖 DSE 必修全部课题）拓扑排序；所有章节都可自由练习，正式练习正确率 ≥90% 才算「通过」，前置全部通过后继章节标记为「可挑战」
- **📚 内置 DSE 卷二真题**：可从「DSE 统一题库」App 一键导入 2012–2024 年卷二选择题 585 题（中英两版，按界面语言出题），保留 LaTeX 源码、用 MathJax 渲染，难度按全港答对率分档
- **🧪 AI 出题有把关**：题库不够时 AI 现场补题，但未经教师审核的 AI 题只作练习、不计分，并自动进入教师待审队列
- **✏️ 提示词可视化编辑**：所有 AI 提示词在上传页点击展开即可查看修改，即时生效
- **👥 师生双角色**：教师建号/传题/审核/AI 审查查重；学生练习/错题重练/学习报告/排行榜

## 🚀 快速开始

```bash
# 环境要求：Windows 10+ 与 Python 3.10+（安装时勾选 Add to PATH）

# 1. 双击 start.bat —— 自动创建虚拟环境、安装依赖、初始化数据库并启动
#    浏览器自动打开 http://localhost:5001

# 2. 登录
#    教师：admin / admin123（首次登录必须改密码）
#    学生：由教师在「学生管理」中创建（密码至少 8 位，含字母和数字）

# 3. （可选）教师登录后进入「设置」配置 LLM：
#    - 出题模型（文字）：DeepSeek / GPT-4o 等 OpenAI 兼容 API
#    - 图片解析模型（需 Vision）：gpt-4o / gemini-2.0-flash 等

# Linux / macOS 手动启动
cd backend && python -m venv venv && venv/bin/pip install -r requirements.txt
venv/bin/python app.py   # 默认用 waitress 提供服务，端口 5001；开发调试用 FLASK_DEBUG=1
```

### 上线前检查清单

1. 复制 `backend/.env.example` 为 `backend/.env`，填好 `SECRET_KEY`，并把正式网址加进 `CORS_ORIGINS`。
2. 对外开放时设 `HOST=0.0.0.0`，前面放 Nginx / Caddy 等反向代理并启用 HTTPS（Docker 部署用 `backend/Dockerfile`，已是 gunicorn 多进程）。
3. 用 `admin` 登录，按提示修改默认密码；在「学生管理」建学生账号或批量导出密码。
4. 微信登录默认不开放自动注册，要开放请设 `WX_AUTO_REGISTER=1`。
5. 定期备份 `backend/dse_math.db` 和 `backend/uploads/`。

## 📖 使用说明（30 秒上手）

**教师出卷流程**
1. 右上角「上传题目」→ 拖入真题 PDF/图片 → 选 `AI 解析` 或 `MinerU 解析`
2. 在解析结果页核对题目、修正知识点标签与四档难度 → 「一键保存全部」自动过审
3. 「题库管理」可批量 AI 审查（语法/答案/难度）、检测重复题、校验知识点匹配

**学生练习流程**
1. 登录后进入知识图谱 → 任选章节开始练习（默认 5 题）；卡片上的「✓ 已通过 / 可挑战 / 建议先通过 X」是学习路线推荐，不会拦你
2. 逐题作答，每题立即看到对错、陷阱与步骤；θ 能力值随答题动态更新
3. 结算页显示正确率与是否通过；≥90%（至少 3 道计分题）即通过本章并解锁后继章节，<90% 可一键重练错题（重练只作练习，不计分、不判定通过）

> 📚 详细原理请看下方：家长学生通俗版（第1–10章）｜教师数学附录A｜开发者技术附录B。

---

# 给家长和同学的通俗版说明书

> **一句话介绍**：这是一个会“看人出题”的DSE数学刷题系统。它根据你的能力值挑“跳一跳就能够到”的题，能力升了下一组就变难、降了就变易，每做一题都立刻告诉你错在哪，并持续估计你每个知识点的掌握度。

> **给家长**：不用再盲目刷整套卷。系统像一位24小时在线的私教，自动做“体检—开药方—复查”，让孩子在最有效的难度区练习，节省时间，告别“会的反复做、不会的一直错”。

---

## 目录
1. [它和普通刷题有什么不一样？](#1-它和普通刷题有什么不一样)
2. [第一步：老师把真题放进系统](#2-第一步老师把真题放进系统)
3. [第二步：每道题都有"难度标签"](#3-第二步每道题都有难度标签)
4. [第三步：学生做题，系统像"跳高教练"](#4-第三步学生做题系统像跳高教练)
5. [第四步：答对和答错，立刻告诉你为什么](#5-第四步答对和答错立刻告诉你为什么)
6. [第五步：系统怎么算出你的能力？](#6-第五步系统怎么算出你的能力)
7. [第六步：学习路线与“通过”（闯关地图）](#7-第六步学习路线与通过闯关地图)
8. [举个例子：小明做5道题](#8-举个例子小明做5道题)
9. [家长最关心的4个问题](#9-家长最关心的4个问题)
10. [怎么开始用](#10-怎么开始用)

**附录**：
- [附录A：面向数学教师的核心原理与公式精讲（LaTeX）](#附录a面向数学教师的核心原理与公式精讲)
- [附录B：技术说明（开发者向）](#附录b技术说明开发者向)

---

## 1. 它和普通刷题有什么不一样？

| 普通刷题 | 本系统 |
|---|---|
| 大家做同一套卷，简单题浪费时间，难题直接劝退 | **先测水平，再选题**。水平低就先练基础，水平高直接上难题 |
| 做完才对答案，不知道为什么错 | **做一题，讲一题**，立刻用红字标出“DSE经典陷阱” |
| 分数只看对几题 | **算出每个知识点“掌握度”**（如 多项式 52% / 圆 88%），精确到人、到章 |
| 学完一章就跳下一章 | **闯关路线**：本章正式练习正确率≥90%才算“通过”，前置都通过的章节才标记为“可挑战”；想提前练也可以，系统只做推荐 |

> **比喻**：普通刷题像全班一起跑同一个操场；自适应像私教带你做体测后，只让你在“刚好有点喘”的心率区间跑，效果最好。

---

## 2. 第一步：老师把真题放进系统

老师有三种放题方式，都由AI帮忙“读卷子”：

1. **拍照/扫PDF**：把纸质DSE卷子拍照或拖一个PDF进去
2. **粘贴文字**：直接复制Word里的题目文字
3. **MD文件**：整本真题的Markdown

AI会把图片里的字、公式、图形自动认出来，变成标准的四选一题目：题干、A/B/C/D、正确答案、陷阱分析、详细步骤、归属知识点（如 `A-02 一元二次方程`）。

**教师点一下“审核”**，题就正式入库。所有提示词（告诉AI怎么认题的指令）在上传页顶部的 **“AI提示词（点击展开/编辑）”** 里可见可改，改完立刻生效。

> 家长不用管这步。计分的题都是老师审核过的真题/模拟题，或系统内置的 DSE 真题；题库不够时 AI 会现场补题，但这些题在老师审核前只作练习、不计分（题目上会标“練習題・不計分”）。

---

## 3. 第二步：每道题都有“难度标签”

DSE官方把卷子难度按 **2:3:3:2** 分四档，系统完全照搬：

| 标签 | 官方叫法 | 卷子里占比 | 什么样 的题 | 系统里的难度值 `b` |
|---|---|---|---|---|
| **1 浅** Easy | 25-35% | 10题里约2题 | 单步直接算，如 `f(2)=?` `｜a｜=?` | `-1.3` |
| **2a 普通** Moderate | 45-55%中的一半 | 10题里约3题 | 2步、单个知识点，如配方法 | `-0.3` |
| **2b 偏难** Demanding | 45-55%中的一半 | 10题里约3题 | 3步+1个陷阱或跨小概念，如 韦达+判别式 | `0.6` |
| **3 深** Very Demanding | 20-25% | 10题里约2题 | 跨章综合、要构造、双陷阱 | `1.6` |

**谁来打标签？**
1. **AI初标**：上传时AI按上面的定义先打一遍（已写进提示词，例图也给了）。
2. **老师复核**：在「题库管理」可以逐题或批量改档位，也可以让 AI 审查后再改。
3. **实战校准**：学生做得越多，系统越清楚这道题真实有多难——比预期做错得多，`b` 就上调；做对得多，就下调。一道题攒够 `10` 名学生的计分作答后，老师在「题库管理」点一下「實戰校準 b」（也可以让服务器每晚定时跑），校准后的 `b` 就用于选题和计分。原来的难度标签保留不动，题库里两个值并排显示，方便对照。

> 新题在攒够作答之前，`b` 就是它所在档位的固定值，所以档位标得准不准，直接影响选题和能力估计，老师审核时值得多看一眼；之后实测数据会逐步修正它，做的人越多越准。

---

## 4. 第三步：学生做题，系统像“跳高教练”

**教练的逻辑：杆子高度要≈你的起跳高度，才最能看出水平，也最能进步。**

* 系统给每个同学每个章节都记一个分数叫 **能力值 θ**（theta），范围 `-3`（很弱）到 `+3`（很强），新同学都是 `0`（中等水平）。
* 你选 `A-02 一元二次方程 做5题`，系统算出 **最适合你的难度** `b* ≈ θ -0.3`（四选一有25%蒙对，所以杆子要比你低一点点才最准）。
* 然后从老师审核过的题库里挑 **难度最接近 `b*` 的题**。难度一样近的题，先挑真题，再挑“大家最容易错”的（`错次数多`的）；同等条件下随机打乱，所以每次开练不会总是同一批。点“继续练习”时，没做过的题优先。
* 题库不够时，先用系统内置的 DSE 真题补，最后才让 AI 现场出题（AI 题只作练习、不计分）。

**结果**：水平低的同学不会一上来就被压轴题打击，水平高的也不会在送分题上浪费时间。

> 注意：一组题是开练时一次选好的。你在这组里答对答错会立刻改变 θ，但要到**下一组**才会按新的 θ 选题（“每答一题再选下一题”的逐题自适应还在开发中）。

---

## 5. 第四步：答对和答错，立刻告诉你为什么

* **答对**：弹出“回答正确！” + 本题要考的陷阱（如“判别式漏等号”） + 港式标准步骤（KaTeX公式同步渲染，不会闪）。
* **答错**：红字标出 **你的答案 vs 正确答案**，同样给出陷阱和步骤，并把这题的“错次数”加一。
* **每题只算第一次作答**，提交后不能改答案；答案和解析也只在你提交之后才发给浏览器，没法提前偷看。

> 孩子不需要等老师批改，当场就能改错。

---

## 6. 第五步：系统怎么算出你的能力？

不用看公式，记住三条直觉：

**① 简单题答错，扣分多；远超水平的难题答对，加分不会更多。**
* 你 `θ=0` 做一道 `b=0` 的中等题，答对 `+0.12`，答错 `-0.20`（四选一能蒙对，所以答错比答对更说明问题）。
* 同样 `θ=0`，一道 `b=-1.3` 的送分题答错，扣 `-0.31`，扣得最重。
* 一道 `b=1.6` 的压轴题答对，只加 `+0.11`：远超你水平的题答对，有不小可能是蒙的，所以奖励反而略少于中等题。

**② 越做越稳，但永远跟得上进步。**
* 刚开始每题改动大（步长 `K=0.4`）；做到 `10题` 约 `0.22`，约 `20题` 后降到 `0.15` 就不再变小——分数不会一题就大起大落，也不会“定死”，你真的进步了，θ 会继续往上走。

**③ 掌握度就是“预估能对多少”。**
```
掌握度 = 100 / (1 + e^{-θ})       （不靠蒙、做对一道中等题的把握）
θ=0 → 50%  θ=1 →73%  θ=2 →88%  θ=-1.3 →21%
```
家长看掌握度就行，`θ` 是给机器算的。某章还没做过计分题时，掌握度显示 `0%`（表示“还没测”）。

**每做一题，系统都在心里算：**
```
我原来以为你能对这题的概率是 P（已包含 25% 蒙对的可能）
你实际答对是 1 / 答错是 0
新能力 = 旧能力 + 步长 × (实际 - P) × 「这题有多少是真会、不是蒙的」
```
最后那个系数来自 3PL 模型本身：题越是远超你水平，答对越可能是蒙的，系数越小。这样算出来的能力值**不偏高也不偏低**：长期做题，θ 会收敛到你的真实水平。

**一节做完，系统还会用你在这章的全部作答“批量复盘”一次**（MAP 估计），给出 `θ前后/增益/标准误 SE` 和下一组建议难度。`SE` 越小越可信：`<0.35` 高可信、`>0.6` 还需多练；一般要在同一章做上四五十道题，SE 才会降到 0.35 以下。

---

## 7. 第六步：学习路线与“通过”（闯关地图）

所有23章按 **有向无环图 DAG** 排好依赖，例如：

* `A-01 多项式` 无前置 → `A-02 一元二次方程` 需 `A-01` → `A-03 数列` 需 `A-02`
* `G-01 直线` **和** `A-02` 都通过，才解锁 `G-02 圆`

**每张章节卡片有一个徽章**：

| 徽章 | 意思 |
|---|---|
| `✓ 已通过` | 你在这章的正式练习中达标过 |
| `可挑战` | 前置章节全部通过（或本章没有前置），推荐现在练 |
| `建议先通过 X` | 还有前置没通过；**照样可以点进去练**，只是不推荐 |

**怎样算“通过”**（三条同时满足）：
1. 是**正式练习**——“重新练习错题”不算，因为你刚看过答案；
2. 这组至少有 **3 道计分题**（未经老师审核的 AI 题不计分）；
3. 计分题正确率 **≥90%**（没作答的题按错算）。

通过后，前置已全部通过的后继章节会自动变成“可挑战”，结算页会写明“已解锁：A-02, A-04”。没通过就继续练或重练错题，系统下一组会按你更新后的 θ 选题。老师后台可见每章 `掌握度/SE/已做题数`。

---

## 8. 举个例子：小明做5道题

小明第一次练 `A-02`，初始 `θ=0.0`，系统算 `b*=-0.31`。题库里 `2a 普通`（`b=-0.3`）的题只有 3 道，于是先挑这 3 道，再补 2 道离 `b*` 次近的 `2b 偏难`（`b=0.6`）：

| 题 | 难度 | 陷阱 | 小明 | 系统原来以为他对的概率 P | 结果 | θ变化 |
|---|---|---|---|---|---|---|
| 1 | 2a 普通 `-0.3` | 配方忘开方 | ✅ | 68% | 符合预期 | `0.00→0.11` |
| 2 | 2a 普通 `-0.3` | 判别式漏等号 | ✅ | 70% | 符合 | `0.11→0.20` |
| 3 | 2a 普通 `-0.3` | 韦达符号错 | ❌ | 72% | 比预期差，扣得多 | `0.20→-0.01` |
| 4 | 2b 偏难 `0.6` | 韦达+判别式 | ✅ | 51% | 超预期 | `-0.01→0.10` |
| 5 | 2b 偏难 `0.6` | 移项漏变号 | ❌ | 53% | 略差 | `0.10→-0.02` |

结算：`3/5=60% <90%` → **未通过**，`θ 0→-0.02，掌握度 50%，SE≈0.77`（只做了5题，还不可信），下一组仍推 `b≈-0.3` 的中等题。

若小明 `5/5=100%`：`θ 0→0.49，掌握度 62%` → **通过 A-02**，`A-03` 自动变成“可挑战”（`A-04` 只依赖 `A-01`，A-01 通过时就已解锁）；下一组 `b*≈0.18`，挑战更难。复盘的 MAP 估计给出 `θ≈0.98`——只凭5题时批量估计比逐题更新更“敢”，题做多了两者会靠拢。

---

## 9. 家长最关心的4个问题

**Q1：AI打的难度准吗？** 不一定，所以要老师审核时把关。一道题有 `10` 名学生做过后，就能用实测数据校准 `b`（老师一键或定时运行），做的人越多越准；校准值附带 `SE`，`SE` 越小越可信。AI 现场出的题在老师审核前不计分，不会影响孩子的能力值和通过判定。

**Q2：会不会越做越难，孩子受挫？** 不会。杆子永远比你低一点点（`b*≈θ-0.3`），这组答错多了 θ 下降，下一组就自动变易，保证在“最近发展区”。

**Q3：猜对算分吗？** 模型知道四选一有 `25%` 能蒙对：远超水平的难题答对，加分很少；会的题答错，扣分很重。长期看，靠蒙拿不到高能力值。

**Q4：题会重复吗？** 会。题库每章的题有限（内置题库每章只有 3–5 道），会反复出现。点“继续练习”时没做过的题优先；同等条件下随机打乱。建议老师多上传真题，题越多重复越少。

---

## 10. 怎么开始用

**学生/家长**：浏览器打开 `http://localhost:5001`，用老师给的账号登录（如 `test01 / test123`），建议从标着“可挑战”的章节开始，点 `开始练习` 选 `5题` 即可。

**教师**：`admin / admin123` 登录→右上 `上传题目`（页顶可展开改AI提示词）→ `题库管理` 审核/改难度四档→ `学生管理` 建号。

**备份**：拷 `backend/dse_math.db` 和 `backend/uploads/` 即可；换电脑整文件夹拷走，双击 `start.bat` 自动重建环境。

> 技术细节与公式、数据库表、API 定位见旧版 `HKDSE 數學自適應刷題系統設計方案.html` 与本文件 `git` 历史，仅供研发查阅。

---

## 附录A：面向数学教师的核心原理与公式精讲（LaTeX）

> 本附录用教师熟悉的语言，把上一章“跳高教练”的直觉翻译成可复现的数学与代码定位，便于备课、命题与教研复盘。

### A1. 能力与难度的数学定义

**能力 `θ`（theta）**：学生对某知识点（如 `A-02 一元二次方程`）的潜在特质，`θ∈[-3,3]`，`θ=0` 为年级均值，`±1` 约差/优于 `73%` 同龄人。`backend/models.py:94 StudentKnowledgeState.theta_ability` 按 `student_id × knowledge_code` 独立存储（存原始浮点值，只在接口输出时保留两位小数）。

**难度 `b`**：题目使 `50%（1PL）` 或 `62.5%（3PL四选一）` 学生答对所需的 `θ`。`UserQuestion.difficulty_b` `models.py:162` 四档锚（实战校准值另存 `difficulty_b_calibrated`，见 A4）：

| DSE官方 | 系统标签 | 占比 `2:3:3:2` | `b` | 典型特征 |
|---|---|---|---|---|
| 1 浅 Easy | 25-35% | `easy` | `-1.3` | 单步直代（`f(2)=`、`\|a\|=`）|
| 2a 普通 Moderate | 45-55% 共 | `moderate` | `-0.3` | 2步单一知识（配方、求中位数）|
| 2b 偏难 Demanding | 45-55% 共 | `demanding` | `0.6` | 3步+1陷阱或小跨概念（韦达+判别式）|
| 3 深 Very demanding | 20-25% | `very_demanding` | `1.6` | 跨章综合、需构造、双陷阱 |

`app.py:45 DIFFICULTY_TO_B`，`B_TO_DIFFICULTY` 反查。内置静态题库的题没有档位标签，按 `moderate`（`b=-0.3`）处理。全卷10题约 `2/3/3/2` 题。

**区分度 `a≈1`、猜测率 `c=0.25`**（DSE四选一）固定，特殊题可在题目 JSON 里覆写 `discrimination / guessing`（`app.py _question_params`，`c` 限制在 `[0, 0.35]`）。

### A2. 核心公式（LaTeX 渲染，含背景）

#### 公式1：项目特征曲线 ICC（三参数 Logistic 模型）`adaptive_engine.py:42 get_expected_score`

$$P(\theta \mid b,a,c) \;=\; c \;+\; (1-c)\cdot\frac{1}{1+e^{-a(\theta-b)}}$$

**背景**：源自 Rasch（1960）单参数模型与 Birnbaum（1968）三参数扩展。Logistic 曲线是正态累积分布 $\Phi$ 的优良近似（计算便宜、可导），"答对概率随能力单调上升"符合测量学直觉。其中 $e^{a(\theta-b)}$ 是**优势比（odds）**：能力每高出难度 $1$ 个单位，答对几率乘以 $e^a≈2.72$ 倍。$c$ 是 Lord（1959）为选择题引入的下渐近线——完全不会的人靠猜也有 $c=25\%$ 命中率。

*例：$\theta=0,\ b=0,\ c=0.25,\ a=1 \Rightarrow P=0.25+0.75\times\tfrac12=0.625$。*

#### 公式2：掌握度换算 `adaptive_engine.py:283 get_mastery`

$$\text{mastery} = 100 \cdot \frac{P(\theta \mid b{=}0,a{=}1,c)-c}{1-c} = \frac{100}{1+e^{-\theta}}$$

**背景**：掌握度取的是同一个 3PL 模型中"真会"的部分——去掉猜测下限后的 Logistic 项，在参考题 $b=0,a=1$ 处求值，因此与能力更新所用模型口径一致，又能把抽象的 $\theta$ 映射到家长可读的百分制。某章尚无计分作答时显示 $0$（未测），而不是先验对应的 $50\%$。这是 Rasch 测验中 "logit → percent correct" 的标准做法；$\theta$ 与掌握度是对数关系——从 50% 升到 73% 与从 88% 升到 95% 需要同样的 $\Delta\theta=1$。

| $\theta$ | -1.3 | -0.3 | 0 | 0.6 | 1.6 |
|---|---|---|---|---|---|
| 掌握度 | 21% | 43% | **50%** | 64% | 83% |

#### 公式3：Fisher 信息量与标准误 `adaptive_engine.py:67 get_information` `106 get_standard_error_from_items`

$$I(\theta;b,a,c) = \frac{a^2\,(P-c)^2\,(1-P)}{(1-c)^2\,P}\qquad\xrightarrow{\ c=0\ }\qquad I = a^2 P(1-P)$$

$$SE(\theta) = \frac{1}{\sqrt{\,\sum_{i} I_i(\theta) + \tfrac{1}{\sigma^2_{\text{prior}}}\,}},\qquad \sigma_{\text{prior}}=1$$

求和遍及该生在本章的**全部计分作答**（重练与未审核 AI 题不计）。3PL（$c=0.25$）下单题信息量最多约 $0.15$，所以要做到约 $45$ 题，$SE$ 才能降到 $0.35$。

**背景**：信息量出自 Fisher（1922）极大似然理论——它度量"这道题能把 $\theta$ 估计得多准"，且 $SE=1/\sqrt{I}$ 是 MLE 的经典性质（Cramér–Rao 下界）。$I=P(1-P)$ 在 $P=\tfrac12$ 处最大，意味着**难度恰好等于能力的题提供最多信息**；这就是自适应测验（CAT，Lord 1971 提出、如今 GRE/托福在用）选题策略的理论根基。分母中的先验精度项来自贝叶斯后验信息合并。

*推论：3PL 下最优难度并非 $b^*=\theta$，而是 $b^*=\theta-\tfrac{\ln(L^*/(1-L^*))}{a}\approx \theta-0.31$，其中 $L^*=\dfrac{1-4c+\sqrt{1+8c}}{4(1-c)}$ `adaptive_engine.py:257 get_next_difficulty`。*

#### 公式4：逐题能力更新（3PL 对数似然的随机梯度）`adaptive_engine.py:122 update_theta`

$$\underbrace{K_{\text{eff}}}_{\text{步长}} = \max\!\Big(K_{\min},\ \frac{K}{1+0.08\cdot n}\Big),\qquad K=0.4,\ K_{\min}=0.15$$

$$\theta' \;=\; \theta + K_{\text{eff}}\cdot\underbrace{a\,(X-P)\,\frac{P-c}{(1-c)\,P}}_{\partial \ln L/\partial\theta\ \text{(3PL score)}}\qquad\xrightarrow{\ c=0\ }\qquad \theta+K_{\text{eff}}\,a\,(X-P)$$

$n$ 为该生本章此前的计分作答数；$\theta'$ 截断到 $[-3,3]$，不做逐步四舍五入（否则小步长会被抹成 $0$）。

**背景**：方括号项是 3PL 对数似然对 $\theta$ 的导数（score function），所以该更新是对 $\theta$ 的**一步随机梯度上升**，与 Elo 等级分（1959）同源——"实际减预期"驱动修正。因子 $\frac{P-c}{(1-c)P}$ 是"答对中真会的比例"：远超水平的题答对（$P\to c$）几乎不加分。score 在真实 $\theta$ 处期望为零，所以估计**无偏**：模拟 300 题后，真实 $\theta=\pm1$ 时估计均值为 $1.00/-0.99$（旧版的"答对乘 $(1-c)$、答错不乘"会系统性偏低，同一模拟只得 $0.2\sim0.5$）。步长先按 Robbins-Monro（1951）衰减以快速定位，再以 $K_{\min}$ 托底——学习场景下能力本身在增长，估计必须持续跟踪，不能冻结。

*教师直觉（$\theta=0$ 首题）：中等题 $b=0$ 答对 $+0.12$、答错 $-0.20$；送分题 $b=-1.3$ 答错 $-0.31$；压轴题 $b=1.6$ 答对只 $+0.11$。约 20 题后步长固定为 $0.15$。*

#### 公式5：批量复盘 —— 后验众数估计（MAP）`adaptive_engine.py:164 estimate_theta_map`

$$\hat{\theta}_{MAP} \;=\; \arg\max_\theta \Big[\sum_i X_i\ln P_i+(1-X_i)\ln(1-P_i)\Big]\;-\;\frac{(\theta-\mu_0)^2}{2\sigma_0^2}$$

用 Newton–Raphson 迭代求解：$\theta_{k+1}=\theta_k-\dfrac{\ell'(\theta_k)}{\ell''(\theta_k)}$。

**背景**：方括号内是 $n$ 道题的伯努利对数似然（Birnbaum 的联合极大似然 JMLE 思想），第二项是高斯先验的对数密度。相比逐题 SGD，批量 MAP 用全部作答一次性求解，是标准的 IRT 报告方法（通常 3~5 轮迭代收敛）；其曲率 $-\ell''$ 直接给出报告用标准误。结算时用该生本章的全部计分作答求解，结果作为 `map_theta` 返回供参考，存储的 $\theta$ 仍是逐题更新值。

#### 公式6：会话判定与通过 `adaptive_engine.py:295 evaluate_session` `app.py:973 complete_session`

$$\text{accuracy}=\frac{\text{计分题答对数}}{\text{计分题总数}}\;\Rightarrow\;
\begin{cases}
\ge 90\% & \texttt{EXCELLENT}\\
70{-}89\%\ \text{且}\ \Delta\theta>0.3 & \texttt{GOOD}\\
\text{其余} & \texttt{NEEDS\_PRACTICE}
\end{cases}$$

**通过（`passed`）** 另需三条同时成立：会话为正式练习（`session_type=normal`，错题重练不算）、计分题 $\ge 3$ 道（`MIN_SCORED_FOR_PASS`，全靠猜中 3 题的概率约 $1.6\%$）、上式 $\ge 90\%$（未作答按错）。通过则 `is_passed=True`，并对每个子节点用 `knowledge_graph.py:177 can_unlock(code, passed_set)` 检查**全部父节点已通过**，满足者列入 `unlocked_next`。"已解锁"不再单独存储为权威状态，而是由前置通过情况实时算出（`missing_prereqs` 为空即解锁）；所有章节都可自由练习，解锁只作推荐。

### A3. 选题与推荐的数学

建卷时 `app.py:601 _rank_bank_questions`：已审核题库先随机打乱，再按以下键稳定排序，取前 $N$ 道：

$$\big(\ \text{已见过}_i\ (\text{仅继续练习模式}),\ \ |b_i-b^*|,\ \ \text{非真题}_i,\ \ -\text{times\_wrong}_i\ \big),\qquad b^*=\theta-0.31$$

不足 $N$ 道时依次用内置静态题库（按 `moderate` 计）和 AI 现场生成补足；AI 题标记 `unreviewed`，不计分。

**背景**：$|b-b^*|$ 最小即 3PL 下信息量最大，这是 CAT 文献中的 *maximum information item selection*（Lord 1980）；"错次数多"作末级排序，让易错题多出现。**局限**：一组题在建卷时一次选定，组内作答只更新 $\theta$，不改变本组剩余题目（逐题自适应开发中）；未校准的题 $b$ 只有 4 个锚点取值，组内题目往往同档。

### A4. 题参实战校准（让 $b$ 越用越准）

实现：`app.py calibrate_question_difficulty()` + `adaptive_engine.py estimate_b_map()`。对每道已审核题，把每名作答者的能力固定为其**答这题之前**的 $\theta_i$（作答时存入 `session_questions.theta_before`；该列出现之前的旧作答回退到会话的 `initial_theta`），在 3PL（题目自身的 $a,c$，默认 $a=1,\ c=0.25$）下求 $b$ 的 MAP 估计：

$$\hat b=\arg\max_b\ \sum_i\big[X_i\ln P_i+(1-X_i)\ln(1-P_i)\big]-\frac{(b-b_0)^2}{2\cdot 0.5^2},\qquad P_i=c+\frac{1-c}{1+e^{-a(\theta_i-b)}}$$

先验均值 $b_0$ 是题目的锚点 `difficulty_b`（四档锚点，或老师手设的值），SD $=0.5$：相邻两档相差约 $1$，标签要错一档，需要足够多的作答才能推翻。

- **计入哪些作答**：只计**计分**作答——排除重练会话（`session_type='retry'`）、未审核 AI 题（`unreviewed`）和教师账号；同一学生同一题只取**首次**作答（之后已看过答案和解析）。$n$ 即作答学生数。
- **阈值**：$n\ge10$ 才写回 `difficulty_b_calibrated`（同时记录 `calibration_se`、`calibration_n`）；不足时为空，继续用锚点。
- **不改标签**：`difficulty_level` 和锚点 `difficulty_b` 保持不变；选题（`_rank_bank_questions`）和建卷时写入 `question_difficulty`（作答更新 $\theta$ 所用的 $b$）都优先取校准值。
- **每次全量重算**：每次都以锚点为先验、用全部作答从头估计，重复运行结果相同，不会累积漂移。
- **触发**：教师在「题库管理」点「實戰校準 b」（筛选了知识点时只校准该章），或定时运行 `cd backend && flask --app app calibrate-difficulty`（如 cron 每晚一次）。

**精度量级**：$c=0.25$ 时单次作答的信息量最多约 $0.15$，而先验精度为 $1/0.5^2=4$，所以刚满 $10$ 人时估计仍明显向锚点收缩；按 `test_system.py` 测试 18 的模拟，$100$ 次作答后平均误差约 $0.35$，$300$ 次约 $0.15$。题库管理同时显示校准值的 `SE`，可据此判断可信度。

**背景**：这是固定能力下的单题贝叶斯标定（item calibration with fixed abilities）。严格做法是人、题参数联合估计的 Marginal MLE（Bock & Aitkin 1981），需要更大的样本和离线批处理；固定 $\theta$ + 锚点先验在题库冷启动阶段更稳健。

**`times_wrong`** 只是全局累计错误次数（不是错误率），仍仅用于选题的末级排序；校准用的是上面的 MAP 估计。

### A5. 教师复盘用例（小明 `A-02` 5题，$\theta_0=0$，$b^*=-0.31$，$c=0.25$）

题库中 `moderate` 只有 3 道，按 A3 排序选出 $b=[-0.3,-0.3,-0.3,0.6,0.6]$：

| 题 | 档位 $b$ | $P(\theta_t,b)$ | 作答 | score $\partial\ln L/\partial\theta$ | $K_{\text{eff}}$ | $\theta'$ | SE |
|---|---|---|---|---|---|---|---|
| 1 Moderate | $-0.3$ | $P(0,-0.3)=0.68$ | ✅ | $+0.27$ | 0.40 | $0.11$ | 0.93 |
| 2 Moderate | $-0.3$ | $P(0.11,-0.3)=0.70$ | ✅ | $+0.26$ | 0.37 | $0.20$ | 0.88 |
| 3 Moderate | $-0.3$ | $P(0.20,-0.3)=0.72$ | ❌ | $-0.62$ | 0.34 | $-0.01$ | 0.83 |
| 4 Demanding | $0.6$ | $P(-0.01,0.6)=0.51$ | ✅ | $+0.33$ | 0.32 | $0.10$ | 0.79 |
| 5 Demanding | $0.6$ | $P(0.10,0.6)=0.53$ | ❌ | $-0.38$ | 0.30 | $-0.02$ | 0.77 |

结算 $3/5=60\%\to$ `NEEDS_PRACTICE`，未通过；MAP $-0.03$，下组 $b^*\approx-0.33$。若 $5/5$：$\theta:0\to0.49$、mastery $62\%$、SE $0.76$、MAP $0.98$、`EXCELLENT` 且通过，`A-03` 解锁，下组 $b^*\approx0.18$。

> **给教研的启示**：$\theta$ 增长靠的不是"多做"，而是多做 **"$b\approx\theta-0.3$ 且做对"** 的题；$SE$ 决定掌握度是否可信——5 题一组时 $SE$ 仍在 $0.75$ 左右，解读百分比前请让学生在同一章累积足够题量。

---

> 代码锚点：`adaptive_engine.py:42/67/106/122/164/257/283/295` `models.py:94/116/162` `app.py:45/57/508/601/632/864/973/1099` `prompt_defaults.py:150 REVIEW_SYSTEM_ZH`。

---

## 附录B：技术说明（开发者向）

### B1. 技术栈与架构

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | Python 3.10+ / Flask 3 / Flask-SQLAlchemy / Flask-CORS | 单体 `backend/app.py`（约3900行），无蓝图，路由即模块 |
| 数据库 | SQLite（默认 `dse_math.db`）/ PostgreSQL（`DATABASE_URL` 可切换） | `_uuid_column()` 兼容两种方言的 UUID 主键 |
| ORM 迁移 | 无 Alembic；启动时 `_migrate_users()` 幂等 `PRAGMA table_info` + `ALTER TABLE` 补列 | 新增列需在此登记 |
| 前端 | Vue 3 (Options API, 全局构建) + 原生 JS 组件 + KaTeX auto-render | 无打包器，`frontend/index.html` 直接 `<script>` 引入 |
| AI | OpenAI 兼容 Chat API（DeepSeek/GPT-4o/Gemini 等）；Vision 模型解析图片，文字模型解析 Markdown | 双通道设置分离：`ImageParseLLMSettings`(Vision) vs `LLMSettings`(文字) |
| OCR | MinerU 在线/本地 API（可选） | PDF→Markdown→LLM 结构化两段式 |
| PDF 处理 | PyMuPDF(fitz) 按 200dpi 渲染每页 PNG | `POST /api/upload/image` 自动转换 |
| 鉴权 | Bearer token；数据库表 `auth_tokens` 只存 SHA-256，默认 7 天滑动过期 | 重启不失效、多进程共享；注销 / 改密码 / 重置密码 / 删除账号即吊销 |
| 密码 | werkzeug `generate_password_hash`（scrypt/pbkdf2） | 默认教师 `admin/admin123` |

```
浏览器 ──HTTP──> Flask(5001) ──SQLAlchemy──> SQLite
                     │
                     ├─ requests ──> Vision LLM / 文字 LLM / MinerU
                     └─ static_folder=../frontend 直接托管 Vue SPA
```

### B2. 目录结构（逐项标注：📦数据 / 🗑️缓存可删 / ⚙️代码 / 📄文档）

```
DSE刷题系统/
├── backend/                        ⚙️ 后端代码
│   ├── app.py                      # 全部路由 + 业务逻辑 + 启动迁移（约3900行）
│   ├── models.py                   # SQLAlchemy 11表模型 + 四档难度映射 + 插入事件钩子
│   ├── adaptive_engine.py          # IRT 引擎：ICC/信息量/SGD更新/MAP/最优难度/会话判定
│   ├── llm_service.py              # LLM 封装：出题/AI审题/查重/标签校验/Vision解析/MD解析(SSE)
│   ├── prompt_defaults.py          # 默认提示词 vision/markdown/review × zh/en
│   ├── knowledge_graph.py          # 23节点 DAG：拓扑排序/can_unlock/get_children
│   ├── import_unified_bank.py      # 从「DSE 统一题库」App 导入卷二真题（LaTeX 源 + 配图 + TikZ→SVG）
│   ├── question_bank.py            # 内置静态兜底题库
│   ├── seed_db.py                  # 首次初始化种子脚本
│   ├── test_system.py              # 17个端到端用例（import 前强制指向临时 SQLite，不碰 dse_math.db）
│   ├── requirements.txt            # Python 依赖清单
│   ├── Dockerfile / .dockerignore  # 容器化部署（可选）
│   │
│   ├── dse_math.db                 📦 数据库（唯一数据文件，备份对象，不入Git）
│   │      ├─ user_questions        →   题目数据库（教师上传的题库+四档难度）
│   │      ├─ users / student_knowledge_states / practice_sessions / session_questions
│   │      │                        →   用户数据库（账号、能力θ、练习记录、答题流水）
│   │      └─ parse_cache           →   缓存表（AI解析结果，按文件SHA256去重）
│   │
│   ├── uploads/                    🗑️ 题目图片缓存（457个PNG/JPG，与DB中image_filenames对应；
│   │                                   删除后旧题图片失效；PDF转的页图可由原PDF重新生成。不入Git）
│   └── .env                        🔑 本地密钥（SECRET_KEY；不入Git）
│
├── frontend/                       ⚙️ 前端（免构建 Vue3 SPA）
│   ├── index.html / css/style.css
│   └── js/
│       ├── app.js                  # 根组件、视图切换、会话状态机
│       ├── utils/                  # api.js(全部接口) i18n.js(双语) katex-render.js(公式)
│       ├── components/             # KnowledgeMap QuizView ResultPanel DashboardPanel
│       │                           # UploadPanel QuestionBank SettingsPanel LoginView ImageViewer
│       └── lib/                    # vue/katex/auto-render 第三方库（本地化，离线可用）
│
├── venv/                           🗑️ Python 虚拟环境（约115MB；start.bat 可自动重建；不入Git）
├── docs/superpowers/specs/         📄 设计文档（系统设计spec）
├── HKDSE...設計方案.html           📄 初版设计方案存档（DDL/Prompt规范）
├── start.bat                       ⚙️ Windows 一键启动（建venv→装依赖→迁移→起服务）
├── package.bat / package.ps1       ⚙️ 打包分发脚本
├── .gitignore                      # 排除规则（含中文注释说明每条为何排除）
├── LICENSE                         # MIT + HKEAA版权附加条款
└── README.md                       # 本文档
```

#### 数据三类速查

| 类别 | 位置 | 内容 | 能否删除 |
|---|---|---|---|
| **题目数据库** | `backend/dse_math.db` 表 `user_questions` | 教师上传的全部题目（题干/选项/答案/陷阱/步骤/知识点/难度b） | ❌ 备份对象 |
| **用户数据库** | 同库 表 `users` `student_knowledge_states` `practice_sessions` `session_questions` | 账号密码哈希、每生每章能力θ与解锁状态、练习会话与逐题作答流水 | ❌ 备份对象 |
| **缓存** | `backend/uploads/`（图片）、同库表 `parse_cache`（解析结果） | 上传图/PDF渲染页、按SHA256去重的AI解析输出 | ✅ 可删（代价：旧题图片丢失、首次重复解析变慢） |
| **环境** | `venv/` | Python依赖安装产物 | ✅ 可删，`start.bat` 自动重建 |

> 换机迁移 = 拷贝整个文件夹；最小迁移 = `dse_math.db` + `uploads/` + 代码目录。

### B3. 数据模型（11 张表）

| 表 | 关键列 | 职责 |
|---|---|---|
| `users` | role(student/teacher), wx_openid | 【用户】账号 |
| `student_knowledge_states` | PK(student_id,knowledge_code), **theta_ability**, **is_passed**, is_unlocked(冗余快照) | 【用户】每生每章能力与通过状态；解锁由前置 is_passed 实时计算 |
| `practice_sessions` | UUID pk, target_difficulty, **initial_theta**(快照), **session_type**(normal/retry), total_questions(实际出题数), correct_count | 【用户】一次练习 |
| `session_questions` | order_index, **question_difficulty**(逐题b), raw_ai_json(JSON，未审核 AI 题带 `unreviewed`), student_answer/is_correct（只记首次作答）, theta_before(答题前θ，校准用) | 【用户】会话内逐题流水 |
| `user_questions` | raw_ai_json, knowledge_code FK, exam_year/question_number/source_label, is_approved, question_type(真題/模擬題/AI題), **difficulty_level/difficulty_b**(四档2:3:3:2 标签与锚点), **difficulty_b_calibrated**/calibration_n/calibration_se(实战校准), times_wrong | 【题库】教师题库 |
| `dse_knowledge_graph` | code PK(A-01..M-01), parent_code | 【静态】DAG 参考表 |
| `llm_settings` / `image_parse_llm_settings` / `mineru_settings` | api_url/api_key/model_name | 【配置】三组独立凭据 |
| `prompt_settings` | vision/markdown/review × zh/en 六个 TEXT 列 | 【配置】可编辑提示词 |
| `parse_cache` | file_hash(SHA256)+parse_method 唯一命中 | 【缓存】解析结果，`PARSE_CACHE_VERSION=3` 控制失效 |

**难度自动归一钩子**：`models.py` 对 `UserQuestion.before_insert` 挂事件监听——从 `raw_ai_json.difficulty(_level/_b)` 归一化为四档并回写 JSON，保证任何入库路径难度一致。

### B4. 核心 API 一览

| 方法 & 路径 | 权限 | 功能 |
|---|---|---|
| `POST /api/auth/login` · `/wx-login` · `GET /profile` | 公开/微信 | 登录换 token |
| `GET/POST/DELETE /api/auth/students[...]` | teacher | 学生 CRUD、重置密码、导出CSV（密码全重置）|
| `GET /api/knowledge-graph?student_id=` | auth | 23章 + theta/mastery/se/confidence/answered_count + is_passed/is_unlocked/missing_prereqs（SE 按本章全部计分作答求和）|
| `POST /api/sessions` `{knowledge_code,count,mode}` | auth | 建卷：`target_b=get_next_difficulty(θ,1,0.25)`；选题：已审核题库按 \|b−b*\| 排序 → 静态题库 → AI 生成（不计分，同时存入教师待审队列）；任意章节可练 |
| `GET /api/sessions/<id>/questions` | 属主 | 取题；**未作答的题不含** correct_answer/hkdse_trap/solution；每题带 `scored` |
| `POST /api/questions/<id>/answer` `{answer}` | 属主 | 只记首次作答（重复提交返回 `already_answered`，θ 不变；已结束会话 409）→ 计分题才 `update_theta` 与 times_wrong++ → 返回 new_theta/gain/se/mastery/scored |
| `POST /api/sessions/<id>/complete` | 属主 | 计分题正确率 → evaluate_session → 判定 `passed`/`pass_blocked_reason`（retry / too_few_scored / below_threshold）→ 通过时置 is_passed 并返回 `unlocked_next`；附本章全历史 MAP |
| `POST /api/sessions/<id>/retry-wrong` | 属主 | 错题重组新会话（`session_type=retry`：只练习，不更新 θ、不判定通过）|
| `POST /api/questions/upload` | teacher | Vision 直解图片/PDF→UserQuestion（file_hash 缓存）|
| `POST /api/questions/upload-mineru-stream` / `-md-stream` / `extract-from-text` | teacher | SSE 流式：MinerU转换→LLM抽取（progress/raw_output/done/error 事件）|
| `GET/POST /api/settings/prompts[+/defaults/reset]` | 读auth/写teacher | 提示词查看编辑（上传页可视化）|
| `GET/POST /api/user-questions` + `/batch` + `/review` + `/batch-review(SSE)` | teacher | 题库CRUD/批量审核删除改标/AI审查（四档难度回填）|
| `POST /api/user-questions/detect-duplicates` / `check-topic-match` (SSE) | teacher | LLM 查重（滑动窗口15题）/标签匹配校验 |
| `POST /api/user-questions/calibrate` `{knowledge_code?}` | teacher | 按计分作答 MAP 校准已审核题的 `b`（≥10 名学生才写回）；定时任务用 `flask --app app calibrate-difficulty` |
| `GET /api/dashboard` · `/leaderboard` | auth | 个人报告 / 排行榜 |

鉴权中间件：`@app.before_request` 解析 `Authorization: Bearer` 注入 `g.user`；装饰器 `@require_auth` / `@require_teacher`。

### B5. 关键流程时序

**建卷选题**（`app.py create_session`）：
```
读state(theta) → b*=θ-0.31 → PracticeSession(initial_theta快照, session_type=normal)
→ Step1 已审核 UserQuestion：shuffle 后按 (已见, |b-b*|, 非真題, -times_wrong) 排序取前N
→ Step2 QUESTION_BANK 静态题补足（b 按 moderate=-0.3）
→ Step3 LLM.generate_questions(difficulty=b*, examples=随机3道真題) 补足
        → 标记 unreviewed（不计分）+ 存为 is_approved=False 的 UserQuestion（归属首个教师）
→ SessionQuestion(question_difficulty=q.difficulty_b) 逐题b落库 → total_questions=实际题数
```

**作答更新**（`submit_answer`）：
```
会话已结束? → 409
原子 UPDATE ... WHERE student_answer IS NULL（抢不到 → 返回已存结果，θ 不变）
→ 计分题: n=本章此前计分作答数 → update_theta(θ,b,X,a,c,n) → times_wrong++
→ SE=Σ本章计分题信息量 → commit → 返回{new_theta,gain,expected_p,se,mastery,scored}
```

**结算解锁**（`complete_session`）：
```
status=COMPLETED → 计分题正确率 → MAP(本章全部计分作答) → evaluate_session(acc, θ_before=initial_theta, SE)
→ normal 且 计分题≥3 且 ≥90%: is_passed=True → get_children(code) ∩ can_unlock(all parents passed) → unlocked_next
→ 返回 passed/pass_blocked_reason/map_theta/map_se/mastery/next_difficulty/unlocked_next
```

### B6. SSE 流式协议

上传长任务统一走 Server-Sent Events（`mimetype=text/event-stream`）：

```
event: progress\ndata: 已處理 3/10 個片段...\n\n
event: raw_output\ndata: {"type":"mineru_md","content":"..."}\n\n
event: done\ndata: {"questions":[...]}\n\n      ← 最终JSON
event: error\ndata: 具体错误\n\n
```
前端 `_parseSSEStream()`（UploadPanel.js）逐块 read() 解析。LLM 调用内置 429/5xx 指数退避×3 重试、finish_reason=length 截断检测、reasoning_content 兜底。

### B7. 提示词体系

三族提示词（zh/en 各一）：`VISION_SYSTEM`（图片直解）、`MARKDOWN_SYSTEM`（OCR文本）、`REVIEW_SYSTEM`（审题+DSE四档难度 2:3:3:2）。默认值在 `prompt_defaults.py`，运行时可经 `prompt_settings` 表覆盖——读取链路 `_get_effective_prompt(type,lang)`：DB非空则DB，否则默认。上传页顶部卡片可视化编辑，改动即时生效（无需重启）。所有解析类提示词强制：多题全提、KaTeX语法（禁Unicode数学符号、禁`\)`）、`difficulty` 四档枚举、figures bbox 0-1000 归一化坐标。

### B8. 测试与运维

```bash
cd backend && python -m pytest test_system.py   # 端到端用例（临时库 + 临时上传目录）
python seed_db.py                               # 生产库初始化种子
python import_unified_bank.py --dry-run --report report.md   # 预演导入 DSE 统一题库（不写库）
python import_unified_bank.py --report report.md             # 正式导入（可重复运行，只更新不新增）
```

- **导入 DSE 统一题库**：读取 `~/Library/Application Support/DSEUnifiedBank/custom-bank/`（只读，`--source` 可改）中卷二选择题，中英两版各存一行（`language` = zh-HK/en，`pair_key` 相同）。选项从最后一个 `\begin{enumerate}[label=\Alph*.]` 拆出；配图复制为 `uploads/dseu_*`；TikZ 用本机 `xelatex -no-pdf` + `dvisvgm` 编成 SVG（需 MacTeX）。知识点按外部题库的主考点映射（`SOURCE_KP_TO_CODE`），难度 1/2a/2b/3 来自全港答对率。导入题直接上架；**解析是外部 App 的 AI 生成内容**（原文标「僅供參考」）。报告会列出库中可能重复的旧真题与下架 SQL，不自动删除。`--dry-run` 不导入 app、只读访问数据库。
- **按语言出题**：建会话时记下界面语言（`practice_sessions.lang`），题库只出该语言或不分语言（`language IS NULL`）的题；做过一种语言版本，另一版也算做过；校准时两版作答合并。
- **LaTeX 源码题**（`raw_ai_json.format = "latex"`）不参与批量 AI 审查，单题审查只给提示、不改难度；AI 补题的 few-shot 示例也排除这类题。

- **测试隔离**：`test_system.py` 在 `import app` **之前**把 `DATABASE_URL` 和 `UPLOAD_FOLDER` 设为临时库/临时目录并断言生效（`UPLOAD_FOLDER` 可用环境变量覆盖）。`app` 在导入时就会连库并执行迁移，之后再改 `SQLALCHEMY_DATABASE_URI` 无效——新写测试文件务必沿用这个顺序，否则 `drop_all()` 会清空真实的 `dse_math.db`。
- **备份**：`dse_math.db` 单文件冷拷贝即可；`uploads/` 存题目图。
- **缓存失效**：改解析逻辑后递增 `PARSE_CACHE_VERSION`。
- **加列**：在 `_migrate_users()` 加一段 `PRAGMA table_info` + `ALTER TABLE`。
- **已知限制**：AI 生成题目质量依赖所配模型，审查闭环（review→apply-fix→人工approve）不可跳过；题目 b 的校准需教师触发或定时运行（不随每次作答实时更新），且少于约 100 次作答时仍明显偏向档位锚点；练习会话生成的 AI 待审题暂无数量上限。

### B9. 安全要点

- 正确答案、陷阱与解析只在作答后下发；每题只认首次作答，已结束会话拒绝作答。
- 图片服务 `serve_image` 校验文件名防路径穿越；上传白名单扩展名+16MB上限。
- API Key 仅存本地 DB，GET 接口脱敏为前8位+****。
- 密码哈希存储；密码至少 8 位且含字母和数字；连续 5 次登录失败锁定 15 分钟（`LOGIN_MAX_FAILURES` / `LOGIN_LOCK_MINUTES`）。
- `admin` 仍是默认密码时，登录后除改密码外的接口一律返回 `MUST_CHANGE_PASSWORD`；启动时会停用测试账号 `test_student` / `test_teacher`（密码仍为 123456 的）。
- 学生导出 CSV 会**重置全部学生密码**，需在确认框中确认（接口要求 `confirm: true`）；重置单个学生密码由服务器生成并只显示一次。
- 删除学生会一并清除其练习记录、能力值和登录令牌。
- 微信登录默认不自动注册新用户（`WX_AUTO_REGISTER`）。
- CORS 白名单由 `CORS_ORIGINS` 配置，上线需加入正式域名。

