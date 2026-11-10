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
- **📊 IRT 自适应引擎**：三参数 Logistic（3PL）模型；每答一题，就用该知识点的全部作答重算能力 θ 的贝叶斯后验（近期作答权重更大，新知识点的起点参考其他知识点的表现），再按信息量最优难度 b*≈θ−0.31 选下一题
- **🎯 即时反馈**：每题提交后立刻显示正确答案、DSE 经典陷阱剖析、港式分步解析（KaTeX 公式渲染）；答案在作答前不会下发到浏览器
- **🗺️ DAG 知识图谱闯关**：23 个知识点（覆盖 DSE 必修全部课题）拓扑排序；所有章节都可自由练习；系统有 ≥80% 把握认为本章能力达标（且本章累计至少 8 道计分题）才算「通过」，前置全部通过后继章节标记为「可挑战」
- **🧭 学生看得见进度**：每章显示「再连续答对约 N 题可过关」和掌握度区间（摸底中）；错题按 1/3/7 天间隔到期复习；按能力值粗略估计全港位置与 DSE 等级；按小知识点找出弱点；新题做完会推荐别的章节；可切换「热身」节奏（约 80% 答对率）
- **⏱️ 限时模拟卷**：45 题 / 75 分钟，选某年真题卷或按 2:3:3:2 抽题的综合卷；时间到自动交卷，成绩按知识点拆分并计入各章能力值（留空不计）
- **📚 内置 DSE 卷二真题**：可从「DSE 统一题库」App 一键导入 2012–2024 年卷二选择题 585 题（中英两版，按界面语言出题），保留 LaTeX 源码、用 MathJax 渲染，难度 b 由全港答对率换算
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
3. 结算页显示正确率、过关把握与是否通过；系统有 ≥80% 把握认为你本章能力达标（θ≥0.3，且本章累计至少 8 道计分题）即通过并解锁后继章节；没通过可以继续练，或一键重练错题（重练只作练习，不计分、不判定通过）
4. 地图顶部有错题复习提醒（做错的题 1、3、7 天后再出现，答对三次毕业）和限时模拟卷入口；「学习仪表」里有全港位置粗略估计、需要加强的小知识点和模拟卷记录
5. 全港位置 / DSE 等级只是**粗略估计**：按能力值和近似的历年等级人数比例换算，不是成绩预测

> 📚 详细原理请看下方：家长学生通俗版（第1–10章）｜教师数学附录A｜开发者技术附录B。

---

# 给家长和同学的通俗版说明书

> **一句话介绍**：这是一个会“看人出题”的DSE数学刷题系统。它根据你的能力值挑“跳一跳就能够到”的题，能力升了下一题就变难、降了就变易，每做一题都立刻告诉你错在哪，并持续估计你每个知识点的掌握度。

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
| 学完一章就跳下一章 | **闯关路线**：系统有八成把握认为你本章能力达标才算“通过”（看的是本章全部作答，不是某一组的正确率），前置都通过的章节才标记为“可挑战”；想提前练也可以，系统只做推荐 |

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

| 标签 | 官方叫法 | 卷子里占比 | 什么样 的题 | 系统里的默认难度值 `b` |
|---|---|---|---|---|
| **1 浅** Easy | 25-35% | 10题里约2题 | 单步直接算，如 `f(2)=?` `｜a｜=?` | `-1.3` |
| **2a 普通** Moderate | 45-55%中的一半 | 10题里约3题 | 2步、单个知识点，如配方法 | `-0.3` |
| **2b 偏难** Demanding | 45-55%中的一半 | 10题里约3题 | 3步+1个陷阱或跨小概念，如 韦达+判别式 | `0.6` |
| **3 深** Very Demanding | 20-25% | 10题里约2题 | 跨章综合、要构造、双陷阱 | `1.6` |

**谁来打标签？**
1. **AI初标**：上传时AI按上面的定义先打一遍（已写进提示词，例图也给了）。
2. **老师复核**：在「题库管理」可以逐题或批量改档位，也可以让 AI 审查后再改。
3. **真题看全港答对率**：内置的 DSE 卷二真题带有当年全港考生的答对率，系统直接由答对率换算 `b`（答对率 80% 的题约 `-1.2`，60% 约 `0.2`，41% 约 `1.6`），所以同一档里的题也分得出难易；档位标签不变，老师改过档位的题按老师的来。
4. **实战校准**：学生做得越多，系统越清楚这道题真实有多难——比预期做错得多，`b` 就上调；做对得多，就下调。一道题攒够 `10` 名学生的计分作答后，老师在「题库管理」点一下「實戰校準 b」（也可以让服务器每晚定时跑），校准后的 `b` 就用于选题和计分。原来的难度标签保留不动，题库里两个值并排显示，方便对照。

> 没有全港答对率的新题在攒够作答之前，`b` 就是它所在档位的固定值，所以档位标得准不准，直接影响选题和能力估计，老师审核时值得多看一眼；之后实测数据会逐步修正它，做的人越多越准。

---

## 4. 第三步：学生做题，系统像“跳高教练”

**教练的逻辑：杆子高度要≈你的起跳高度，才最能看出水平，也最能进步。**

* 系统给每个同学每个章节都记一个分数叫 **能力值 θ**（theta），范围 `-3`（很弱）到 `+3`（很强）。新同学的第一章从 `0`（中等水平）起步；已经练过别的章节，新章节的起点会参考那些章节的表现——别的章都很强，新章就直接从偏难的题开始，不用再从头证明一遍。
* 你选 `A-02 一元二次方程 做5题`，系统算出 **最适合你的难度** `b* ≈ θ -0.3`（四选一有25%蒙对，所以杆子要比你低一点点才最准）。
* 然后从老师审核过的题库里挑 **难度最接近 `b*` 的题**，而且**每答完一题，就按新的 θ 重新挑下一题**。没做过的题永远排在做过的前面；难度一样近的题，先挑真题，再挑“大家最容易错”的（`错次数多`的）；同等条件下随机，所以每次开练不会总是同一批。
* 题库不够时，先用系统内置的 DSE 真题补，最后才让 AI 现场出题（AI 题只作练习、不计分）。

