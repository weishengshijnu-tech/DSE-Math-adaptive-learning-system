===============================================================
  HKDSE 數學自適應刷題系統 — 部署說明
  HKDSE Math Adaptive Practice System — Deployment Guide
===============================================================

【系統要求 / Requirements】

  - Windows 10 或更高版本
  - Python 3.10 或更高版本
    下載: https://www.python.org/downloads/
    安裝時務必勾選 "Add Python to PATH"！

【快速開始 / Quick Start】

  1. 將整個資料夾複製到目標電腦
  2. 雙擊 start.bat
  3. 首次運行會自動：
     - 建立 Python 虛擬環境
     - 安裝所有依賴套件
     - 初始化資料庫
  4. 瀏覽器會自動打開 http://localhost:5001
  5. 使用預設帳號登入：
     - 教師帳號: admin / admin123
     - 學生帳號: student1 / 123456

【資料說明 / Data】

  - 資料庫: backend/dse_math.db (SQLite，無需安裝資料庫)
  - 上傳圖片: backend/uploads/
  - 所有用戶資料、題庫、練習記錄都在 dse_math.db 中

【LLM 設定 / LLM Configuration】

  首次登入後，進入「設置」頁面配置 AI 模型：
  - API 地址: 支援 OpenAI 兼容的 API（DeepSeek、OpenAI 等）
  - API Key: 您的 API 金鑰
  - 模型名稱: 如 deepseek-chat、gpt-4o 等

【常見問題 / FAQ】

  Q: 雙擊 start.bat 閃退？
  A: 右鍵選擇「以管理員身分執行」，或確認 Python 已加入 PATH。

  Q: pip install 失敗？
  A: 檢查網路連線，或嘗試使用鏡像源：
     pip install -r backend\requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

  Q: 如何備份資料？
  A: 複製 backend/dse_math.db 檔案即可。

  Q: 如何遷移到新電腦？
  A: 複製整個資料夾，包含 dse_math.db，雙擊 start.bat 即可。

【停止服務 / Stop】

  在命令列視窗按 Ctrl+C 即可停止伺服器。

===============================================================
