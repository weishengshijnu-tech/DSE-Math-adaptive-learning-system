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
- **📊 IRT 自适应引擎**：三参数 Logistic 模型实时估计学生能力 θ，Fisher 信息量最大化选题，答对变难、答错变易
- **🎯 即时反馈**：每题提交后立刻显示正确答案、DSE 经典陷阱剖析、港式分步解析（KaTeX 公式渲染）
- **🗺️ DAG 知识图谱闯关**：14 个知识点拓扑排序，章节正确率 ≥90% 自动解锁后继知识点
- **✏️ 提示词可视化编辑**：所有 AI 提示词在上传页点击展开即可查看修改，即时生效
- **👥 师生双角色**：教师建号/传题/审核/AI 审查查重；学生练习/错题重练/学习报告/排行榜

## 🚀 快速开始

```bash
# 环境要求：Windows 10+ 与 Python 3.10+（安装时勾选 Add to PATH）

# 1. 双击 start.bat —— 自动创建虚拟环境、安装依赖、初始化数据库并启动
#    浏览器自动打开 http://localhost:5001

# 2. 登录
#    教师：admin / admin123
#    学生：由教师在「学生管理」中创建

# 3. （可选）教师登录后进入「设置」配置 LLM：
#    - 出题模型（文字）：DeepSeek / GPT-4o 等 OpenAI 兼容 API
#    - 图片解析模型（需 Vision）：gpt-4o / gemini-2.0-flash 等

# Linux / macOS 手动启动
cd backend && python -m venv venv && venv/bin/pip install -r requirements.txt
venv/bin/python app.py   # 或 flask run，端口 5001
```

## 📖 使用说明（30 秒上手）

**教师出卷流程**
1. 右上角「上传题目」→ 拖入真题 PDF/图片 → 选 `AI 解析` 或 `MinerU 解析`
2. 在解析结果页核对题目、修正知识点标签与四档难度 → 「一键保存全部」自动过审
3. 「题库管理」可批量 AI 审查（语法/答案/难度）、检测重复题、校验知识点匹配

**学生练习流程**
1. 登录后进入知识图谱 → 选择任意已解锁章节 → 开始练习（默认 5 题）
2. 逐题作答，每题立即看到对错、陷阱与步骤；θ 能力值随答题动态更新
3. 结算页显示掌握度/标准误/MAP 复估；≥90% 解锁下一章，<90% 一键重练错题

> 📚 详细原理请看下方：家长学生通俗版（第1–10章）｜教师数学附录A｜开发者技术附录B。

---

# 给家长和同学的通俗版说明书

> **一句话介绍**：这是一个会“看人出题”的DSE数学刷题系统。它先摸清你的真实水平，再只推“跳一跳就能够到”的题，答对就变难、答错就变易，每做一题都立刻告诉你错在哪，最后精确算出你每个知识点的掌握度。

> **给家长**：不用再盲目刷整套卷。系统像一位24小时在线的私教，自动做“体检—开药方—复查”，让孩子在最有效的难度区练习，节省时间，告别“会的反复做、不会的一直错”。

---