**结果**：水平低的同学不会一上来就被压轴题打击，水平高的也不会在送分题上浪费时间。

> 自评题（没有选项、做完自己对答案的题）蒙不对，杆子不用放低：`b* = θ`。

---

## 5. 第四步：答对和答错，立刻告诉你为什么

* **答对**：弹出“回答正确！” + 本题要考的陷阱（如“判别式漏等号”） + 港式标准步骤（KaTeX公式同步渲染，不会闪）。
* **答错**：红字标出 **你的答案 vs 正确答案**，同样给出陷阱和步骤，并把这题的“错次数”加一。
* **每题只算第一次作答**，提交后不能改答案；答案和解析也只在你提交之后才发给浏览器，没法提前偷看。

> 孩子不需要等老师批改，当场就能改错。

---

## 6. 第五步：系统怎么算出你的能力？

不用看公式，记住四条直觉：

**① 每答一题，系统都把你在这章的全部作答重新看一遍。**
它不是“对了加几分、错了扣几分”，而是问：*什么水平的学生，最可能交出这样一串对错？* 把所有可能的水平（θ 从 `-4` 到 `4`）都试一遍，按可能性加权平均，就是你的能力值；这些可能性越集中，系统越有把握。

**② 简单题答错，掉得多；难题答对，涨得并不更多。**
* 你 `θ=0` 做第一题：一道 `b=-0.3` 的普通题答对 `+0.23`，答错 `-0.46`（四选一能蒙对，所以答错比答对更说明问题）。
* 一道 `b=-1.3` 的送分题答错，掉 `-0.64`，最重。
* 一道 `b=1.6` 的压轴题答对 `+0.26`，和普通题答对差不多：远超你水平的题答对，有不小可能是蒙的；答错只掉 `-0.18`，因为本来就不指望你对。

**③ 越做越稳，但永远跟得上进步。**
* 头几题每题能让 θ 变动 `0.2~0.5`；做到几十题后，一题只动一点点，分数不会大起大落。
* 越近的作答权重越大：每往前一题权重乘 `0.98`，大约 35 题之前的作答只算一半。你真的进步了，早期的错题会慢慢“过期”，θ 跟着往上走。
* 同一道题做了多次，只算最近一次。

**④ 掌握度就是“预估能对多少”。**
```
掌握度 = 100 / (1 + e^{-θ})       （不靠蒙、做对一道中等题的把握）
θ=0 → 50%  θ=1 →73%  θ=2 →88%  θ=-1.3 →21%
```
家长看掌握度就行，`θ` 是给机器算的。某章还没做过计分题时，掌握度显示 `0%`（表示“还没测”）。

**`SE`（标准误）是“这个 θ 还有多不确定”**：没做题时是 `1.0`，做约 `10` 题后 `0.68`，`20` 题 `0.57`，`40` 题 `0.49`。`<0.5` 算高可信，`0.5~0.7` 中等，`>0.7` 还需多练。结算页会给出 `θ 前后/增益/SE/过关把握` 和下一题的建议难度。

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

**怎样算“通过”**（一节正式练习结算时判定，三条同时满足）：
1. 是**正式练习**——“重新练习错题”不算，因为你刚看过答案；
2. 你在这章**累计**做过至少 **8 道计分题**（跨多节累计，同一题只算一次；未经老师审核的 AI 题不计分）；
3. 系统有 **≥80% 的把握**认为你这章的能力 `θ ≥ 0.3`（掌握度约 57% 以上）。这个把握只看你在**本章**的作答，别的章再强也不能代替。

没通过时，结算页会写明进度，例如“过关把握 63%（需要 80%），本章已做 10 道计分题”。这条规则刷不过去：把握是按本章全部作答算的，一节 3 题全对不会通过，反复开短练习碰运气也不会——题做得越多，判断只会越准。从零开始一路全对，做完第二节（10 题）就通过；真实掌握度 73%（`θ=1`）的同学平均约 20 题通过，掌握度 50%（`θ=0`）的同学做 50 题也只有约一成会被判通过。

通过后，前置已全部通过的后继章节会自动变成“可挑战”，结算页会写明“已解锁：A-02, A-04”。没通过就继续练或重练错题。老师后台可见每章 `掌握度/SE/已做题数`。

> 一章的计分题少于 8 道时没法通过，需要老师先补题。

**进度提示**：卡片和练习页会写“过关把握 40%（需 80%）· 再连续答对约 6 题可过关”。刚开始做一章时，掌握度显示成区间（如“约 20–61%（摸底中）”），题做多了区间收窄就变回一个数。错题复习和“热身”节奏下的作答也计分、也能过关；模拟卷按题目所属章节计入能力值，但不做过关判定。

---

## 8. 举个例子：小明做5道题

小明第一次练 `A-02`，别的章也还没练过，初始 `θ=0.0`，系统算 `b*=-0.31`。假设题库里每档各有 3 道题，系统每答完一题就重新挑：

