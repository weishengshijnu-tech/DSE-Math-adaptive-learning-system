# DSE 數學卷二（MCQ）導入記錄

導入時間：2026-11-03 20:06（本地）
題庫來源：`~/Library/Application Support/DSEUnifiedBank/custom-bank`（DSE 統一題庫 App，只讀）
導入腳本：`backend/import_unified_bank.py`
目標資料庫：`backend/dse_math.db`（SQLite）

## 一、導入範圍

來源 `questions.json` 共 3569 條記錄，篩選條件 `paperType == "卷二"` 且 `difficultyBasis` 以「答对率」開頭（即帶全港答對率標籤的真題）：

| 項目 | 數量 |
|---|---|
| 來源符合條件的記錄 | 1170 |
| 成功導入 | 1170（新增 1170 / 更新 0） |
| 跳過 | 0 |
| 有問題（不上架） | 0 |
| 其中中文版 `zh-HK` | 585 |
| 其中英文版 `en` | 585 |
| 中英配對完整的 `pair_key` | 585 對，無單側缺失 |

年份覆蓋 2012–2024 共 13 年，每年 90 題（中英各 45），全部標記 `question_type = 真題`、`is_approved = 1`。

難度分佈（DSE 四檔 2:3:3:2）：easy 210 / moderate 398 / demanding 424 / very_demanding 138。

### 各知識點題數（中文版，英文版完全對稱）

| 知識點 | 題數 | 知識點 | 題數 |
|---|---|---|---|
| A-01 多項式與因式定理 | 55 | G-07 軌跡與極坐標 | 18 |
| A-02 一元二次方程 | 26 | G-08 變換與對稱 | 12 |
| A-03 數列 | 24 | M-01 度量 | 34 |
| A-04 指數與對數 | 35 | P-01 概率 | 37 |
| A-05 數與近似 | 27 | S-01 統計圖表 | 13 |
| A-06 一次方程與不等式 | 30 | S-02 集中趨勢 | 16 |
| A-07 線性規劃 | 11 | S-03 離差度量 | 26 |
| A-08 百分法、率與比及變分 | 37 | G-05 三角形與多邊形 | 55 |
| A-09 複數 | 13 | G-06 圓的基本性質 | 30 |
| G-01 坐標幾何：直線 | 23 | G-02 坐標幾何：圓 | 22 |
| G-03 三角 | 41 | | |

## 二、數據處理

- **題幹/選項/解析**：保留原始 LaTeX 源碼，寫入 `raw_ai_json.format = "latex"`，前端用 MathJax 排版（`\( … \)` 行內、`\[ … \]` 行間，刻意不把 `$` 當界定符，避免港元 `\$` 誤判）。
- **題號**：`DSE-2012-P2-Q01-TC` → `exam_year=2012`、`question_number=Q1`、`pair_key=DSE-2012-P2-Q01`；中英兩版共用 `pair_key`，同一會話不會同時抽到同一題的兩個語言版本。
- **難度**：`difficulty` 1/2a/2b/3 映射到 easy/moderate/demanding/very_demanding，同時寫入 IRT 錨點 b（-1.3 / -0.3 / 0.6 / 1.6）。
- **圖形**：316 條題目含 `\includegraphics`，複製到 `backend/uploads/` 並改名為 `dseu_<題號>_<原檔名>`；28 條含 TikZ，用 `xelatex -no-pdf` + `dvisvgm --no-fonts` 編譯成 SVG 後同樣落地。共 384 個圖片引用，**0 缺失**。
- **答對率**：從 tags 的「答对率: NN%」解析後寫入 `hk_correct_rate`，可在題庫頁核對。

## 三、驗證結果

| 檢查項 | 結果 |
|---|---|
| 導入預演（--dry-run） | 1170 可導入 / 0 跳過 / 0 圖形問題 |
| 資料庫行數 | 1170，中英各 585，全部 approved |
| 圖片落地 | 384 引用 / 0 缺失；`/api/images/<file>` 回 200（SVG 為 `image/svg+xml`） |
| LaTeX 轉換離線掃描 | 1170 題 × 7020 個欄位：0 個未識別命令、0 個標籤失衡、0 個殘留佔位符 |
| 瀏覽器實測（Chrome headless + CDP） | 60 道真題走生產渲染路徑：876 個 MathJax SVG、0 個 `mjx-merror`、0 個控制台錯誤、11 張圖全部載入成功 |
| 難點抽樣 | 2021-Q17（I/II/III 列表）、2019-Q14（配圖）、2012-Q38（選項為圖）、2021-Q28（表格）均正常 |
| 後端回歸測試 | `pytest backend/test_system.py` → 25 passed |