## 目录
1. [它和普通刷题有什么不一样？](#1-它和普通刷题有什么不一样)
2. [第一步：老师把真题放进系统](#2-第一步老师把真题放进系统)
3. [第二步：每道题都有"难度标签"](#3-第二步每道题都有难度标签)
4. [第三步：学生做题，系统像"跳高教练"](#4-第三步学生做题系统像跳高教练)
5. [第四步：答对和答错，立刻告诉你为什么](#5-第四步答对和答错立刻告诉你为什么)
6. [第五步：系统怎么算出你的能力？](#6-第五步系统怎么算出你的能力)
7. [第六步：学完一个，才能学下一个（闯关地图）](#7-第六步学完一个才能学下一个闯关地图)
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
| 学完一章就跳下一章 | **闯关制**：本章正确率≥90%才解锁下一章，没掌握就原地补弱 |

> **比喻**：普通刷题像全班一起跑同一个操场；自适应像私教带你做体测后，只让你在“刚好有点喘”的心率区间跑，效果最好。

---

## 2. 第一步：老师把真题放进系统

老师有三种放题方式，都由AI帮忙“读卷子”：

1. **拍照/扫PDF**：把纸质DSE卷子拍照或拖一个PDF进去
2. **粘贴文字**：直接复制Word里的题目文字
3. **MD文件**：整本真题的Markdown

AI会把图片里的字、公式、图形自动认出来，变成标准的四选一题目：题干、A/B/C/D、正确答案、陷阱分析、详细步骤、归属知识点（如 `A-02 一元二次方程`）。

**教师点一下“审核”**，题就正式入库。所有提示词（告诉AI怎么认题的指令）在上传页顶部的 **“AI提示词（点击展开/编辑）”** 里可见可改，改完立刻生效。

> 家长不用管这步，知道题库都是老师审核过的真题/模拟题即可。

---

## 3. 第二步：每道题都有“难度标签”

DSE官方把卷子难度按 **2:3:3:2** 分四档，系统完全照搬：

| 标签 | 官方叫法 | 卷子里占比 | 什么样 的题 | 系统里的难度值 `b` |
|---|---|---|---|---|
| **1 浅** Easy | 25-35% | 10题里约2题 | 单步直接算，如 `f(2)=?` `｜a｜=?` | `-1.3` |
| **2a 普通** Moderate | 45-55%中的一半 | 10题里约3题 | 2步、单个知识点，如配方法 | `-0.3` |
| **2b 偏难** Demanding | 45-55%中的一半 | 10题里约3题 | 3步+1个陷阱或跨小概念，如 韦达+判别式 | `0.6` |
| **3 深** Very Demanding | 20-25% | 10题里约2题 | 跨章综合、要构造、双陷阱 | `1.6` |

**谁来打标签？两道保险：**
1. **AI初标**：上传时AI按上面的定义先打一遍（已写进提示词，例图也给了）。
2. **实战校准**：学生做得越多，系统越清楚这道题真实有多难——比预期做错得多，`b` 就上调；做对得多，就下调。一道题攒够 `10` 名学生的计分作答后，老师在「题库管理」点一下「實戰校準 b」（也可以让服务器每晚定时跑），校准后的 `b` 就用于选题和计分。原来的难度标签保留不动，题库里两个值并排显示，方便对照。

> 所以新题一开始可能不准，但越用越准。

---

## 4. 第三步：学生做题，系统像“跳高教练”

**教练的逻辑：杆子高度要≈你的起跳高度，才最能看出水平，也最能进步。**

* 系统给每个同学每个章节都记一个分数叫 **能力值 θ**（theta），范围 `-3`（很弱）到 `+3`（很强），新同学都是 `0`（中等，掌握度50%）。
* 你选 `A-02 一元二次方程 做5题`，系统算出 **最适合你的难度** `b* ≈ θ -0.3`（四选一有25%蒙对，所以杆子要比你低一点点才最准）。
* 然后从题库里挑 **难度最接近 `b*` 的题**，如果分数相同的题有好几道，就优先挑“大家最容易错”的（`错次数多`的）。

**结果**：水平低的同学不会一上来就被压轴题打击，水平高的也不会在送分题上浪费时间。

---

## 5. 第四步：答对和答错，立刻告诉你为什么

* **答对**：弹出“回答正确！” + 本题要考的陷阱（如“判别式漏等号”） + 港式标准步骤（KaTeX公式同步渲染，不会闪）。
* **答错**：红字标出 **你的答案 vs 正确答案**，同样给出陷阱和步骤，并把这题记为“错题”，下次优先再推。

> 孩子不需要等老师批改，当场就能改错。

---

## 6. 第五步：系统怎么算出你的能力？

不用看公式，记住三条直觉：

**① 难题答对，加分多；简单题答错，扣分多。**
* 你 `θ=0` 做一道 `b=0` 的中等题，答对 `+0.11`，答错 `-0.25`（因为四选一，答错更说明问题）。
* 同样 `θ=0`，做一道 `b=1.6` 的压轴题答对，`+0.25`，奖励更大。

**② 做得越多，分数越稳。**
* 刚开始 `10题` 内，每题改动大（`K≈0.4`）；做了 `20题` 后，每题只动一点点（`K≈0.2`），像大船慢慢定盘，不会一题就大起大落。
* 还有一个很轻的“拉回”力，像橡皮筋轻轻把分数往 `0` 拉一点，防止一两次蒙对就冲到 `3.0`。

**③ 掌握度就是“预估能对多少”。**
```
掌握度 = 100 / (1 + e^{-θ})
θ=0 → 50%  θ=1 →73%  θ=2 →88%  θ=-1.3 →21%
```
家长看掌握度就行，`θ` 是给机器算的。

**每做一题，系统都在心里算：**
```
我原来以为你能对这题的概率是 P
你实际答对是 1 / 答错是 0
新能力 = 旧能力 + 步长 × (实际 - 预估) × (1-猜对率)
```
`P` 用上面的难度算，猜对率 `c=0.25`（四选一蒙的）会自动打折奖励。

**一节5题做完，系统还会用“批量复盘”再精算一次**，给出 `θ前后/增益/标准误 SE`（`SE<0.35` 高可信，`>0.6` 还需多练）和下一组建议难度。

---

## 7. 第六步：学完一个，才能学下一个（闯关地图）

所有14章按 **有向无环图 DAG** 排好依赖，例如：

* `A-01 多项式` 无前置 → `A-02 一元二次方程` 需 `A-01` → `A-03 数列` 需 `A-02`
* `G-01 直线` + `A-02` 才能解锁 `G-02 圆`

**规则**：一节正确率 **≥90% 且能力有提升**，才 **EXCELLENT 解锁** 下一章子节点（同时满足所有前置）；否则 **NEEDS_PRACTICE** 原地推送同章“最接近你水平+错最多”的题补弱。老师后台可见每章 `掌握度/SE/已做题数`。

---

## 8. 举个例子：小明做5道题

小明 `A-02` 初始 `θ=0.0 掌握50%`，系统算 `b*=-0.3`，挑5题 `b=[-1.3,-0.3,0.6,1.6,0.6]`：

| 题 | 难度 | 陷阱 | 小明 | 系统原来以为他对的概率 P | 结果 | θ变化 |
|---|---|---|---|---|---|---|
| 1 | 1 浅 `-1.3` | 代入漏负号 | ✅ | 74% | 符合预期 | `0.00→0.08` |
| 2 | 2a 普通 `-0.3` | 配方忘开方 | ✅ | 64% | 符合 | `0.08→0.19` |
| 3 | 2b 偏难 `0.6` | 韦达漏等号 | ❌ | 53% | 比预期差 | `0.19→-0.03` |
| 4 | 3 深 `1.6` | 圆心+切线跨章 | ✅ | 35% | 超预期，奖励大 | `-0.03→0.15` |
| 5 | 2b 偏难 `0.6` | 移项漏变号 | ❌ | 44% | 略差 | `0.15→0.00` |

结算：`3/5=60% <90%` → **不解锁**，`θ 0→0 增益0 掌握50% SE≈0.9` 提示“还需多练”，下次仍推 `b≈-0.3` 的中等题。

若小明 `5/5=100%`：`θ 0→0.83 增益0.33 掌握69%` → **EXCELLENT**，自动解锁 `A-02→A-03` 和 `A-04`，下一组 `b*≈0.52` 挑战更难。

---

## 9. 家长最关心的4个问题

**Q1：AI打的难度准吗？** 初标仅作“种子”。一道题有 `10` 名学生做过后，就能用实测数据校准 `b`（老师一键或定时运行），做的人越多越准；校准值附带 `SE`，`SE` 越小越可信。老师审核+实测双保险。

**Q2：会不会越做越难，孩子受挫？** 不会。杆子永远比你高一点点（`b*≈θ-0.3`），`答错就降`，保证在“最近发展区”。

**Q3：猜对算分吗？** 四选一猜对率 `25%` 已在公式里打75折，蒙对加分少，蒙错扣分全额，所以要真会。

**Q4：题会重复吗？** 会，但优先推“你没见过的” + “大家错最多的”，做过的题除非点“继续练习”否则靠后。`错题` 权重最高。

---

## 10. 怎么开始用

**学生/家长**：浏览器打开 `http://localhost:5001`，用老师给的账号登录（如 `test01 / test123`），点知识图谱任意章节 `开始练习` 选 `5题` 即可。

**教师**：`admin / admin123` 登录→右上 `上传题目`（页顶可展开改AI提示词）→ `题库管理` 审核/改难度四档→ `学生管理` 建号。

**备份**：拷 `backend/dse_math.db` 和 `backend/uploads/` 即可；换电脑整文件夹拷走，双击 `start.bat` 自动重建环境。

> 技术细节与公式、数据库表、API 定位见旧版 `HKDSE 數學自適應刷題系統設計方案.html` 与本文件 `git` 历史，仅供研发查阅。

---

## 附录A：面向数学教师的核心原理与公式精讲（LaTeX）

> 本附录用教师熟悉的语言，把上一章“跳高教练”的直觉翻译成可复现的数学与代码定位，便于备课、命题与教研复盘。

### A1. 能力与难度的数学定义

**能力 `θ`（theta）**：学生对某知识点（如 `A-02 一元二次方程`）的潜在特质，`θ∈[-3,3]`，`θ=0` 为年级均值，`±1` 约差/优于 `73%` 同龄人。`backend/models.py:68 StudentKnowledgeState.theta_ability` 按 `student_id × knowledge_code` 独立存储。

**难度 `b`**：题目使 `50%（1PL）` 或 `62.5%（3PL四选一）` 学生答对所需的 `θ`。`UserQuestion.difficulty_b` `models.py:154` 四档锚：

| DSE官方 | 系统标签 | 占比 `2:3:3:2` | `b` | 典型特征 |
|---|---|---|---|---|
| 1 浅 Easy | 25-35% | `easy` | `-1.3` | 单步直代（`f(2)=`、`\|a\|=`）|
| 2a 普通 Moderate | 45-55% 共 | `moderate` | `-0.3` | 2步单一知识（配方、求中位数）|
| 2b 偏难 Demanding | 45-55% 共 | `demanding` | `0.6` | 3步+1陷阱或小跨概念（韦达+判别式）|
| 3 深 Very demanding | 20-25% | `very_demanding` | `1.6` | 跨章综合、需构造、双陷阱 |

`DIFFICULTY_TO_B:44 app.py:44` `B_TO_DIFFICULTY` 反查。全卷10题约 `2/3/3/2` 题。

**区分度 `a≈1`、猜测率 `c=0.25`**（DSE四选一）`adaptive_engine.py:44` 固定，特殊题可覆写 `q.discrimination / q.guessing`。

### A2. 核心公式（LaTeX 渲染，含背景）

#### 公式1：项目特征曲线 ICC（三参数 Logistic 模型）`adaptive_engine.py:44 get_expected_score`

$$P(\theta \mid b,a,c) \;=\; c \;+\; (1-c)\cdot\frac{1}{1+e^{-a(\theta-b)}}$$

**背景**：源自 Rasch（1960）单参数模型与 Birnbaum（1968）三参数扩展。Logistic 曲线是正态累积分布 $\Phi$ 的优良近似（计算便宜、可导），"答对概率随能力单调上升"符合测量学直觉。其中 $e^{a(\theta-b)}$ 是**优势比（odds）**：能力每高出难度 $1$ 个单位，答对几率乘以 $e^a≈2.72$ 倍。$c$ 是 Lord（1959）为选择题引入的下渐近线——完全不会的人靠猜也有 $c=25\%$ 命中率。

*例：$\theta=0,\ b=0,\ c=0.25,\ a=1 \Rightarrow P=0.25+0.75\times\tfrac12=0.625$。*

#### 公式2：掌握度换算 `adaptive_engine.py:290 get_mastery`

$$\text{mastery} = 100 \cdot P(\theta \mid b{=}0,a{=}1,c{=}0) = \frac{100}{1+e^{-\theta}}$$

**背景**：即以 $b=0$ 锚定的 1PL Logistic，把抽象的 $\theta$ 映射到家长可读的百分制。这是 Rasch 测验中 "logit → percent correct" 的标准做法；$\theta$ 与掌握度是对数关系——从 50% 升到 73% 与从 88% 升到 95% 需要同样的 $\Delta\theta=1$。

| $\theta$ | -1.3 | -0.3 | 0 | 0.6 | 1.6 |
|---|---|---|---|---|---|
| 掌握度 | 21% | 43% | **50%** | 64% | 83% |

#### 公式3：Fisher 信息量与标准误 `adaptive_engine.py:62 get_information` `85 get_standard_error`

$$I(\theta;b,a,c) = \frac{a^2\,(P-c)^2\,(1-P)}{(1-c)^2\,P}\qquad\xrightarrow{\ c=0\ }\qquad I = a^2 P(1-P)$$

$$SE(\theta) = \frac{1}{\sqrt{\,I + \tfrac{1}{\sigma^2_{\text{prior}}}\,}},\qquad \sigma_{\text{prior}}=1$$

**背景**：信息量出自 Fisher（1922）极大似然理论——它度量"这道题能把 $\theta$ 估计得多准"，且 $SE=1/\sqrt{I}$ 是 MLE 的经典性质（Cramér–Rao 下界）。$I=P(1-P)$ 在 $P=\tfrac12$ 处最大，意味着**难度恰好等于能力的题提供最多信息**；这就是自适应测验（CAT，Lord 1971 提出、如今 GRE/托福在用）选题策略的理论根基。分母中的先验精度项来自贝叶斯后验信息合并。

*推论：3PL 下最优难度并非 $b^*=\theta$，而是 $b^*=\theta-\tfrac{\ln(L^*/(1-L^*))}{a}\approx \theta-0.31$，其中 $L^*=\dfrac{1-4c+\sqrt{1+8c}}{4(1-c)}$ `get_next_difficulty:282`。*

#### 公式4：逐题能力更新（随机梯度 + 信息加权 + 贝叶斯收缩）`adaptive_engine.py:125 update_theta`

$$\underbrace{K_{\text{eff}}}_{\text{步长}} = \frac{K}{1+0.08\cdot n}\cdot\Big(0.9+0.2\cdot\frac{I}{I_{\max}}\Big),\qquad K=0.4$$

$$\theta' \;=\; \theta + K_{\text{eff}}\cdot a\cdot\underbrace{(X-P)}_{\text{预测误差}}\times\begin{cases}(1-c) & X=1\ (\text{答对打折})\\ 1 & X=0\end{cases}$$

$$\theta'' \;=\; (1-w)\,\theta' + w\cdot 0,\qquad w=\frac{0.012}{1+0.12n}\cdot\frac{\tau_{\text{prior}}}{\tau_{\text{post}}}$$

**背景**：核心项 $(X-P)$ 正是**对数似然的梯度** $\partial\ln L/\partial\theta=X-P$，所以该更新等价于对 $\theta$ 做**一步随机梯度上升**（SGD），与 Elo 等级分（1959）、Widrow-Hoff LMS 自适应滤波同源——"实际减预期"驱动修正。步长衰减 $K/(1+cn)$ 是 Robbins-Monro（1951）随机逼近的经典条件，保证估计收敛；答对打折 $(1-c)$ 对应 3PL 似然中"蒙对"贡献更小的不对称性。收缩项 $w$ 是经验贝叶斯（Empirical Bayes, Efron & Morris 1975）：以 $N(0,1)$ 为先验，数据少时把估计轻轻拉回均值，抑制小样本方差。

*教师直觉：难题答对约 $+0.25$，易题答错约 $-0.25$；做满20题后每题只动 $\approx 0.10$，分数趋于稳定。*

#### 公式5：批量复盘 —— 后验众数估计（MAP）`adaptive_engine.py:171 estimate_theta_map`

$$\hat{\theta}_{MAP} \;=\; \arg\max_\theta \Big[\sum_i X_i\ln P_i+(1-X_i)\ln(1-P_i)\Big]\;-\;\frac{(\theta-\mu_0)^2}{2\sigma_0^2}$$

用 Newton–Raphson 迭代求解：$\theta_{k+1}=\theta_k-\dfrac{\ell'(\theta_k)}{\ell''(\theta_k)}$。

**背景**：方括号内是 $n$ 道题的伯努利对数似然（Birnbaum 的联合极大似然 JMLE 思想），第二项是高斯先验的对数密度。相比逐题 SGD，批量 MAP 用全部作答一次性求解，是无偏性更好、收敛更快（通常3~5轮迭代）的标准IRT报告方法；其曲率 $-\ell''$ 直接给出报告用标准误。

#### 公式6：会话判定 `adaptive_engine.py:302 evaluate_session`

$$\text{accuracy}=\frac{\text{correct}}{\text{total}}\;\Rightarrow\;
\begin{cases}
\ge 90\% & \texttt{EXCELLENT}\to\text{解锁 DAG 子节点}\\
70{-}89\%\ \text{且}\ \Delta\theta>0.3 & \texttt{GOOD}\\
<90\% & \texttt{NEEDS\_PRACTICE}
\end{cases}$$

解锁同时校验知识图谱前置：`knowledge_graph.py:177 can_unlock(code, unlocked_set)` 要求子节点全部父节点已解锁（拓扑闭包）。

### A3. 选题与推荐的数学

建卷时 `app.py:573`：

$$\text{score}_i = I(\theta, b_i),\qquad \text{选 } \arg\max_{i:\,|b_i-b^*|\le\varepsilon}\ \big[\ \text{score}_i,\ \text{times\_wrong}_i\ \big]$$

**背景**：这是 CAT 文献中的 *maximum information item selection*（Lord 1980），配合"错题优先"作为次级排序实现间隔重复效应；跨章推荐按最低 mastery × 最高 SE 排序，即"最没把握的章节优先补"。

### A4. 题参自校准（让 $b$ 越用越准）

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

### A5. 教师复盘用例（小明 `A-02` 5题，$\theta_0=0$，$b^*=-0.31$）

| 题 | 档位 $b$ | $P(\theta_t,b)$ | 作答 | 预测误差 $X-P$ | $K_{\text{eff}}$ | $\theta'$ | SE |
|---|---|---|---|---|---|---|---|
| 1 Easy | $-1.3$ | $P(0,-1.3)=0.79$ | ✅ | $+0.16$ | 0.41 | $0.08$ | 0.92 |
| 2 Moderate | $-0.3$ | $P(0.08,-0.3)=0.59$ | ✅ | $+0.31$ | 0.41 | $0.19$ | 0.93 |
| 3 Demanding | $0.6$ | $P(0.19,0.6)=0.40$ | ❌ | $-0.40$ | 0.41 | $-0.03$ | 0.93 |
| 4 Very demanding | $1.6$ | $P(-0.03,1.6)=0.16$ | ✅ | $+0.63$ | 0.42 | $0.15$ | 0.94 |
| 5 Demanding | $0.6$ | $P(0.15,0.6)=0.39$ | ❌ | $-0.39$ | 0.42 | $0.00$ | 0.95 |

结算 $3/5=60\%\to$ `NEEDS_PRACTICE` 不解锁；若 $5/5$ 则 $\theta:0\to0.83$、增益 $0.33$、mastery $69\%$、SE $0.68$、MAP $1.02\to$ `EXCELLENT` 解锁 `A-03/A-04`，下组 $b^*\approx0.52$。

> **给教研的启示**：$\theta$ 增长的充要条件不是"多做"，而是多做 **"$b\approx\theta-0.3$ 且做对"** 的题；$SE$ 决定掌握度是否可信——$SE>0.6$ 时请加练至 $SE<0.35$ 再解读百分比。

---

> 代码锚点：`adaptive_engine.py:44/62/85/125/171/282` `models.py:68/154` `app.py:44/56/413/534/643/750` `prompt_defaults.py:14 REVIEW_SYSTEM_ZH`。

---

## 附录B：技术说明（开发者向）

### B1. 技术栈与架构

| 层 | 选型 | 说明 |
|---|---|---|
| 后端 | Python 3.10+ / Flask 3 / Flask-SQLAlchemy / Flask-CORS | 单体 `backend/app.py`（约3800行），无蓝图，路由即模块 |
| 数据库 | SQLite（默认 `dse_math.db`）/ PostgreSQL（`DATABASE_URL` 可切换） | `_uuid_column()` 兼容两种方言的 UUID 主键 |
| ORM 迁移 | 无 Alembic；启动时 `_migrate_users()` 幂等 `PRAGMA table_info` + `ALTER TABLE` 补列 | 新增列需在此登记 |
| 前端 | Vue 3 (Options API, 全局构建) + 原生 JS 组件 + KaTeX auto-render | 无打包器，`frontend/index.html` 直接 `<script>` 引入 |
| AI | OpenAI 兼容 Chat API（DeepSeek/GPT-4o/Gemini 等）；Vision 模型解析图片，文字模型解析 Markdown | 双通道设置分离：`ImageParseLLMSettings`(Vision) vs `LLMSettings`(文字) |
| OCR | MinerU 在线/本地 API（可选） | PDF→Markdown→LLM 结构化两段式 |
| PDF 处理 | PyMuPDF(fitz) 按 200dpi 渲染每页 PNG | `POST /api/upload/image` 自动转换 |
| 鉴权 | 内存 token（`secrets.token_hex(32)` → `_auth_tokens` dict），Bearer Header | **重启失效**；生产应换 JWT/Redis |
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
│   ├── app.py                      # 全部路由 + 业务逻辑 + 启动迁移（约3800行）
│   ├── models.py                   # SQLAlchemy 11表模型 + 四档难度映射 + 插入事件钩子
│   ├── adaptive_engine.py          # IRT 引擎：ICC/信息量/SGD更新/MAP/最优难度/会话判定
│   ├── llm_service.py              # LLM 封装：出题/AI审题/查重/标签校验/Vision解析/MD解析(SSE)
│   ├── prompt_defaults.py          # 默认提示词 vision/markdown/review × zh/en
│   ├── knowledge_graph.py          # 14节点 DAG：拓扑排序/can_unlock/get_children
│   ├── question_bank.py            # 内置静态兜底题库
│   ├── seed_db.py                  # 首次初始化种子脚本
│   ├── test_system.py              # 10个端到端用例（内存SQLite）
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
| `student_knowledge_states` | PK(student_id,knowledge_code), **theta_ability**, is_unlocked | 【用户】每生每章能力状态 |
| `practice_sessions` | UUID pk, target_difficulty, **initial_theta**(快照), correct_count | 【用户】一次练习 |
| `session_questions` | order_index, **question_difficulty**(逐题b，建卷时取校准b或锚点), raw_ai_json(JSON), student_answer/is_correct, theta_before(答题前θ，校准用) | 【用户】会话内逐题流水 |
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
| `GET /api/knowledge-graph?student_id=` | auth | 14章 + theta/mastery/se/confidence/unlocked |
| `POST /api/sessions` `{knowledge_code,count,mode}` | auth | 建卷：`target_b=get_next_difficulty(θ,1,0.25)`；选题优先级 真題(times_wrong↓)→AI生成(few-shot真题)→其他类型→静态题库 |
| `GET /api/sessions/<id>/questions` | 属主 | 取题（含正确答案与解析，前端控制展示时机）|
| `POST /api/questions/<id>/answer` `{answer}` | 属主 | 判分→`update_theta(θ,b,X,a,c,attempts)`→times_wrong++→返回 new_theta/gain/se/mastery |
| `POST /api/sessions/<id>/complete` | 属主 | 批量MAP复估→evaluate_session→EXCELLENT 时按 DAG 自动解锁子节点 |
| `POST /api/sessions/<id>/retry-wrong` | 属主 | 错题重组新会话 |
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
读state(theta) → b*=θ-0.31 → PracticeSession(initial_theta快照)
→ Step1 UserQuestion真題 by times_wrong DESC（continue模式先排除已见）
→ Step2 LLM.generate_questions(difficulty=b*, examples=随机3道真題)
→ Step3 其他question_type补足 → Step4 QUESTION_BANK兜底
→ SessionQuestion(question_difficulty=q.difficulty_b or target_b) 逐题b落库
```

**作答更新**（`submit_answer`）：
```
判分X → prior_attempts=count(已答) → update_theta(θ,b,X,a,c,n) 
→ get_standard_error/get_mastery → commit → 返回{new_theta,gain,expected_p,se,mastery}
```

**结算解锁**（`complete_session`）：
```
status=COMPLETED → MAP(responses,diffs) → evaluate_session(acc, θ_before=initial_theta, SE)
→ EXCELLENT: get_children(code) ∩ can_unlock(all parents unlocked) → is_unlocked=True
→ 返回 map_theta/map_se/mastery/next_difficulty/unlocked_next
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
cd backend && python test_system.py        # 10用例端到端（内存库，含IRT边界/DAG拓扑）
python seed_db.py                          # 生产库初始化种子
```

- **备份**：`dse_math.db` 单文件冷拷贝即可；`uploads/` 存题目图。
- **缓存失效**：改解析逻辑后递增 `PARSE_CACHE_VERSION`。
- **加列**：在 `_migrate_users()` 加一段 `PRAGMA table_info` + `ALTER TABLE`。
- **已知限制**：token 内存态重启即失效；Flask dev server 单进程（生产建议 gunicorn/waitress + 反代）；AI 生成题目质量依赖所配模型，审查闭环（review→apply-fix→人工approve）不可跳过。

### B9. 安全要点

- 图片服务 `serve_image` 校验文件名防路径穿越；上传白名单扩展名+16MB上限。
- API Key 仅存本地 DB，GET 接口脱敏为前8位+****。
- 密码哈希存储；学生导出CSV会**重置全部学生密码**（一次性口令交付）。
- CORS 白名单 `localhost:3000/5000/5001/5173`。