| 题 | 难度 | 陷阱 | 小明 | 系统原来以为他对的概率 P | 结果 | θ变化 | 过关把握 |
|---|---|---|---|---|---|---|---|
| 1 | 2a 普通 `-0.3` | 配方忘开方 | ✅ | 68% | 符合预期 | `0.00→0.23` | 47% |
| 2 | 2a 普通 `-0.3` | 判别式漏等号 | ✅ | 72% | 符合 | `0.23→0.42` | 55% |
| 3 | 2a 普通 `-0.3` | 韦达符号错 | ❌ | 75% | 比预期差，掉得多 | `0.42→-0.06` | 34% |
| 4 | 1 浅 `-1.3` | 移项漏变号 | ✅ | 83% | 符合（普通题用完，退一档） | `-0.06→0.06` | 38% |
| 5 | 2b 偏难 `0.6` | 韦达+判别式 | ❌ | 53% | 略差 | `0.06→-0.18` | 27% |

结算：`θ 0→-0.18，掌握度 46%，SE≈0.78`（只做了5题，还不可信），过关把握 `27%`，计分题 5 道（不足 8 道）→ **未通过**，下一题仍推 `b≈-0.3` 上下的题。

若小明 5 题全对（3 道普通 + 2 道偏难）：`θ 0→0.95，掌握度 72%`，过关把握已有 `79%`，但只做了 5 道计分题，**还不算通过**；下一节继续全对，第 6 题后把握超过 `80%`，这一节结算时（共 10 题，`θ≈1.6`，把握 `95%`）**通过 A-02**，`A-03` 自动变成“可挑战”（`A-04` 只依赖 `A-01`，A-01 通过时就已解锁）。之后他去练 `A-03`，起点不再是 `0`，而是约 `0.7`。

---

## 9. 家长最关心的4个问题

**Q1：AI打的难度准吗？** 不一定，所以要老师审核时把关。一道题有 `10` 名学生做过后，就能用实测数据校准 `b`（老师一键或定时运行），做的人越多越准；校准值附带 `SE`，`SE` 越小越可信。AI 现场出的题在老师审核前不计分，不会影响孩子的能力值和通过判定。

**Q2：会不会越做越难，孩子受挫？** 不会。杆子永远比你低一点点（`b*≈θ-0.3`），答错了 θ 下降，下一题就自动变易，保证在“最近发展区”。

**Q3：猜对算分吗？** 模型知道四选一有 `25%` 能蒙对：远超水平的难题答对，加分并不多；会的题答错，扣分很重。长期看，靠蒙拿不到高能力值；过关看的是本章全部作答的把握，蒙对三四题也过不了关。

**Q4：题会重复吗？** 会。题库每章的题有限（内置题库每章只有 3–5 道），会反复出现。没做过的题总是优先；同等条件下随机打乱；重做同一题只算最近一次，不会重复加分。建议老师多上传真题，题越多重复越少。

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

**能力 `θ`（theta）**：学生对某知识点（如 `A-02 一元二次方程`）的潜在特质，`θ∈[-3,3]`，`θ=0` 为年级均值，`±1` 约差/优于 `73%` 同龄人。`backend/models.py:94 StudentKnowledgeState.theta_ability` 按 `student_id × knowledge_code` 存储（存原始浮点值，只在接口输出时保留两位小数）；同一行还存 `theta_se`（后验标准差）和 `own_theta / own_se`（只用本章作答、先验 $N(0,1)$ 的估计，用于过关判定，并为其他知识点提供先验，见公式5）。

**难度 `b`**：题目使 `50%（1PL）` 或 `62.5%（3PL四选一）` 学生答对所需的 `θ`。`UserQuestion.difficulty_b` `models.py:167` 默认取四档锚点（实战校准值另存 `difficulty_b_calibrated`，见 A4）：

| DSE官方 | 系统标签 | 占比 `2:3:3:2` | `b` | 典型特征 |
|---|---|---|---|---|
| 1 浅 Easy | 25-35% | `easy` | `-1.3` | 单步直代（`f(2)=`、`\|a\|=`）|
| 2a 普通 Moderate | 45-55% 共 | `moderate` | `-0.3` | 2步单一知识（配方、求中位数）|
| 2b 偏难 Demanding | 45-55% 共 | `demanding` | `0.6` | 3步+1陷阱或小跨概念（韦达+判别式）|
| 3 深 Very demanding | 20-25% | `very_demanding` | `1.6` | 跨章综合、需构造、双陷阱 |

`app.py DIFFICULTY_TO_B`，`B_TO_DIFFICULTY` 反查。内置静态题库的题没有档位标签，按 `moderate`（`b=-0.3`）处理。全卷10题约 `2/3/3/2` 题。

**有全港答对率的题**（导入的 DSE 卷二真题，`raw_ai_json.hk_correct_rate`）不用档位锚点，而取“使 $\theta\sim N(0,1)$ 的考生总体平均答对率等于实际答对率 $r$”的 $b$：

$$\int_{-\infty}^{\infty} P(\theta\mid b,\,a{=}1,\,c)\;\varphi(\theta)\,d\theta \;=\; r$$

`adaptive_engine.py:194 b_from_correct_rate`（对 $b$ 二分求解，截断到 $[-3,3]$）。$c=0.25$ 时：$r=80\%\to b=-1.21$，$60\%\to0.16$，$50\%\to0.83$，$41\%\to1.56$；$r\lesssim30\%$ 的题一律得 $b=3$（四选一的答对率下限是 $25\%$，这一段已没有分辨力）。这样同一档内的题也有连续的难度，并且 $\theta$ 的标度就是全港考生总体（$\theta=0$ 为全港中位）。档位标签不变；只有当题目的档位仍等于答对率分档（$\ge75$ / $\ge55$ / $\ge35$ / 其余）时才换算，老师改过档位的题保持老师的设定。导入脚本结束时自动执行，也可单独运行 `flask --app app rescale-difficulty`（幂等）。