## 四、解析補齊（2026-11-03 晚）

原題庫中「只有答案行、沒有步驟」的中文題共 **139 道**，已補 **123 道**，剩 16 道（原因見 `docs/待補解析清單.md`）。

| 項目 | 數字 |
|---|---|
| 補寫解析 | 123 道 |
| 平均長度 | 約 407 字 |
| 寫回方式 | 直接改源檔 `questions.json`，只追加「解析」段落，原有答案行及其餘欄位一字不動 |
| 安全檢查 | 寫入前備份（`questions.json.bak-solutions-*`、`bak-presolutions-*`）；寫入後逐條比對，除 `solutionText` 外所有欄位完全相同；記錄總數 3569 不變 |
| 渲染驗證 | 123 段全部走生產渲染路徑（`KatexRender.htmlSolution` + MathJax）→ 1634 個公式、`mjx-merror` = 0、未識別命令 = 0 |
| 資料庫 | 重新導入：1170 條全部刷新（新增 0、更新 1170），中文題仍缺解析 16 / 585 |

格式沿用題庫既有寫法：

```
答案：\textbf{A}（全港答對率 58\%）

\textbf{解析}（AI 生成，僅供參考）

\begin{enumerate}
\item[1.] ……
\end{enumerate}
```

## 五、注意事項

- **題目歸屬**：導入時腳本會把題目掛在「第一個教師帳號」名下（`_pending_review_owner_id()`）。本次庫裡第一個教師是測試帳號 `test_teacher`(id=2)，已手動改掛到 `admin`(id=3)，否則管理員登入「題庫管理」會看到 0 題。如日後重建資料庫，建議先確認教師帳號順序再導入。
- **練習抽題不看歸屬**：`_lang_bank_query()` 只按 knowledge_code + is_approved + language 過濾，所以學生端練習能正常抽到這批題，與掛在誰名下無關。
- **重複導入安全**：腳本按 `(pair_key, language)` 更新而非新增，可反覆執行。
- **環境**：本機原本的 `venv/` 是 Windows 版（`Scripts/`、`Lib/`），macOS 無法使用，已另建 `.venv/`（Python 3.13 + Flask 3.1.3）。

## 六、瀏覽器實測（ego-browser，真實點擊流程）

以 `admin` 帳號登入，走完整條使用者路徑：

| 路徑 | 結果 |
|---|---|
| 題庫管理列表 | 共 1170 題；語言篩選正常；表格「圖片」列顯示題目圖片數 |
| 編輯預覽 / 全屏預覽 | 題幹、選項、圖形均正確渲染，`mjx-merror` = 0 |
| 練習（G-05 三角形與多邊形，5 題） | 2019 Q17、2022 Q19、2019 Q18、2022 Q20、2022 Q18 全部正常 |
| 作答後解析 | 正確答案高亮、解析區排版正常 |
| 成績頁答題回顧 | 5 條記錄全部帶圖帶公式，`mjx-merror` = 0、未識別命令 = 0 |

圖形抽樣：2019 Q17（三角形角度圖）、2022 Q19（等邊三角形）、2019 Q18（平行線配置）、2022 Q20（平行四邊形角度）、2022 Q18（長方形垂足）——全部與原卷一致，標註點 A–E 齊全；TikZ 編譯的 2021 Q19 向量圖在放大預覽下線條清晰無鋸齒。

截圖：`docs/ego-quiz-2019Q17.png`（練習畫面）、`docs/ego-result-review.png`（答題回顧）、`docs/ego-tikz-fullscreen.png`（TikZ 圖放大）。

### 實測中修掉的問題

- 語言篩選下拉顯示原始 key（`langZh` / `langEn`）：`i18n.js` 缺這兩個翻譯鍵，已補上「中文／英文」「Chinese／English」。

### 實測中發現的資料限制（非渲染問題）

- 585 道中文題中，**139 題的解析只有「答案：X（全港答對率 NN%）」這一行**，沒有詳細步驟；其餘 446 題有完整解析（中位長度 593 字）。這是來源題庫本身的內容缺口，前端顯示正常。

## 七、重跑方式

```bash
cd backend
../.venv/bin/python import_unified_bank.py --dry-run --report /tmp/report.md   # 只檢查
../.venv/bin/python import_unified_bank.py --report docs/DSE卷二導入報告.md     # 正式導入/更新
```