**区分度 `a≈1`、猜测率 `c=0.25`**（DSE四选一）固定；自评题（`question_kind=open`，没有选项）蒙不对，`c=0`。特殊题可在题目 JSON 里覆写 `discrimination / guessing`（`app.py _question_params`，`c` 限制在 `[0, 0.35]`）。

### A2. 核心公式（LaTeX 渲染，含背景）

#### 公式1：项目特征曲线 ICC（三参数 Logistic 模型）`adaptive_engine.py:33 get_expected_score`

$$P(\theta \mid b,a,c) \;=\; c \;+\; (1-c)\cdot\frac{1}{1+e^{-a(\theta-b)}}$$

**背景**：源自 Rasch（1960）单参数模型与 Birnbaum（1968）三参数扩展。Logistic 曲线是正态累积分布 $\Phi$ 的优良近似（计算便宜、可导），"答对概率随能力单调上升"符合测量学直觉。其中 $e^{a(\theta-b)}$ 是**优势比（odds）**：能力每高出难度 $1$ 个单位，答对几率乘以 $e^a≈2.72$ 倍。$c$ 是 Lord（1959）为选择题引入的下渐近线——完全不会的人靠猜也有 $c=25\%$ 命中率。

*例：$\theta=0,\ b=0,\ c=0.25,\ a=1 \Rightarrow P=0.25+0.75\times\tfrac12=0.625$。*

#### 公式2：掌握度换算 `adaptive_engine.py:361 get_mastery`

$$\text{mastery} = 100 \cdot \frac{P(\theta \mid b{=}0,a{=}1,c)-c}{1-c} = \frac{100}{1+e^{-\theta}}$$

**背景**：掌握度取的是同一个 3PL 模型中"真会"的部分——去掉猜测下限后的 Logistic 项，在参考题 $b=0,a=1$ 处求值，因此与能力更新所用模型口径一致，又能把抽象的 $\theta$ 映射到家长可读的百分制。某章尚无计分作答时显示 $0$（未测），而不是先验对应的 $50\%$。这是 Rasch 测验中 "logit → percent correct" 的标准做法；$\theta$ 与掌握度是对数关系——从 50% 升到 73% 与从 88% 升到 95% 需要同样的 $\Delta\theta=1$。

| $\theta$ | -1.3 | -0.3 | 0 | 0.6 | 1.6 |
|---|---|---|---|---|---|
| 掌握度 | 21% | 43% | **50%** | 64% | 83% |

#### 公式3：Fisher 信息量与最优难度 `adaptive_engine.py:58 get_information` `335 get_next_difficulty`

$$I(\theta;b,a,c) = \frac{a^2\,(P-c)^2\,(1-P)}{(1-c)^2\,P}\qquad\xrightarrow{\ c=0\ }\qquad I = a^2 P(1-P)$$

**背景**：信息量出自 Fisher（1922）极大似然理论——它度量“这道题能把 $\theta$ 估计得多准”。$I=P(1-P)$ 在 $P=\tfrac12$ 处最大，意味着**难度恰好等于能力的题提供最多信息**；这就是自适应测验（CAT，Lord 1971 提出、如今 GRE/托福在用）选题策略的理论根基。3PL（$c=0.25$）下单题信息量最多约 $0.15$。

*推论：3PL 下最优难度并非 $b^*=\theta$，而是 $b^*=\theta-\tfrac{\ln(L^*/(1-L^*))}{a}\approx \theta-0.31$，其中 $L^*=\dfrac{1-4c+\sqrt{1+8c}}{4(1-c)}$；$c=0$（自评题）时 $b^*=\theta$。*

#### 公式4：能力估计 —— 网格后验均值（EAP）`adaptive_engine.py:98 estimate_theta_eap`

把该生本章的计分作答按时间排好（$i=1$ 最早，$i=n$ 最新；同一题只留最近一次），在网格 $\theta_k\in\{-4,-3.9,\dots,4\}$ 上算后验：

$$\pi(\theta_k\mid X)\;\propto\;\underbrace{\exp\!\Big[-\frac{(\theta_k-\mu_0)^2}{2\sigma_0^2}\Big]}_{\text{先验}}\;\prod_{i=1}^{n}\Big[P_i(\theta_k)^{X_i}\,\big(1-P_i(\theta_k)\big)^{1-X_i}\Big]^{\gamma^{\,n-i}},\qquad \gamma=0.98$$

$$\hat\theta=\sum_k\theta_k\,\pi(\theta_k\mid X),\qquad SE=\sqrt{\sum_k(\theta_k-\hat\theta)^2\,\pi(\theta_k\mid X)}$$

$\hat\theta$ 截断到 $[-3,3]$；先验 $(\mu_0,\sigma_0)$ 见公式5。每次计分作答后用全部历史重算，存入 `theta_ability / theta_se`（`app.py _refresh_theta`）。

**背景**：EAP（expected a posteriori，Bock & Mislevy 1982）是 CAT 的标准估计量：不用迭代，全对或全错时也有有限解，在后验均方误差意义下最优。指数 $\gamma^{\,n-i}$ 是对旧作答的折扣（power likelihood）：最新一题权重 $1$，第 $35$ 题之前的权重不到一半，有效样本量上限为 $1/(1-\gamma)=50$ 题——学习场景下能力本身在增长，估计必须持续跟踪，不能被早期的错题“定死”。$SE$ 是后验标准差，不再用 $1/\sqrt{\sum I}$：后者在题少、后验偏态时偏小。

**仿真**（$\theta\sim N(0,1)$ 的 1500 名学生，题目 $b$ 标签带 SD $0.35$ 的噪声，自适应选题）：

| 已答题数 | 5 | 10 | 20 | 40 | 80 |
|---|---|---|---|---|---|
| 旧版逐题梯度更新 RMSE | 0.85 | 0.76 | 0.62 | 0.50 | — |
| 现版 EAP RMSE | 0.80 | 0.69 | 0.55 | 0.45 | 0.36 |
| 现版报告的 SE（均值） | 0.79 | 0.68 | 0.57 | 0.49 | 0.41 |
| 真值落在 $\hat\theta\pm SE$ 内的比例（名义 68%） | 68% | 68% | 69% | 75% | 75% |

旧版的 SE 只有约 60% 的覆盖率（偏乐观）。可信度分档 `confidence_band`：$SE<0.5$ 高、$<0.7$ 中、其余低。

*教师直觉（$\theta=0$ 首题，先验 $N(0,1)$）：普通题 $b=-0.3$ 答对 $+0.23$、答错 $-0.46$；送分题 $b=-1.3$ 答错 $-0.64$；压轴题 $b=1.6$ 答对 $+0.26$、答错 $-0.18$。*

#### 公式5：跨知识点先验 `adaptive_engine.py:160 cross_topic_prior`

同一名学生各知识点的能力是相关的。设 $\theta_t=g+e_t$，$g\sim N(0,\rho)$ 是该生的总体水平，$e_t\sim N(0,1-\rho)$ 是知识点特有的部分，$\rho=0.6$（`CROSS_TOPIC_RHO`）；边际上每个 $\theta_t$ 仍是 $N(0,1)$。

每个已练过的其他知识点 $t$ 提供一份“只用本章作答、先验 $N(0,1)$”的估计 $(\hat\theta_t,\,s_t)$（`own_theta / own_se`）。先把其中的先验去掉，还原成数据本身的估计：

$$v_t=\frac{s_t^2}{1-s_t^2},\qquad m_t=\frac{\hat\theta_t}{1-s_t^2}\ \ (\text{截断到}\ [-3,3])$$

再按精度合并出 $g$ 的后验，新知识点的先验就是：

$$\tau=\frac1\rho+\sum_t\frac{1}{(1-\rho)+v_t},\qquad \mu_0=\frac{1}{\tau}\sum_t\frac{m_t}{(1-\rho)+v_t},\qquad \sigma_0^2=\frac1\tau+(1-\rho)$$

没有其他知识点的数据时退化为 $N(0,1)$；$s_t^2\ge0.98$（几乎没有信息）的知识点跳过。

**背景**：这是两层的层级正态模型（等价于单因子模型），与多维 IRT 中“一般能力 + 特殊能力”的 bifactor 思想同源。它只影响**起点和选题**：仿真中学生在新知识点做 5 题时，RMSE 由 $0.77$ 降到 $0.63$。*例：A-02 连对 10 题（$\hat\theta\approx1.6$）后，A-03 的起点是 $\mu_0\approx0.73,\ \sigma_0\approx0.92$，首题直接出偏难题。* 为避免重复计数，其他知识点进入先验时用的是各自的 `own` 估计，而不是已含跨知识点先验的 `theta_ability`。

`estimate_theta_map`（Newton–Raphson 求后验众数）仍保留在引擎里，但线上流程不再使用；结算接口的 `map_theta / map_se` 字段为兼容旧前端而保留，内容是本章的 `own` 估计。

#### 公式6：会话评级与通过 `adaptive_engine.py:384 evaluate_session` `app.py complete_session`

**评级**只作反馈文案，不决定通过：

$$\text{accuracy}=\frac{\text{计分题答对数}}{\text{计分题总数}}\;\Rightarrow\;
\begin{cases}
\ge 90\% & \texttt{EXCELLENT}\\
70{-}89\%\ \text{且}\ \Delta\theta>0.3 & \texttt{GOOD}\\
\text{其余} & \texttt{NEEDS\_PRACTICE}
\end{cases}$$

**通过（`passed`）** 看的是本章的后验，三条同时成立：

$$\text{session\_type}=\texttt{normal}\quad\wedge\quad n_{\text{计分}}\ge 8\quad\wedge\quad \Pr(\theta\ge0.3\mid X)=\sum_{\theta_k\ge0.3}\pi_{\text{own}}(\theta_k\mid X)\ \ge\ 0.8$$

- $\pi_{\text{own}}$ 是只用**本章**作答、先验 $N(0,1)$ 的后验（`app.py _own_posterior`）——跨知识点先验不参与过关判定，别的章再强也要在本章拿出证据。
- $n_{\text{计分}}$ 是该生本章**累计**的计分题数（同一题只算一次），不是本节题数。
- 跨过阈值的那个网格区间按比例计入（`adaptive_engine.py:148 probability_at_least`）。
- 三个常量在 `app.py`：`PASS_THETA=0.3`（掌握度 $57\%$）、`PASS_CONFIDENCE=0.8`、`MIN_SCORED_FOR_PASS=8`。
- 未通过时 `pass_blocked_reason` 为 `retry` / `too_few_scored` / `below_threshold`，结算页显示当前把握与所需把握。

通过则 `is_passed=True`，并对每个子节点用 `knowledge_graph.py:296 can_unlock(code, passed_set)` 检查**全部父节点已通过**，满足者列入 `unlocked_next`。“已解锁”不单独存储为权威状态，而是由前置通过情况实时算出（`missing_prereqs` 为空即解锁）；所有章节都可自由练习，解锁只作推荐。

**背景**：这是掌握测验（mastery testing）里的贝叶斯判定规则。旧规则是“单节计分题 $\ge3$ 道且正确率 $\ge90\%$”，判定只看一节、可以反复尝试，所以能靠运气刷过。仿真（每节 5 题，50 题内被判通过的比例）：

| 真实 $\theta$（掌握度） | $-1$（27%） | $0$（50%） | $0.5$（62%） | $1$（73%） | $1.5$（82%） | $2$（88%） |
|---|---|---|---|---|---|---|
| 旧规则，每节 3 题、10 节内 | 82% | 98% | — | 100% | — | 100% |
| 现规则，50 题内 | 1% | 13% | 45% | 84% | 99% | 100% |
| 现规则，通过者平均用题 | — | 21 | 23 | 21 | 16 | 13 |

规则偏严是有意的：能力刚过线（$\theta=0.5$）的学生需要较多题才能攒够 $80\%$ 的把握。想放宽就调低 `PASS_THETA` 或 `PASS_CONFIDENCE`。

### A3. 选题与推荐的数学

每出一题时 `app.py _rank_bank_questions`：已审核题库先随机打乱，再按以下键稳定排序，取第一道：

$$\big(\ \text{已做过}_i,\ \ |b_i-b_i^*|,\ \ \text{非真题}_i,\ \ -\text{times\_wrong}_i\ \big),\qquad b_i^*=\theta-\frac{\ln\!\big(L^*(c_i)/(1-L^*(c_i))\big)}{a_i}$$

$\theta$ 是当前的 `theta_ability`；$b_i^*$ 按每道题自己的 $(a_i,c_i)$ 计算（四选一 $\theta-0.31$，自评题 $\theta$）；$b_i$ 优先取实战校准值。“已做过”对所有练习模式都生效（同一题的中英两版算同一题）。题库用完时依次用内置静态题库（按 `moderate` 计）和 AI 现场生成补足；AI 题标记 `unreviewed`，不计分。

**背景**：$|b-b^*|$ 最小即 3PL 下信息量最大，这是 CAT 文献中的 *maximum information item selection*（Lord 1980）；“错次数多”作末级排序，让易错题多出现。**局限**：没有全港答对率、也未校准的题，$b$ 只有 4 个锚点取值，同档的题分不出先后。

### A4. 题参实战校准（让 $b$ 越用越准）

实现：`app.py calibrate_question_difficulty()` + `adaptive_engine.py estimate_b_map()`。对每道已审核题，把每名作答者的能力固定为其**答这题之前**的 $\theta_i$（作答时存入 `session_questions.theta_before`；该列出现之前的旧作答回退到会话的 `initial_theta`），在 3PL（题目自身的 $a,c$，默认 $a=1,\ c=0.25$）下求 $b$ 的 MAP 估计：

$$\hat b=\arg\max_b\ \sum_i\big[X_i\ln P_i+(1-X_i)\ln(1-P_i)\big]-\frac{(b-b_0)^2}{2\cdot 0.5^2},\qquad P_i=c+\frac{1-c}{1+e^{-a(\theta_i-b)}}$$

先验均值 $b_0$ 是题目的锚点 `difficulty_b`（四档锚点、全港答对率换算值，或老师手设的值），SD $=0.5$：相邻两档相差约 $1$，标签要错一档，需要足够多的作答才能推翻。

- **计入哪些作答**：只计**计分**作答——排除重练会话（`session_type='retry'`）、未审核 AI 题（`unreviewed`）和教师账号；同一学生同一题只取**首次**作答（之后已看过答案和解析）。$n$ 即作答学生数。
- **阈值**：$n\ge10$ 才写回 `difficulty_b_calibrated`（同时记录 `calibration_se`、`calibration_n`）；不足时为空，继续用锚点。
- **不改标签**：`difficulty_level` 和锚点 `difficulty_b` 保持不变；选题（`_rank_bank_questions`）和出题时写入 `question_difficulty`（估计 $\theta$ 所用的 $b$）都优先取校准值；已经作答的题保持作答当时的 $b$。
- **每次全量重算**：每次都以锚点为先验、用全部作答从头估计，重复运行结果相同，不会累积漂移。
- **触发**：教师在「题库管理」点「實戰校準 b」（筛选了知识点时只校准该章），或定时运行 `cd backend && flask --app app calibrate-difficulty`（如 cron 每晚一次）。

**精度量级**：$c=0.25$ 时单次作答的信息量最多约 $0.15$，而先验精度为 $1/0.5^2=4$，所以刚满 $10$ 人时估计仍明显向锚点收缩；按 `test_system.py` 测试 18 的模拟，$100$ 次作答后平均误差约 $0.35$，$300$ 次约 $0.15$。题库管理同时显示校准值的 `SE`，可据此判断可信度。

**背景**：这是固定能力下的单题贝叶斯标定（item calibration with fixed abilities）。严格做法是人、题参数联合估计的 Marginal MLE（Bock & Aitkin 1981），需要更大的样本和离线批处理；固定 $\theta$ + 锚点先验在题库冷启动阶段更稳健。

**`times_wrong`** 只是全局累计错误次数（不是错误率），仍仅用于选题的末级排序；校准用的是上面的 MAP 估计。

### A5. 教师复盘用例（小明 `A-02` 5题，先验 $N(0,1)$，$c=0.25$，$\gamma=0.98$）

假设题库每档各 3 道。每答完一题重算后验、再按 A3 选下一题：

| 题 | 档位 $b$ | $b^*=\hat\theta-0.31$ | $P(\hat\theta,b)$ | 作答 | $\hat\theta'$ | SE | $\Pr(\theta\ge0.3)$ |
|---|---|---|---|---|---|---|---|
| 1 Moderate | $-0.3$ | $-0.31$ | $0.68$ | ✅ | $0.23$ | 0.96 | 0.47 |
| 2 Moderate | $-0.3$ | $-0.08$ | $0.72$ | ✅ | $0.42$ | 0.92 | 0.55 |
| 3 Moderate | $-0.3$ | $0.11$ | $0.75$ | ❌ | $-0.06$ | 0.86 | 0.34 |
| 4 Easy | $-1.3$ | $-0.37$ | $0.83$ | ✅ | $0.06$ | 0.83 | 0.38 |
| 5 Demanding | $0.6$ | $-0.25$ | $0.53$ | ❌ | $-0.18$ | 0.78 | 0.27 |

第 4 题时 Moderate 已用完，离 $b^*=-0.37$ 最近的是 Easy（差 $0.93$，Demanding 差 $0.97$）。结算 $3/5=60\%\to$ `NEEDS_PRACTICE`；计分题 $5<8$ → 未通过（`too_few_scored`）。

若一路全对：$\hat\theta$ 依次为 $0.23,\ 0.42,\ 0.58,\ 0.78,\ 0.95$（第一节结束，$\Pr=0.79$，`EXCELLENT` 但只有 5 题，未通过），第二节 $1.10,\ 1.28,\ 1.45,\ 1.60,\ 1.61$（$\Pr=0.95$，计分题 $10\ge8$ → 通过，`A-03` 解锁）。全对时 $\hat\theta$ 也只升到 $1.6$ 而不是 $3$：先验 $N(0,1)$ 把 10 题的证据往中间拉，这正是题少时应有的谨慎。

> **给教研的启示**：$\theta$ 增长靠的不是“多做”，而是多做 **“$b\approx\theta-0.3$ 且做对”** 的题；$SE$ 决定掌握度是否可信——5 题一组时 $SE$ 仍在 $0.8$ 左右，解读百分比前请让学生在同一章累积足够题量（约 40 题后 $SE<0.5$）。

---

> 代码锚点：`adaptive_engine.py:33/58/98/148/160/194/335/361/384`（`get_expected_score` / `get_information` / `estimate_theta_eap` / `probability_at_least` / `cross_topic_prior` / `b_from_correct_rate` / `get_next_difficulty` / `get_mastery` / `evaluate_session`）；`models.py:94/167`；`app.py` 按函数名查：`_question_params` `_scored_history` `_refresh_theta` `_rank_bank_questions` `rescale_b_from_correct_rate` `create_session` `submit_answer` `complete_session`；`prompt_defaults.py:156 REVIEW_SYSTEM_ZH`。

---

## 附录B：技术说明（开发者向）

### B1. 技术栈与架构

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | Python 3.10+ / Flask 3 / Flask-SQLAlchemy / Flask-CORS | 单体 `backend/app.py`（约4500行），无蓝图，路由即模块 |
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
│   ├── app.py                      # 全部路由 + 业务逻辑 + 启动迁移（约4500行）
│   ├── models.py                   # SQLAlchemy 11表模型 + 四档难度映射 + 插入事件钩子
│   ├── adaptive_engine.py          # IRT 引擎：ICC/信息量/网格后验(EAP)/跨知识点先验/答对率→b/最优难度/会话评级
│   ├── llm_service.py              # LLM 封装：出题/AI审题/查重/标签校验/Vision解析/MD解析(SSE)
│   ├── prompt_defaults.py          # 默认提示词 vision/markdown/review × zh/en
│   ├── knowledge_graph.py          # 23节点 DAG：拓扑排序/can_unlock/get_children
│   ├── import_unified_bank.py      # 从「DSE 统一题库」App 导入卷二真题（LaTeX 源 + 配图 + TikZ→SVG）
│   ├── question_bank.py            # 内置静态兜底题库
│   ├── seed_db.py                  # 首次初始化种子脚本
│   ├── test_system.py              # 38个端到端用例（import 前强制指向临时 SQLite，不碰 dse_math.db）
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
| `student_knowledge_states` | PK(student_id,knowledge_code), **theta_ability**/theta_se(后验均值与标准差，先验来自其他知识点), own_theta/own_se(只用本章作答、先验 N(0,1)；未作答为 NULL), **is_passed**, is_unlocked(冗余快照) | 【用户】每生每章能力与通过状态；解锁由前置 is_passed 实时计算 |
| `practice_sessions` | UUID pk, target_difficulty, **initial_theta**(快照), **session_type**(normal/retry), total_questions(实际出题数), correct_count | 【用户】一次练习 |
| `session_questions` | order_index, **question_difficulty**(逐题b), raw_ai_json(JSON，未审核 AI 题带 `unreviewed`), student_answer/is_correct（只记首次作答）, theta_before(答题前θ，校准用) | 【用户】会话内逐题流水 |
| `user_questions` | raw_ai_json, knowledge_code FK, exam_year/question_number/source_label, is_approved, question_type(真題/模擬題/AI題), **difficulty_level/difficulty_b**(四档2:3:3:2 标签与锚点；有全港答对率的题 b 为换算值), **difficulty_b_calibrated**/calibration_n/calibration_se(实战校准), times_wrong | 【题库】教师题库 |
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
| `GET /api/knowledge-graph?student_id=` | auth | 23章 + theta/mastery/se/confidence/answered_count + is_passed/is_unlocked/missing_prereqs（se 为后验标准差；confidence：se<0.5 high、<0.7 medium）|
| `POST /api/sessions` `{knowledge_code,count,mode}` | auth | 建卷：先按作答历史与跨知识点先验重算 θ，`target_b=get_next_difficulty(θ,1,0.25)`；出第一题：已审核题库按（已做过, \|b−b*\|）排序 → 静态题库 → AI 生成（不计分，同时存入教师待审队列）；任意章节可练 |
| `GET /api/sessions/<id>/questions` | 属主 | 取题；**未作答的题不含** correct_answer/hkdse_trap/solution；每题带 `scored` |
| `POST /api/questions/<id>/answer` `{answer}` | 属主 | 只记首次作答（重复提交返回 `already_answered`，θ 不变；已结束会话 409）→ 计分题才重算 θ（`_refresh_theta`：本章全部计分作答的后验）与 times_wrong++，并按新 θ 出下一题 → 返回 new_theta/gain/se/mastery/scored |
| `POST /api/sessions/<id>/complete` | 属主 | 计分题正确率 → evaluate_session → 判定 `passed`/`pass_blocked_reason`（retry / too_few_scored / below_threshold）→ 通过时置 is_passed 并返回 `unlocked_next`；附 `pass_probability`/`pass_required`/`pass_theta`/`topic_scored_count`/`min_scored_for_pass` |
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

**建卷与出题**（`app.py create_session` / `_serve_next_bank_question`）：
```
读/建 state → _refresh_theta(state)：θ = 本章计分作答的后验（先验来自其他知识点）
→ b*=θ-0.31 → PracticeSession(initial_theta快照, session_type=normal)
→ 出一题：已审核 UserQuestion shuffle 后按 (已做过, |b-b*|, 非真題, -times_wrong) 排序取第一道
   （每次作答后按新 θ 再出下一题；b* 按该题自己的 a、c 计算）
→ 题库用完：QUESTION_BANK 静态题补足（b 按 moderate=-0.3）
→ 仍不足：LLM.generate_questions(difficulty=b*, examples=随机3道真題)
        → 标记 unreviewed（不计分）+ 存为 is_approved=False 的 UserQuestion（归属首个教师）
→ SessionQuestion(question_difficulty=校准值或锚点) 逐题b落库 → total_questions=实际题数
```

**作答更新**（`submit_answer`）：
```
会话已结束? → 409
原子 UPDATE ... WHERE student_answer IS NULL（抢不到 → 返回已存结果，θ 不变）
→ 计分题: items=_scored_history(本章，同一题只留最近一次) → _refresh_theta(state, items) → times_wrong++
→ 写 theta_ability/theta_se/own_theta/own_se → 出下一题 → commit
→ 返回{new_theta,gain,expected_p,se,mastery,scored,attempts}
```

**结算解锁**（`complete_session`）：
```
status=COMPLETED → 计分题正确率 → evaluate_session(acc, θ_before=initial_theta, SE)（只作评级）
→ own=_own_posterior(本章全部计分作答) → pass_probability=P(θ≥0.3 | own)
→ normal 且 本章累计计分题≥8 且 pass_probability≥0.8: is_passed=True
   → get_children(code) ∩ can_unlock(all parents passed) → unlocked_next
→ 返回 passed/pass_blocked_reason/pass_probability/topic_scored_count/mastery/next_difficulty/unlocked_next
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

- **导入 DSE 统一题库**：读取 `~/Library/Application Support/DSEUnifiedBank/custom-bank/`（只读，`--source` 可改）中卷二选择题，中英两版各存一行（`language` = zh-HK/en，`pair_key` 相同）。选项从最后一个 `\begin{enumerate}[label=\Alph*.]` 拆出；配图复制为 `uploads/dseu_*`；TikZ 用本机 `xelatex -no-pdf` + `dvisvgm` 编成 SVG（需 MacTeX）。知识点按外部题库的主考点映射（`SOURCE_KP_TO_CODE`），难度档位 1/2a/2b/3 来自全港答对率，导入结束时再由答对率换算每题的 b（`rescale_b_from_correct_rate`，也可单独运行 `flask --app app rescale-difficulty`）。导入题直接上架；**解析是外部 App 的 AI 生成内容**（原文标「僅供參考」）。报告会列出库中可能重复的旧真题与下架 SQL，不自动删除。`--dry-run` 不导入 app、只读访问数据库。
- **按语言出题**：建会话时记下界面语言（`practice_sessions.lang`），题库只出该语言或不分语言（`language IS NULL`）的题；做过一种语言版本，另一版也算做过；校准时两版作答合并。
- **LaTeX 源码题**（`raw_ai_json.format = "latex"`）不参与批量 AI 审查，单题审查只给提示、不改难度；AI 补题的 few-shot 示例也排除这类题。

- **测试隔离**：`test_system.py` 在 `import app` **之前**把 `DATABASE_URL` 和 `UPLOAD_FOLDER` 设为临时库/临时目录并断言生效（`UPLOAD_FOLDER` 可用环境变量覆盖）。`app` 在导入时就会连库并执行迁移，之后再改 `SQLALCHEMY_DATABASE_URI` 无效——新写测试文件务必沿用这个顺序，否则 `drop_all()` 会清空真实的 `dse_math.db`。
- **备份**：`dse_math.db` 单文件冷拷贝即可；`uploads/` 存题目图。
- **缓存失效**：改解析逻辑后递增 `PARSE_CACHE_VERSION`。
- **加列**：在 `_migrate_users()` 加一段 `PRAGMA table_info` + `ALTER TABLE`。
- **已知限制**：AI 生成题目质量依赖所配模型，审查闭环（review→apply-fix→人工approve）不可跳过；题目 b 的校准需教师触发或定时运行（不随每次作答实时更新），且少于约 100 次作答时仍明显偏向档位锚点；练习会话生成的 AI 待审题暂无数量上限；计分题少于 8 道的知识点无法通过，需先补题；答对率换算的 b 与四档锚点不在同一把尺上（同为「2b 偏难」，换算值平均约 1.25，锚点是 0.6），同一知识点混有两类题时难度排序会偏向把无答对率的题当作较易；已作答的题保持作答当时的 b，校准或换算不会回头改写历史。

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

