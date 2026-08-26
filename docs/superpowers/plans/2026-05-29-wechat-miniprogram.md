# DSE 刷题系统微信小程序 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a WeChat Mini Program (uni-app) student frontend for the existing DSE math practice system, with backend deployed via WeChat Cloud Hosting Docker.

**Architecture:** uni-app (Vue3) frontend with TOWXML for math rendering, calling existing Flask REST API. Backend gets 2 new endpoints (wx-login, leaderboard) and Docker packaging. No changes to existing endpoints.

**Tech Stack:** uni-app, Vue3, TOWXML, Flask (existing), Docker, gunicorn

---

## File Structure

### Backend (modify existing)
- `backend/config.py` — add WX_APPID, WX_SECRET
- `backend/models.py` — add wx_openid field to User
- `backend/app.py` — add wx-login endpoint, leaderboard endpoint, migration
- `backend/Dockerfile` — new, Docker packaging
- `backend/.dockerignore` — new

### Frontend (new uni-app project)
- `miniprogram/App.vue` — app entry
- `miniprogram/main.js` — Vue entry
- `miniprogram/manifest.json` — uni-app config
- `miniprogram/pages.json` — routes + tabBar
- `miniprogram/uni.scss` — global styles
- `miniprogram/utils/api.js` — API client with auto-retry on 401
- `miniprogram/utils/auth.js` — wx.login flow
- `miniprogram/utils/config.js` — BASE_URL config
- `miniprogram/pages/index/index.vue` — knowledge graph (home)
- `miniprogram/pages/practice/practice.vue` — quiz interface
- `miniprogram/pages/result/result.vue` — session results
- `miniprogram/pages/leaderboard/leaderboard.vue` — rankings
- `miniprogram/pages/history/history.vue` — practice history + wrong questions
- `miniprogram/pages/dashboard/dashboard.vue` — learning stats
- `miniprogram/components/towxml/` — TOWXML library (third-party)
- `miniprogram/components/question-card.vue` — question display with TOWXML
- `miniprogram/components/option-item.vue` — answer option

---

## Task 1: Backend — Add wx_openid to User model

**Files:**
- Modify: `backend/models.py:199-210`
- Modify: `backend/config.py:55-58`
- Modify: `backend/app.py:103-120`

- [ ] **Step 1: Add wx_openid column to User model**

In `backend/models.py`, add `wx_openid` field after `is_active`:

```python
class User(Base):
    """Teacher and student accounts."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(128), nullable=False)
    role = Column(String(20), nullable=False, default="student")
    display_name = Column(String(100))
    is_active = Column(Boolean, default=True)
    wx_openid = Column(String(64), unique=True, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
```

- [ ] **Step 2: Add WeChat config to config.py**

In `backend/config.py`, add after `CORS_ORIGINS`:

```python
    # WeChat Mini Program
    WX_APPID = os.getenv("WX_APPID", "")
    WX_SECRET = os.getenv("WX_SECRET", "")
```

- [ ] **Step 3: Add migration for wx_openid column**

In `backend/app.py`, inside `_migrate_users()`, add after the existing `db.create_all()` call:

```python
def _migrate_users():
    with app.app_context():
        db.create_all()
        # Migrate: add wx_openid column if missing
        try:
            cols = [r[1] for r in db.session.execute(text("PRAGMA table_info(users)")).fetchall()]
            if "wx_openid" not in cols:
                db.session.execute(text("ALTER TABLE users ADD COLUMN wx_openid VARCHAR(64)"))
                db.session.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_wx_openid ON users(wx_openid) WHERE wx_openid IS NOT NULL"))
                db.session.commit()
        except Exception:
            pass
        # ... existing admin creation code ...
```

- [ ] **Step 4: Verify backend still starts**

Run: `cd backend && python app.py`
Expected: Server starts on port 5001 without errors.

---

## Task 2: Backend — Add wx-login endpoint

**Files:**
- Modify: `backend/app.py:131-150` (add after existing login endpoint)

- [ ] **Step 1: Add wx-login endpoint**

In `backend/app.py`, add after the existing `/api/auth/login` endpoint:

```python
@app.route("/api/auth/wx-login", methods=["POST"])
def auth_wx_login():
    data = request.json
    if not data or "code" not in data:
        return jsonify({"error": "請提供微信登入碼"}), 400

    code = data["code"]
    appid = app.config.get("WX_APPID", "")
    secret = app.config.get("WX_SECRET", "")

    if not appid or not secret:
        return jsonify({"error": "微信登入未配置"}), 500

    # Exchange code for openid via WeChat API
    try:
        import requests as req
        wx_resp = req.get(
            "https://api.weixin.qq.com/sns/jscode2session",
            params={
                "appid": appid,
                "secret": secret,
                "js_code": code,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
        wx_data = wx_resp.json()
    except Exception as e:
        return jsonify({"error": f"微信服務請求失敗: {str(e)}"}), 502

    openid = wx_data.get("openid")
    if not openid:
        return jsonify({"error": "微信登入失敗", "detail": wx_data.get("errmsg", "")}), 401

    # Find or create user by openid
    user = User.query.filter_by(wx_openid=openid).first()
    if not user:
        # Generate a unique username from openid
        username = f"wx_{openid[:8]}"
        user = User(
            username=username,
            password_hash=generate_password_hash(secrets.token_hex(16)),
            wx_openid=openid,
            role="student",
            display_name="微信用戶",
        )
        db.session.add(user)
        db.session.commit()
        # Initialize knowledge states for new user
        from knowledge_graph import KNOWLEDGE_GRAPH
        for topic in KNOWLEDGE_GRAPH:
            state = StudentKnowledgeState(
                student_id=user.id,
                knowledge_code=topic["code"],
                is_unlocked=True,
                theta_ability=0.0,
            )
            db.session.add(state)
        db.session.commit()

    if not user.is_active:
        return jsonify({"error": "帳號已被停用"}), 403

    token = _generate_token(user.id)
    return jsonify({
        "token": token,
        "user": {
            "id": user.id,
            "username": user.username,
            "role": user.role,
            "display_name": user.display_name or user.username,
        },
    })
```

- [ ] **Step 2: Test endpoint exists (manual verification)**

Run: `cd backend && python -c "from app import app; print([r.rule for r in app.url_map.iter_rules() if 'wx-login' in r.rule])"`
Expected: `['/api/auth/wx-login']`

---

## Task 3: Backend — Add leaderboard endpoint

**Files:**
- Modify: `backend/app.py` (add before `if __name__` block)

- [ ] **Step 1: Add leaderboard endpoint**

In `backend/app.py`, add before the `# ── Entry point` section:

```python
@app.route("/api/leaderboard")
@require_auth
def get_leaderboard():
    period = request.args.get("period", "all")

    # Calculate time cutoff
    now = datetime.now(timezone.utc)
    if period == "week":
        from datetime import timedelta
        cutoff = now - timedelta(days=7)
    elif period == "month":
        from datetime import timedelta
        cutoff = now - timedelta(days=30)
    else:
        cutoff = None

    # Query completed sessions
    query = PracticeSession.query.filter_by(status="COMPLETED")
    if cutoff:
        query = query.filter(PracticeSession.created_at >= cutoff)
    sessions = query.all()

    # Aggregate per student
    student_stats = {}
    for s in sessions:
        sid = s.student_id
        if sid not in student_stats:
            student_stats[sid] = {"total_questions": 0, "total_correct": 0}
        student_stats[sid]["total_questions"] += s.total_questions
        student_stats[sid]["total_correct"] += s.correct_count

    # Build ranking list
    rankings = []
    for sid, stats in student_stats.items():
        user = db.session.get(User, sid)
        if not user or not user.is_active:
            continue
        tq = stats["total_questions"]
        tc = stats["total_correct"]
        acc = round(tc / tq * 100, 1) if tq > 0 else 0
        rankings.append({
            "user_id": sid,
            "display_name": user.display_name or user.username,
            "total_questions": tq,
            "accuracy": acc,
        })

    # Sort: primary by total_questions desc, secondary by accuracy desc
    rankings.sort(key=lambda x: (-x["total_questions"], -x["accuracy"]))

    # Add rank numbers and find current user
    my_rank = None
    for i, r in enumerate(rankings[:50]):
        r["rank"] = i + 1
        if r["user_id"] == g.user.id:
            my_rank = i + 1

    # If current user not in top 50, find their rank
    if my_rank is None:
        for i, r in enumerate(rankings):
            if r["user_id"] == g.user.id:
                my_rank = i + 1
                break

    my_stats = next((r for r in rankings if r["user_id"] == g.user.id), None)

    return jsonify({
        "my_rank": my_rank,
        "my_stats": my_stats,
        "rankings": rankings[:50],
    })
```

- [ ] **Step 2: Verify endpoint compiles**

Run: `cd backend && python -c "from app import app; print([r.rule for r in app.url_map.iter_rules() if 'leaderboard' in r.rule])"`
Expected: `['/api/leaderboard']`

---

## Task 4: Backend — Docker packaging

**Files:**
- Create: `backend/Dockerfile`
- Create: `backend/.dockerignore`

- [ ] **Step 1: Create Dockerfile**

Create `backend/Dockerfile`:

```dockerfile
FROM python:3.10-slim
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn

COPY . .
RUN python seed_db.py

EXPOSE 5001
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:5001", "--timeout", "120", "app:app"]
```

- [ ] **Step 2: Create .dockerignore**

Create `backend/.dockerignore`:

```
__pycache__
*.pyc
*.db
uploads/
.env
```

- [ ] **Step 3: Test Docker build**

Run: `cd backend && docker build -t dse-math-backend .`
Expected: Build succeeds.

---

## Task 5: Frontend — Initialize uni-app project

**Files:**
- Create: `miniprogram/` directory with all scaffolding files

- [ ] **Step 1: Create project structure**

Create the following directory structure:

```
miniprogram/
├── pages/
│   ├── index/
│   ├── practice/
│   ├── result/
│   ├── leaderboard/
│   ├── history/
│   └── dashboard/
├── components/
├── utils/
├── static/
```

- [ ] **Step 2: Create manifest.json**

Create `miniprogram/manifest.json`:

```json
{
  "name": "DSE數學刷題",
  "appid": "",
  "description": "DSE數學自適應練習系統",
  "versionName": "1.0.0",
  "versionCode": "100",
  "mp-weixin": {
    "appid": "",
    "setting": {
      "urlCheck": false
    },
    "usingComponents": true
  }
}
```

- [ ] **Step 3: Create pages.json**

Create `miniprogram/pages.json`:

```json
{
  "pages": [
    {
      "path": "pages/index/index",
      "style": { "navigationBarTitleText": "DSE數學刷題" }
    },
    {
      "path": "pages/practice/practice",
      "style": { "navigationBarTitleText": "練習" }
    },
    {
      "path": "pages/result/result",
      "style": { "navigationBarTitleText": "練習結果" }
    },
    {
      "path": "pages/leaderboard/leaderboard",
      "style": { "navigationBarTitleText": "刷題排行榜" }
    },
    {
      "path": "pages/history/history",
      "style": { "navigationBarTitleText": "練習歷史" }
    },
    {
      "path": "pages/dashboard/dashboard",
      "style": { "navigationBarTitleText": "我的學習" }
    }
  ],
  "globalStyle": {
    "navigationBarTextStyle": "white",
    "navigationBarBackgroundColor": "#4A90D9",
    "backgroundColor": "#F5F5F5"
  },
  "tabBar": {
    "color": "#999999",
    "selectedColor": "#4A90D9",
    "backgroundColor": "#FFFFFF",
    "borderStyle": "black",
    "list": [
      {
        "pagePath": "pages/index/index",
        "text": "圖譜"
      },
      {
        "pagePath": "pages/practice/practice",
        "text": "練習"
      },
      {
        "pagePath": "pages/leaderboard/leaderboard",
        "text": "排行"
      },
      {
        "pagePath": "pages/history/history",
        "text": "歷史"
      },
      {
        "pagePath": "pages/dashboard/dashboard",
        "text": "我的"
      }
    ]
  }
}
```

- [ ] **Step 4: Create App.vue**

Create `miniprogram/App.vue`:

```vue
<script>
export default {
  onLaunch() {
    console.log('App Launch')
  },
  onShow() {},
  onHide() {}
}
</script>

<style>
page {
  background-color: #F5F5F5;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  color: #333;
}
</style>
```

- [ ] **Step 5: Create main.js**

Create `miniprogram/main.js`:

```javascript
import App from './App'

const app = createApp(App)
app.mount('#app')
```

- [ ] **Step 6: Create uni.scss**

Create `miniprogram/uni.scss`:

```scss
$brand-color: #4A90D9;
$success-color: #52C41A;
$danger-color: #FF4D4F;
$warning-color: #FAAD14;
$text-color: #333333;
$text-secondary: #666666;
$bg-color: #F5F5F5;
$card-bg: #FFFFFF;
$border-color: #E8E8E8;
```

---

## Task 6: Frontend — API layer and auth

**Files:**
- Create: `miniprogram/utils/config.js`
- Create: `miniprogram/utils/auth.js`
- Create: `miniprogram/utils/api.js`

- [ ] **Step 1: Create config.js**

Create `miniprogram/utils/config.js`:

```javascript
const CONFIG = {
  // WeChat Cloud Hosting domain - replace with your actual domain
  BASE_URL: 'https://your-app-id.cloudrun.jcloudcloudbss.com'
}

export default CONFIG
```

- [ ] **Step 2: Create auth.js**

Create `miniprogram/utils/auth.js`:

```javascript
import CONFIG from './config.js'

let loginPromise = null

export function wxLogin() {
  if (loginPromise) return loginPromise

  loginPromise = new Promise((resolve, reject) => {
    uni.login({
      provider: 'weixin',
      success: (loginRes) => {
        uni.request({
          url: `${CONFIG.BASE_URL}/api/auth/wx-login`,
          method: 'POST',
          data: { code: loginRes.code },
          success: (res) => {
            if (res.statusCode === 200 && res.data.token) {
              uni.setStorageSync('token', res.data.token)
              uni.setStorageSync('user', res.data.user)
              resolve(res.data)
            } else {
              reject(new Error(res.data.error || '登入失敗'))
            }
          },
          fail: (err) => {
            reject(new Error('網絡請求失敗'))
          },
          complete: () => {
            loginPromise = null
          }
        })
      },
      fail: () => {
        loginPromise = null
        reject(new Error('微信登入失敗'))
      }
    })
  })

  return loginPromise
}

export function getToken() {
  return uni.getStorageSync('token') || ''
}

export function getUser() {
  return uni.getStorageSync('user') || null
}

export function isLoggedIn() {
  return !!getToken()
}

export function logout() {
  uni.removeStorageSync('token')
  uni.removeStorageSync('user')
}
```

- [ ] **Step 3: Create api.js**

Create `miniprogram/utils/api.js`:

```javascript
import CONFIG from './config.js'
import { getToken, wxLogin } from './auth.js'

let isRefreshing = false
let waitQueue = []

function request(url, options = {}) {
  return new Promise((resolve, reject) => {
    const token = getToken()
    uni.request({
      url: `${CONFIG.BASE_URL}${url}`,
      method: options.method || 'GET',
      data: options.data || {},
      header: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
        ...options.header
      },
      timeout: options.timeout || 15000,
      success: (res) => {
        if (res.statusCode === 401) {
          // Token expired, try re-login
          if (!isRefreshing) {
            isRefreshing = true
            wxLogin().then(() => {
              isRefreshing = false
              // Retry original request
              request(url, options).then(resolve).catch(reject)
              // Process queued requests
              waitQueue.forEach(cb => cb())
              waitQueue = []
            }).catch((err) => {
              isRefreshing = false
              waitQueue = []
              uni.showToast({ title: '登入已過期，請重新打開小程序', icon: 'none' })
              reject(err)
            })
          } else {
            waitQueue.push(() => {
              request(url, options).then(resolve).catch(reject)
            })
          }
          return
        }
        if (res.statusCode >= 200 && res.statusCode < 300) {
          resolve(res.data)
        } else {
          const errMsg = res.data?.error || `請求失敗 (${res.statusCode})`
          uni.showToast({ title: errMsg, icon: 'none' })
          reject(new Error(errMsg))
        }
      },
      fail: (err) => {
        uni.showToast({ title: '網絡連接失敗', icon: 'none' })
        reject(new Error('網絡連接失敗'))
      }
    })
  })
}

// Knowledge Graph
export function getKnowledgeGraph() {
  return request('/api/knowledge-graph')
}

// Practice Sessions
export function createSession(data) {
  return request('/api/sessions', { method: 'POST', data })
}

export function getSessionQuestions(sessionId) {
  return request(`/api/sessions/${sessionId}/questions`)
}

export function submitAnswer(questionId, answer) {
  return request(`/api/questions/${questionId}/answer`, {
    method: 'POST',
    data: { answer }
  })
}

export function completeSession(sessionId) {
  return request(`/api/sessions/${sessionId}/complete`, { method: 'POST' })
}

export function retryWrongSession(sessionId) {
  return request(`/api/sessions/${sessionId}/retry-wrong`, { method: 'POST' })
}

// Dashboard
export function getDashboard() {
  return request('/api/dashboard')
}

// Leaderboard
export function getLeaderboard(period = 'all') {
  return request(`/api/leaderboard?period=${period}`)
}
```

---

## Task 7: Frontend — Knowledge graph page (home)

**Files:**
- Create: `miniprogram/pages/index/index.vue`
- Create: `miniprogram/pages/index/index.json`

- [ ] **Step 1: Create index.json**

Create `miniprogram/pages/index/index.json`:

```json
{
  "navigationBarTitleText": "DSE數學刷題",
  "usingComponents": {}
}
```

- [ ] **Step 2: Create index.vue**

Create `miniprogram/pages/index/index.vue`:

```vue
<template>
  <view class="page">
    <!-- Header -->
    <view class="header">
      <text class="title">DSE 數學刷題</text>
      <text class="user-name" v-if="user">{{ user.display_name }}</text>
    </view>

    <!-- Loading -->
    <view v-if="loading" class="loading">
      <text>載入中...</text>
    </view>

    <!-- Knowledge Graph -->
    <view v-else class="graph-container">
      <!-- Module groups -->
      <view v-for="mod in modules" :key="mod.name" class="module-group">
        <text class="module-title">{{ mod.name }}</text>
        <view class="nodes-row">
          <view
            v-for="topic in mod.topics"
            :key="topic.code"
            class="node"
            :class="{ locked: !topic.is_unlocked, unlocked: topic.is_unlocked }"
            @tap="onNodeTap(topic)"
          >
            <text class="node-code">{{ topic.code }}</text>
            <text class="node-name">{{ topic.name }}</text>
            <view class="progress-bar">
              <view class="progress-fill" :style="{ width: topic.mastery + '%' }"></view>
            </view>
            <text class="mastery-text">{{ topic.mastery }}%</text>
          </view>
        </view>
      </view>
    </view>

    <!-- Bottom Sheet -->
    <view v-if="selectedTopic" class="mask" @tap="selectedTopic = null">
      <view class="sheet" @tap.stop>
        <view class="sheet-header">
          <text class="sheet-code">{{ selectedTopic.code }}</text>
          <text class="sheet-name">{{ selectedTopic.name }}</text>
        </view>
        <view class="sheet-info">
          <text class="sheet-module">模組：{{ selectedTopic.module }}</text>
          <text class="sheet-weight">DSE佔比：{{ selectedTopic.dse_weight }}</text>
          <text class="sheet-mastery">掌握度：{{ selectedTopic.mastery }}%</text>
          <text class="sheet-theta">能力值 θ：{{ selectedTopic.theta }}</text>
        </view>
        <view class="sheet-points" v-if="selectedTopic.core_points">
          <text class="points-title">核心考點：</text>
          <text v-for="(p, i) in selectedTopic.core_points" :key="i" class="point-item">• {{ p }}</text>
        </view>
        <view class="sheet-actions">
          <view class="count-picker">
            <text>題目數量：</text>
            <view class="count-btns">
              <view class="count-btn" @tap="questionCount = Math.max(1, questionCount - 1)">-</view>
              <text class="count-val">{{ questionCount }}</text>
              <view class="count-btn" @tap="questionCount = Math.min(20, questionCount + 1)">+</view>
            </view>
          </view>
          <view class="btn-primary" @tap="startPractice">
            <text class="btn-text">開始練習</text>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<script>
import { getKnowledgeGraph } from '../../utils/api.js'
import { getUser } from '../../utils/auth.js'

export default {
  data() {
    return {
      loading: true,
      topics: [],
      selectedTopic: null,
      questionCount: 5,
      user: null
    }
  },
  computed: {
    modules() {
      const groups = {}
      this.topics.forEach(t => {
        if (!groups[t.module]) groups[t.module] = []
        groups[t.module].push(t)
      })
      const nameMap = {
        'Number & Algebra': '數與代數',
        'Shape & Space': '圖形與空間',
        'Data Handling': '數據處理'
      }
      return Object.entries(groups).map(([name, topics]) => ({
        name: nameMap[name] || name,
        topics
      }))
    }
  },
  onLoad() {
    this.user = getUser()
    this.loadData()
  },
  onShow() {
    // Refresh data when returning from practice
    if (this.topics.length > 0) this.loadData()
  },
  methods: {
    async loadData() {
      try {
        this.topics = await getKnowledgeGraph()
      } catch (e) {
        console.error('Failed to load knowledge graph:', e)
      } finally {
        this.loading = false
      }
    },
    onNodeTap(topic) {
      if (!topic.is_unlocked) {
        uni.showToast({ title: '此知識點尚未解鎖', icon: 'none' })
        return
      }
      this.selectedTopic = topic
    },
    startPractice() {
      if (!this.selectedTopic) return
      uni.navigateTo({
        url: `/pages/practice/practice?code=${this.selectedTopic.code}&name=${encodeURIComponent(this.selectedTopic.name)}&count=${this.questionCount}`
      })
      this.selectedTopic = null
    }
  }
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #F5F5F5;
  padding-bottom: 120rpx;
}

.header {
  background: linear-gradient(135deg, #4A90D9, #357ABD);
  padding: 40rpx 30rpx 30rpx;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.title {
  font-size: 40rpx;
  font-weight: bold;
  color: #fff;
}

.user-name {
  font-size: 28rpx;
  color: rgba(255,255,255,0.8);
}

.loading {
  display: flex;
  justify-content: center;
  align-items: center;
  height: 400rpx;
}

.graph-container {
  padding: 20rpx;
}

.module-group {
  margin-bottom: 30rpx;
}

.module-title {
  font-size: 30rpx;
  font-weight: bold;
  color: #4A90D9;
  margin-bottom: 16rpx;
  display: block;
}

.nodes-row {
  display: flex;
  flex-wrap: wrap;
  gap: 16rpx;
}

.node {
  width: calc(50% - 8rpx);
  background: #fff;
  border-radius: 16rpx;
  padding: 20rpx;
  box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.08);
}

.node.locked {
  opacity: 0.5;
  background: #F0F0F0;
}

.node-code {
  font-size: 24rpx;
  color: #4A90D9;
  font-weight: bold;
  display: block;
}

.node-name {
  font-size: 28rpx;
  color: #333;
  margin: 8rpx 0;
  display: block;
}

.progress-bar {
  height: 12rpx;
  background: #E8E8E8;
  border-radius: 6rpx;
  margin: 10rpx 0 6rpx;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  background: linear-gradient(90deg, #4A90D9, #52C41A);
  border-radius: 6rpx;
  transition: width 0.3s;
}

.mastery-text {
  font-size: 22rpx;
  color: #999;
}

/* Bottom Sheet */
.mask {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0,0,0,0.5);
  z-index: 100;
  display: flex;
  align-items: flex-end;
}

.sheet {
  width: 100%;
  background: #fff;
  border-radius: 24rpx 24rpx 0 0;
  padding: 40rpx 30rpx;
  padding-bottom: calc(40rpx + env(safe-area-inset-bottom));
}

.sheet-header {
  margin-bottom: 20rpx;
}

.sheet-code {
  font-size: 28rpx;
  color: #4A90D9;
  font-weight: bold;
  margin-right: 12rpx;
}

.sheet-name {
  font-size: 36rpx;
  font-weight: bold;
  color: #333;
}

.sheet-info {
  margin-bottom: 20rpx;
}

.sheet-info text {
  display: block;
  font-size: 26rpx;
  color: #666;
  margin-bottom: 8rpx;
}

.sheet-points {
  margin-bottom: 30rpx;
}

.points-title {
  font-size: 26rpx;
  color: #333;
  font-weight: bold;
  display: block;
  margin-bottom: 8rpx;
}

.point-item {
  font-size: 24rpx;
  color: #666;
  display: block;
  margin-bottom: 4rpx;
}

.sheet-actions {
  margin-top: 20rpx;
}

.count-picker {
  display: flex;
  align-items: center;
  justify-content: center;
  margin-bottom: 30rpx;
  font-size: 28rpx;
}

.count-btns {
  display: flex;
  align-items: center;
  margin-left: 20rpx;
}

.count-btn {
  width: 60rpx;
  height: 60rpx;
  background: #F0F0F0;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 32rpx;
  color: #4A90D9;
}

.count-val {
  margin: 0 30rpx;
  font-size: 36rpx;
  font-weight: bold;
  min-width: 60rpx;
  text-align: center;
}

.btn-primary {
  background: linear-gradient(135deg, #4A90D9, #357ABD);
  border-radius: 16rpx;
  padding: 24rpx;
  text-align: center;
}

.btn-text {
  color: #fff;
  font-size: 32rpx;
  font-weight: bold;
}
</style>
```

---

## Task 8: Frontend — Practice page

**Files:**
- Create: `miniprogram/pages/practice/practice.vue`
- Create: `miniprogram/pages/practice/practice.json`
- Create: `miniprogram/components/question-card.vue`
- Create: `miniprogram/components/option-item.vue`

- [ ] **Step 1: Create practice.json**

Create `miniprogram/pages/practice/practice.json`:

```json
{
  "navigationBarTitleText": "練習",
  "usingComponents": {}
}
```

- [ ] **Step 2: Create option-item.vue**

Create `miniprogram/components/option-item.vue`:

```vue
<template>
  <view
    class="option"
    :class="{
      selected: selected && !submitted,
      correct: submitted && isCorrect,
      wrong: submitted && selected && !isCorrect,
      disabled: submitted
    }"
    @tap="onTap"
  >
    <text class="option-label">{{ label }}</text>
    <text class="option-text">{{ text }}</text>
    <text v-if="submitted && isCorrect" class="result-icon">✓</text>
    <text v-if="submitted && selected && !isCorrect" class="result-icon">✗</text>
  </view>
</template>

<script>
export default {
  props: {
    label: String,
    text: String,
    selected: Boolean,
    submitted: Boolean,
    correctAnswer: String
  },
  computed: {
    isCorrect() {
      return this.label === this.correctAnswer
    }
  },
  methods: {
    onTap() {
      if (this.submitted) return
      this.$emit('select', this.label)
    }
  }
}
</script>

<style scoped>
.option {
  display: flex;
  align-items: center;
  padding: 24rpx 20rpx;
  margin-bottom: 16rpx;
  background: #fff;
  border: 2rpx solid #E8E8E8;
  border-radius: 12rpx;
  transition: all 0.2s;
}

.option.selected {
  border-color: #4A90D9;
  background: #EBF5FF;
}

.option.correct {
  border-color: #52C41A;
  background: #F6FFED;
}

.option.wrong {
  border-color: #FF4D4F;
  background: #FFF2F0;
}

.option.disabled {
  opacity: 0.8;
}

.option-label {
  width: 56rpx;
  height: 56rpx;
  border-radius: 50%;
  background: #F0F0F0;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 28rpx;
  font-weight: bold;
  color: #666;
  margin-right: 20rpx;
  flex-shrink: 0;
  text-align: center;
  line-height: 56rpx;
}

.option.selected .option-label {
  background: #4A90D9;
  color: #fff;
}

.option.correct .option-label {
  background: #52C41A;
  color: #fff;
}

.option.wrong .option-label {
  background: #FF4D4F;
  color: #fff;
}

.option-text {
  flex: 1;
  font-size: 28rpx;
  color: #333;
  line-height: 1.5;
}

.result-icon {
  font-size: 36rpx;
  margin-left: 16rpx;
}
</style>
```

- [ ] **Step 3: Create question-card.vue**

Create `miniprogram/components/question-card.vue`:

```vue
<template>
  <view class="card">
    <!-- Question text -->
    <view class="question-text">
      <rich-text :nodes="renderedQuestion"></rich-text>
    </view>

    <!-- Question image -->
    <image
      v-if="question.image"
      :src="question.image"
      mode="widthFix"
      class="question-image"
    />

    <!-- Options -->
    <view class="options">
      <option-item
        v-for="opt in question.options"
        :key="opt.label"
        :label="opt.label"
        :text="opt.text"
        :selected="selectedAnswer === opt.label"
        :submitted="submitted"
        :correctAnswer="question.correct_answer"
        @select="onSelect"
      />
    </view>

    <!-- Feedback (after submit) -->
    <view v-if="submitted" class="feedback">
      <view class="feedback-header" :class="isCorrect ? 'correct' : 'wrong'">
        <text class="feedback-icon">{{ isCorrect ? '✓' : '✗' }}</text>
        <text class="feedback-text">{{ isCorrect ? '回答正確！' : '回答錯誤' }}</text>
      </view>

      <view v-if="!isCorrect" class="correct-answer">
        <text>正確答案：{{ question.correct_answer }}</text>
      </view>

      <view v-if="question.hkdse_trap" class="trap-section">
        <text class="section-title">DSE 常見陷阱</text>
        <rich-text :nodes="renderedTrap"></rich-text>
      </view>

      <view v-if="question.solution" class="solution-section">
        <text class="section-title">詳細解題步驟</text>
        <rich-text :nodes="renderedSolution"></rich-text>
      </view>
    </view>
  </view>
</template>

<script>
import optionItem from '../components/option-item.vue'

export default {
  components: { optionItem },
  props: {
    question: Object,
    selectedAnswer: String,
    submitted: Boolean,
    isCorrect: Boolean
  },
  computed: {
    renderedQuestion() {
      return this.renderMarkdown(this.question.question || '')
    },
    renderedTrap() {
      return this.renderMarkdown(this.question.hkdse_trap || '')
    },
    renderedSolution() {
      return this.renderMarkdown(this.question.solution || '')
    }
  },
  methods: {
    renderMarkdown(text) {
      // Basic markdown/LaTeX to HTML conversion for rich-text
      // Convert $...$ to styled spans (KaTeX not available, use basic formatting)
      let html = text
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/\n/g, '<br/>')
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\$(.*?)\$/g, '<span style="font-style:italic;color:#4A90D9;">$1</span>')
        .replace(/\$\$(.*?)\$\$/g, '<div style="text-align:center;padding:10rpx 0;font-style:italic;color:#4A90D9;">$1</div>')
      return html
    },
    onSelect(label) {
      this.$emit('select', label)
    }
  }
}
</script>

<style scoped>
.card {
  background: #fff;
  border-radius: 16rpx;
  padding: 30rpx;
  margin: 20rpx;
  box-shadow: 0 2rpx 12rpx rgba(0,0,0,0.06);
}

.question-text {
  font-size: 30rpx;
  color: #333;
  line-height: 1.8;
  margin-bottom: 24rpx;
}

.question-image {
  width: 100%;
  margin-bottom: 24rpx;
  border-radius: 8rpx;
}

.options {
  margin-bottom: 20rpx;
}

.feedback {
  margin-top: 30rpx;
  padding-top: 20rpx;
  border-top: 2rpx solid #E8E8E8;
}

.feedback-header {
  display: flex;
  align-items: center;
  margin-bottom: 20rpx;
}

.feedback-header.correct .feedback-icon {
  color: #52C41A;
}

.feedback-header.wrong .feedback-icon {
  color: #FF4D4F;
}

.feedback-icon {
  font-size: 40rpx;
  margin-right: 12rpx;
  font-weight: bold;
}

.feedback-text {
  font-size: 32rpx;
  font-weight: bold;
}

.correct-answer {
  margin-bottom: 20rpx;
  font-size: 28rpx;
  color: #52C41A;
}

.trap-section, .solution-section {
  margin-top: 20rpx;
  padding: 20rpx;
  background: #FAFAFA;
  border-radius: 12rpx;
}

.section-title {
  font-size: 28rpx;
  font-weight: bold;
  color: #4A90D9;
  display: block;
  margin-bottom: 12rpx;
}
</style>
```

- [ ] **Step 4: Create practice.vue**

Create `miniprogram/pages/practice/practice.vue`:

```vue
<template>
  <view class="page">
    <!-- Header -->
    <view class="header">
      <view class="header-left" @tap="goBack">
        <text class="back-btn">←</text>
      </view>
      <text class="header-title">{{ topicName }}</text>
      <text class="header-progress">{{ currentIndex + 1 }}/{{ questions.length }}</text>
    </view>

    <!-- Progress bar -->
    <view class="progress-bar">
      <view class="progress-fill" :style="{ width: progressPercent + '%' }"></view>
    </view>

    <!-- Loading -->
    <view v-if="loading" class="loading">
      <text>{{ loadingText }}</text>
    </view>

    <!-- Question -->
    <scroll-view v-else scroll-y class="question-scroll">
      <question-card
        v-if="currentQuestion"
        :question="currentQuestion"
        :selectedAnswer="selectedAnswer"
        :submitted="submitted"
        :isCorrect="isCorrect"
        @select="onSelectAnswer"
      />

      <!-- Submit / Next button -->
      <view class="action-bar">
        <view v-if="!submitted && selectedAnswer" class="btn-primary" @tap="submit">
          <text class="btn-text">提交答案</text>
        </view>
        <view v-if="submitted && !isLast" class="btn-primary" @tap="nextQuestion">
          <text class="btn-text">下一題</text>
        </view>
        <view v-if="submitted && isLast" class="btn-primary" @tap="finishPractice">
          <text class="btn-text">查看結果</text>
        </view>
      </view>
    </scroll-view>
  </view>
</template>

<script>
import { createSession, getSessionQuestions, submitAnswer, completeSession } from '../../utils/api.js'
import questionCard from '../../components/question-card.vue'

export default {
  components: { questionCard },
  data() {
    return {
      loading: true,
      loadingText: '正在生成題目...',
      sessionId: '',
      topicCode: '',
      topicName: '',
      questions: [],
      currentIndex: 0,
      selectedAnswer: '',
      submitted: false,
      isCorrect: false,
      answerResult: null
    }
  },
  computed: {
    currentQuestion() {
      return this.questions[this.currentIndex] || null
    },
    isLast() {
      return this.currentIndex >= this.questions.length - 1
    },
    progressPercent() {
      if (this.questions.length === 0) return 0
      return ((this.currentIndex + 1) / this.questions.length) * 100
    }
  },
  onLoad(options) {
    this.topicCode = options.code || ''
    this.topicName = decodeURIComponent(options.name || '')
    const count = parseInt(options.count) || 5
    this.initSession(count)
  },
  methods: {
    async initSession(count) {
      try {
        this.loadingText = '正在生成題目...'
        const session = await createSession({
          knowledge_code: this.topicCode,
          count: count,
          lang: 'zh-HK'
        })
        this.sessionId = session.session_id

        this.loadingText = '正在載入題目...'
        const data = await getSessionQuestions(this.sessionId)
        this.questions = data.questions
        this.loading = false
      } catch (e) {
        uni.showToast({ title: '載入失敗', icon: 'none' })
        setTimeout(() => uni.navigateBack(), 1500)
      }
    },
    onSelectAnswer(label) {
      if (this.submitted) return
      this.selectedAnswer = label
    },
    async submit() {
      if (!this.selectedAnswer || this.submitted) return
      try {
        const result = await submitAnswer(this.currentQuestion.id, this.selectedAnswer)
        this.isCorrect = result.is_correct
        this.answerResult = result
        this.submitted = true
      } catch (e) {
        uni.showToast({ title: '提交失敗', icon: 'none' })
      }
    },
    nextQuestion() {
      if (this.isLast) return
      this.currentIndex++
      this.selectedAnswer = ''
      this.submitted = false
      this.isCorrect = false
      this.answerResult = null
    },
    async finishPractice() {
      try {
        const result = await completeSession(this.sessionId)
        uni.redirectTo({
          url: `/pages/result/result?sessionId=${this.sessionId}`
        })
      } catch (e) {
        uni.showToast({ title: '完成失敗', icon: 'none' })
      }
    },
    goBack() {
      uni.showModal({
        title: '確認離開',
        content: '確定要離開練習嗎？當前進度將不會保存。',
        success: (res) => {
          if (res.confirm) uni.navigateBack()
        }
      })
    }
  }
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #F5F5F5;
}

.header {
  background: linear-gradient(135deg, #4A90D9, #357ABD);
  padding: 20rpx 30rpx;
  display: flex;
  align-items: center;
}

.header-left {
  margin-right: 20rpx;
}

.back-btn {
  font-size: 36rpx;
  color: #fff;
}

.header-title {
  flex: 1;
  font-size: 32rpx;
  color: #fff;
  font-weight: bold;
}

.header-progress {
  font-size: 28rpx;
  color: rgba(255,255,255,0.8);
}

.progress-bar {
  height: 8rpx;
  background: #E8E8E8;
}

.progress-fill {
  height: 100%;
  background: #52C41A;
  transition: width 0.3s;
}

.loading {
  display: flex;
  justify-content: center;
  align-items: center;
  height: 400rpx;
}

.loading text {
  font-size: 28rpx;
  color: #999;
}

.question-scroll {
  height: calc(100vh - 100rpx);
}

.action-bar {
  padding: 30rpx;
}

.btn-primary {
  background: linear-gradient(135deg, #4A90D9, #357ABD);
  border-radius: 16rpx;
  padding: 24rpx;
  text-align: center;
}

.btn-text {
  color: #fff;
  font-size: 32rpx;
  font-weight: bold;
}
</style>
```

---

## Task 9: Frontend — Result page

**Files:**
- Create: `miniprogram/pages/result/result.vue`
- Create: `miniprogram/pages/result/result.json`

- [ ] **Step 1: Create result.json**

Create `miniprogram/pages/result/result.json`:

```json
{
  "navigationBarTitleText": "練習結果",
  "usingComponents": {}
}
```

- [ ] **Step 2: Create result.vue**

Create `miniprogram/pages/result/result.vue`:

```vue
<template>
  <view class="page">
    <!-- Stats cards -->
    <view class="stats-row">
      <view class="stat-card">
        <text class="stat-value">{{ result.total_questions }}</text>
        <text class="stat-label">答題數</text>
      </view>
      <view class="stat-card">
        <text class="stat-value">{{ result.correct_count }}</text>
        <text class="stat-label">正確數</text>
      </view>
      <view class="stat-card highlight">
        <text class="stat-value">{{ accuracy }}%</text>
        <text class="stat-label">正確率</text>
      </view>
    </view>

    <!-- DSE Level -->
    <view class="level-card">
      <text class="level-title">DSE 預估等級</text>
      <text class="level-value">{{ dseLevel }}</text>
    </view>

    <!-- Answers summary -->
    <view class="summary-section">
      <text class="section-title">答題回顧</text>
      <view v-for="(a, i) in result.answers" :key="i" class="answer-row">
        <view class="answer-num" :class="a.is_correct ? 'correct' : 'wrong'">
          {{ i + 1 }}
        </view>
        <view class="answer-info">
          <text class="answer-question">{{ a.question }}</text>
          <view class="answer-detail">
            <text :class="a.is_correct ? 'tag-correct' : 'tag-wrong'">
              {{ a.is_correct ? '✓ 正確' : '✗ 錯誤' }}
            </text>
            <text v-if="!a.is_correct" class="correct-hint">
              正確答案：{{ a.correct_answer }}
            </text>
          </view>
        </view>
      </view>
    </view>

    <!-- Actions -->
    <view class="actions">
      <view class="btn-outline" @tap="retryWrong" v-if="hasWrong">
        <text>重練錯題</text>
      </view>
      <view class="btn-outline" @tap="retryAll">
        <text>重練全部</text>
      </view>
      <view class="btn-primary" @tap="goHome">
        <text class="btn-text">返回圖譜</text>
      </view>
    </view>
  </view>
</template>

<script>
import { completeSession, retryWrongSession } from '../../utils/api.js'

export default {
  data() {
    return {
      sessionId: '',
      result: {
        total_questions: 0,
        correct_count: 0,
        answers: [],
        evaluation: '',
        theta_change: 0
      }
    }
  },
  computed: {
    accuracy() {
      if (!this.result.total_questions) return 0
      return Math.round(this.result.correct_count / this.result.total_questions * 100)
    },
    dseLevel() {
      const acc = this.accuracy
      if (acc >= 95) return '5**'
      if (acc >= 90) return '5*'
      if (acc >= 80) return '5'
      if (acc >= 70) return '4'
      if (acc >= 60) return '3'
      if (acc >= 50) return '2'
      if (acc >= 30) return '1'
      return 'U'
    },
    hasWrong() {
      return this.result.answers && this.result.answers.some(a => !a.is_correct)
    }
  },
  onLoad(options) {
    this.sessionId = options.sessionId || ''
    this.loadResult()
  },
  methods: {
    async loadResult() {
      try {
        this.result = await completeSession(this.sessionId)
      } catch (e) {
        uni.showToast({ title: '載入結果失敗', icon: 'none' })
      }
    },
    async retryWrong() {
      try {
        const session = await retryWrongSession(this.sessionId)
        uni.redirectTo({
          url: `/pages/practice/practice?sessionId=${session.session_id}&name=錯題重練`
        })
      } catch (e) {
        uni.showToast({ title: '重練失敗', icon: 'none' })
      }
    },
    retryAll() {
      uni.navigateBack()
    },
    goHome() {
      uni.switchTab({ url: '/pages/index/index' })
    }
  }
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #F5F5F5;
  padding: 20rpx;
  padding-bottom: calc(200rpx + env(safe-area-inset-bottom));
}

.stats-row {
  display: flex;
  gap: 16rpx;
  margin-bottom: 20rpx;
}

.stat-card {
  flex: 1;
  background: #fff;
  border-radius: 16rpx;
  padding: 24rpx;
  text-align: center;
  box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.06);
}

.stat-card.highlight {
  background: linear-gradient(135deg, #4A90D9, #357ABD);
}

.stat-card.highlight .stat-value,
.stat-card.highlight .stat-label {
  color: #fff;
}

.stat-value {
  font-size: 44rpx;
  font-weight: bold;
  color: #333;
  display: block;
}

.stat-label {
  font-size: 24rpx;
  color: #999;
  display: block;
  margin-top: 8rpx;
}

.level-card {
  background: #fff;
  border-radius: 16rpx;
  padding: 30rpx;
  text-align: center;
  margin-bottom: 20rpx;
  box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.06);
}

.level-title {
  font-size: 28rpx;
  color: #666;
  display: block;
  margin-bottom: 12rpx;
}

.level-value {
  font-size: 64rpx;
  font-weight: bold;
  color: #4A90D9;
}

.summary-section {
  background: #fff;
  border-radius: 16rpx;
  padding: 24rpx;
  margin-bottom: 20rpx;
  box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.06);
}

.section-title {
  font-size: 30rpx;
  font-weight: bold;
  color: #333;
  display: block;
  margin-bottom: 20rpx;
}

.answer-row {
  display: flex;
  padding: 16rpx 0;
  border-bottom: 2rpx solid #F0F0F0;
}

.answer-row:last-child {
  border-bottom: none;
}

.answer-num {
  width: 48rpx;
  height: 48rpx;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 24rpx;
  font-weight: bold;
  color: #fff;
  margin-right: 16rpx;
  flex-shrink: 0;
  text-align: center;
  line-height: 48rpx;
}

.answer-num.correct {
  background: #52C41A;
}

.answer-num.wrong {
  background: #FF4D4F;
}

.answer-info {
  flex: 1;
}

.answer-question {
  font-size: 26rpx;
  color: #333;
  display: block;
  margin-bottom: 8rpx;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.answer-detail {
  display: flex;
  align-items: center;
  gap: 16rpx;
}

.tag-correct {
  font-size: 22rpx;
  color: #52C41A;
}

.tag-wrong {
  font-size: 22rpx;
  color: #FF4D4F;
}

.correct-hint {
  font-size: 22rpx;
  color: #999;
}

.actions {
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  padding: 20rpx 30rpx;
  padding-bottom: calc(20rpx + env(safe-area-inset-bottom));
  background: #fff;
  display: flex;
  gap: 16rpx;
  box-shadow: 0 -2rpx 8rpx rgba(0,0,0,0.06);
}

.btn-outline {
  flex: 1;
  padding: 20rpx;
  border: 2rpx solid #4A90D9;
  border-radius: 12rpx;
  text-align: center;
  color: #4A90D9;
  font-size: 28rpx;
}

.btn-primary {
  flex: 1;
  padding: 20rpx;
  background: linear-gradient(135deg, #4A90D9, #357ABD);
  border-radius: 12rpx;
  text-align: center;
}

.btn-text {
  color: #fff;
  font-size: 28rpx;
}
</style>
```

---

## Task 10: Frontend — Leaderboard page

**Files:**
- Create: `miniprogram/pages/leaderboard/leaderboard.vue`
- Create: `miniprogram/pages/leaderboard/leaderboard.json`

- [ ] **Step 1: Create leaderboard.json**

Create `miniprogram/pages/leaderboard/leaderboard.json`:

```json
{
  "navigationBarTitleText": "刷題排行榜",
  "usingComponents": {}
}
```

- [ ] **Step 2: Create leaderboard.vue**

Create `miniprogram/pages/leaderboard/leaderboard.vue`:

```vue
<template>
  <view class="page">
    <!-- Period tabs -->
    <view class="tabs">
      <view
        v-for="tab in tabs"
        :key="tab.value"
        class="tab"
        :class="{ active: period === tab.value }"
        @tap="switchPeriod(tab.value)"
      >
        <text>{{ tab.label }}</text>
      </view>
    </view>

    <!-- My rank card -->
    <view v-if="myStats" class="my-card">
      <view class="my-rank">
        <text class="rank-label">我的排名</text>
        <text class="rank-value">{{ myRank || '--' }}</text>
      </view>
      <view class="my-info">
        <text class="my-name">{{ myStats.display_name }}</text>
        <text class="my-detail">{{ myStats.total_questions }} 題 · {{ myStats.accuracy }}%</text>
      </view>
    </view>

    <!-- Rankings list -->
    <view class="list">
      <view
        v-for="item in rankings"
        :key="item.user_id"
        class="rank-row"
        :class="{ 'is-me': item.user_id === currentUserId }"
      >
        <view class="rank-num">
          <text v-if="item.rank <= 3" class="rank-icon">{{ rankIcons[item.rank - 1] }}</text>
          <text v-else class="rank-text">{{ item.rank }}</text>
        </view>
        <view class="rank-info">
          <text class="rank-name">{{ item.display_name }}</text>
          <text class="rank-detail">{{ item.total_questions }} 題</text>
        </view>
        <text class="rank-accuracy">{{ item.accuracy }}%</text>
      </view>

      <view v-if="rankings.length === 0 && !loading" class="empty">
        <text>暫無排行數據</text>
      </view>
    </view>
  </view>
</template>

<script>
import { getLeaderboard } from '../../utils/api.js'
import { getUser } from '../../utils/auth.js'

export default {
  data() {
    return {
      loading: true,
      period: 'all',
      tabs: [
        { label: '本週', value: 'week' },
        { label: '本月', value: 'month' },
        { label: '全部', value: 'all' }
      ],
      rankIcons: ['🥇', '🥈', '🥉'],
      myRank: null,
      myStats: null,
      rankings: [],
      currentUserId: 0
    }
  },
  onLoad() {
    const user = getUser()
    this.currentUserId = user?.id || 0
    this.loadData()
  },
  onShow() {
    if (this.rankings.length > 0) this.loadData()
  },
  methods: {
    async loadData() {
      this.loading = true
      try {
        const data = await getLeaderboard(this.period)
        this.myRank = data.my_rank
        this.myStats = data.my_stats
        this.rankings = data.rankings
      } catch (e) {
        console.error('Failed to load leaderboard:', e)
      } finally {
        this.loading = false
      }
    },
    switchPeriod(period) {
      this.period = period
      this.loadData()
    }
  }
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #F5F5F5;
  padding-bottom: 120rpx;
}

.tabs {
  display: flex;
  background: #fff;
  padding: 16rpx 20rpx;
  gap: 16rpx;
}

.tab {
  flex: 1;
  text-align: center;
  padding: 16rpx;
  border-radius: 12rpx;
  font-size: 28rpx;
  color: #666;
  background: #F5F5F5;
}

.tab.active {
  background: #4A90D9;
  color: #fff;
  font-weight: bold;
}

.my-card {
  margin: 20rpx;
  background: linear-gradient(135deg, #4A90D9, #357ABD);
  border-radius: 16rpx;
  padding: 30rpx;
  display: flex;
  align-items: center;
}

.my-rank {
  margin-right: 30rpx;
  text-align: center;
}

.rank-label {
  font-size: 22rpx;
  color: rgba(255,255,255,0.7);
  display: block;
}

.rank-value {
  font-size: 56rpx;
  font-weight: bold;
  color: #fff;
}

.my-info {
  flex: 1;
}

.my-name {
  font-size: 32rpx;
  color: #fff;
  font-weight: bold;
  display: block;
}

.my-detail {
  font-size: 26rpx;
  color: rgba(255,255,255,0.8);
}

.list {
  padding: 0 20rpx;
}

.rank-row {
  background: #fff;
  border-radius: 12rpx;
  padding: 24rpx 20rpx;
  margin-bottom: 12rpx;
  display: flex;
  align-items: center;
  box-shadow: 0 2rpx 6rpx rgba(0,0,0,0.04);
}

.rank-row.is-me {
  background: #EBF5FF;
  border: 2rpx solid #4A90D9;
}

.rank-num {
  width: 60rpx;
  margin-right: 20rpx;
  text-align: center;
}

.rank-icon {
  font-size: 40rpx;
}

.rank-text {
  font-size: 30rpx;
  font-weight: bold;
  color: #666;
}

.rank-info {
  flex: 1;
}

.rank-name {
  font-size: 28rpx;
  color: #333;
  display: block;
}

.rank-detail {
  font-size: 24rpx;
  color: #999;
}

.rank-accuracy {
  font-size: 32rpx;
  font-weight: bold;
  color: #4A90D9;
}

.empty {
  text-align: center;
  padding: 80rpx 0;
  color: #999;
  font-size: 28rpx;
}
</style>
```

---

## Task 11: Frontend — Dashboard page

**Files:**
- Create: `miniprogram/pages/dashboard/dashboard.vue`
- Create: `miniprogram/pages/dashboard/dashboard.json`

- [ ] **Step 1: Create dashboard.json**

Create `miniprogram/pages/dashboard/dashboard.json`:

```json
{
  "navigationBarTitleText": "我的學習",
  "usingComponents": {}
}
```

- [ ] **Step 2: Create dashboard.vue**

Create `miniprogram/pages/dashboard/dashboard.vue`:

```vue
<template>
  <view class="page">
    <!-- User info -->
    <view class="user-card">
      <view class="avatar">{{ initial }}</view>
      <view class="user-info">
        <text class="user-name">{{ user.display_name }}</text>
        <text class="user-role">學生</text>
      </view>
    </view>

    <!-- Stats -->
    <view class="stats-row">
      <view class="stat-card">
        <text class="stat-value">{{ data.total_sessions }}</text>
        <text class="stat-label">練習次數</text>
      </view>
      <view class="stat-card">
        <text class="stat-value">{{ data.total_questions }}</text>
        <text class="stat-label">答題總數</text>
      </view>
      <view class="stat-card highlight">
        <text class="stat-value">{{ data.accuracy }}%</text>
        <text class="stat-label">正確率</text>
      </view>
    </view>

    <!-- DSE Level -->
    <view class="level-card">
      <text class="level-label">DSE 預估等級</text>
      <text class="level-value">{{ dseLevel }}</text>
      <view class="level-bar">
        <view class="level-fill" :style="{ width: levelPercent + '%' }"></view>
      </view>
      <view class="level-marks">
        <text>U</text><text>1</text><text>2</text><text>3</text><text>4</text><text>5</text><text>5*</text><text>5**</text>
      </view>
    </view>

    <!-- Topic breakdown -->
    <view class="topics-card">
      <text class="card-title">各知識點掌握度</text>
      <view v-for="t in data.topic_stats" :key="t.code" class="topic-row">
        <view class="topic-header">
          <text class="topic-code">{{ t.code }}</text>
          <text class="topic-name">{{ t.name }}</text>
          <text class="topic-accuracy">{{ t.accuracy }}%</text>
        </view>
        <view class="topic-bar">
          <view class="topic-fill" :style="{ width: t.accuracy + '%' }"></view>
        </view>
        <text class="topic-detail">{{ t.questions }} 題 · {{ t.correct }} 正確</text>
      </view>

      <view v-if="data.topic_stats.length === 0" class="empty">
        <text>暫無學習數據，快去練習吧！</text>
      </view>
    </view>
  </view>
</template>

<script>
import { getDashboard } from '../../utils/api.js'
import { getUser } from '../../utils/auth.js'

export default {
  data() {
    return {
      user: {},
      data: {
        total_sessions: 0,
        total_questions: 0,
        accuracy: 0,
        avg_theta: 0,
        topic_stats: []
      }
    }
  },
  computed: {
    initial() {
      const name = this.user.display_name || '?'
      return name.charAt(0)
    },
    dseLevel() {
      const acc = this.data.accuracy
      if (acc >= 95) return '5**'
      if (acc >= 90) return '5*'
      if (acc >= 80) return '5'
      if (acc >= 70) return '4'
      if (acc >= 60) return '3'
      if (acc >= 50) return '2'
      if (acc >= 30) return '1'
      return 'U'
    },
    levelPercent() {
      const levels = { 'U': 0, '1': 14, '2': 28, '3': 42, '4': 57, '5': 71, '5*': 85, '5**': 100 }
      return levels[this.dseLevel] || 0
    }
  },
  onLoad() {
    this.user = getUser() || {}
    this.loadData()
  },
  onShow() {
    if (this.data.total_sessions > 0) this.loadData()
  },
  methods: {
    async loadData() {
      try {
        this.data = await getDashboard()
      } catch (e) {
        console.error('Failed to load dashboard:', e)
      }
    }
  }
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #F5F5F5;
  padding: 20rpx;
  padding-bottom: 120rpx;
}

.user-card {
  background: linear-gradient(135deg, #4A90D9, #357ABD);
  border-radius: 16rpx;
  padding: 30rpx;
  display: flex;
  align-items: center;
  margin-bottom: 20rpx;
}

.avatar {
  width: 80rpx;
  height: 80rpx;
  border-radius: 50%;
  background: rgba(255,255,255,0.3);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 36rpx;
  color: #fff;
  font-weight: bold;
  margin-right: 24rpx;
  text-align: center;
  line-height: 80rpx;
}

.user-name {
  font-size: 32rpx;
  color: #fff;
  font-weight: bold;
  display: block;
}

.user-role {
  font-size: 24rpx;
  color: rgba(255,255,255,0.7);
}

.stats-row {
  display: flex;
  gap: 16rpx;
  margin-bottom: 20rpx;
}

.stat-card {
  flex: 1;
  background: #fff;
  border-radius: 16rpx;
  padding: 24rpx;
  text-align: center;
  box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.06);
}

.stat-card.highlight {
  background: linear-gradient(135deg, #4A90D9, #357ABD);
}

.stat-card.highlight .stat-value,
.stat-card.highlight .stat-label {
  color: #fff;
}

.stat-value {
  font-size: 44rpx;
  font-weight: bold;
  color: #333;
  display: block;
}

.stat-label {
  font-size: 24rpx;
  color: #999;
  display: block;
  margin-top: 8rpx;
}

.level-card {
  background: #fff;
  border-radius: 16rpx;
  padding: 30rpx;
  margin-bottom: 20rpx;
  text-align: center;
  box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.06);
}

.level-label {
  font-size: 26rpx;
  color: #666;
  display: block;
  margin-bottom: 12rpx;
}

.level-value {
  font-size: 64rpx;
  font-weight: bold;
  color: #4A90D9;
  display: block;
  margin-bottom: 20rpx;
}

.level-bar {
  height: 16rpx;
  background: #E8E8E8;
  border-radius: 8rpx;
  margin-bottom: 12rpx;
  overflow: hidden;
}

.level-fill {
  height: 100%;
  background: linear-gradient(90deg, #FF4D4F, #FAAD14, #52C41A);
  border-radius: 8rpx;
}

.level-marks {
  display: flex;
  justify-content: space-between;
  font-size: 20rpx;
  color: #999;
}

.topics-card {
  background: #fff;
  border-radius: 16rpx;
  padding: 24rpx;
  box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.06);
}

.card-title {
  font-size: 30rpx;
  font-weight: bold;
  color: #333;
  display: block;
  margin-bottom: 20rpx;
}

.topic-row {
  padding: 16rpx 0;
  border-bottom: 2rpx solid #F0F0F0;
}

.topic-row:last-child {
  border-bottom: none;
}

.topic-header {
  display: flex;
  align-items: center;
  margin-bottom: 8rpx;
}

.topic-code {
  font-size: 24rpx;
  color: #4A90D9;
  font-weight: bold;
  margin-right: 12rpx;
}

.topic-name {
  flex: 1;
  font-size: 26rpx;
  color: #333;
}

.topic-accuracy {
  font-size: 28rpx;
  font-weight: bold;
  color: #4A90D9;
}

.topic-bar {
  height: 12rpx;
  background: #E8E8E8;
  border-radius: 6rpx;
  margin: 8rpx 0;
  overflow: hidden;
}

.topic-fill {
  height: 100%;
  background: linear-gradient(90deg, #4A90D9, #52C41A);
  border-radius: 6rpx;
}

.topic-detail {
  font-size: 22rpx;
  color: #999;
}

.empty {
  text-align: center;
  padding: 60rpx 0;
  color: #999;
  font-size: 28rpx;
}
</style>
```

---

## Task 12: Frontend — History + Wrong questions page

**Files:**
- Create: `miniprogram/pages/history/history.vue`
- Create: `miniprogram/pages/history/history.json`

- [ ] **Step 1: Create history.json**

Create `miniprogram/pages/history/history.json`:

```json
{
  "navigationBarTitleText": "練習歷史",
  "usingComponents": {}
}
```

- [ ] **Step 2: Create history.vue**

Create `miniprogram/pages/history/history.vue`:

```vue
<template>
  <view class="page">
    <!-- Tabs -->
    <view class="tabs">
      <view class="tab" :class="{ active: currentTab === 'history' }" @tap="currentTab = 'history'">
        <text>練習歷史</text>
      </view>
      <view class="tab" :class="{ active: currentTab === 'wrong' }" @tap="currentTab = 'wrong'">
        <text>錯題本</text>
      </view>
    </view>

    <!-- History tab -->
    <view v-if="currentTab === 'history'">
      <view v-if="sessions.length === 0" class="empty">
        <text>暫無練習記錄</text>
      </view>
      <view v-for="s in sessions" :key="s.session_id" class="session-card">
        <view class="session-header">
          <text class="session-topic">{{ s.topic_name }}</text>
          <text class="session-time">{{ formatTime(s.created_at) }}</text>
        </view>
        <view class="session-stats">
          <text class="session-questions">{{ s.total_questions }} 題</text>
          <text class="session-accuracy">{{ s.accuracy }}%</text>
        </view>
        <view class="session-bar">
          <view class="session-fill" :style="{ width: s.accuracy + '%' }"></view>
        </view>
        <view class="session-detail">
          <text>{{ s.correct_count }}/{{ s.total_questions }} 正確</text>
        </view>
        <view v-if="s.correct_count < s.total_questions" class="session-actions">
          <view class="btn-small" @tap="retryWrong(s.session_id)">
            <text>重練錯題</text>
          </view>
        </view>
      </view>
    </view>

    <!-- Wrong questions tab -->
    <view v-if="currentTab === 'wrong'">
      <view v-if="wrongQuestions.length === 0" class="empty">
        <text>暫無錯題，繼續保持！</text>
      </view>
      <view v-for="w in wrongQuestions" :key="w.id" class="wrong-card">
        <view class="wrong-header">
          <text class="wrong-topic">{{ w.topic_name }}</text>
          <text class="wrong-count">錯 {{ w.times_wrong }} 次</text>
        </view>
        <text class="wrong-question">{{ w.question_text }}</text>
        <text class="wrong-time">最近錯誤：{{ formatTime(w.answered_at) }}</text>
      </view>
    </view>
  </view>
</template>

<script>
import { getDashboard, retryWrongSession } from '../../utils/api.js'

export default {
  data() {
    return {
      currentTab: 'history',
      sessions: [],
      wrongQuestions: [],
      topicMap: {}
    }
  },
  onLoad() {
    this.loadData()
  },
  onShow() {
    if (this.sessions.length > 0) this.loadData()
  },
  methods: {
    async loadData() {
      try {
        const data = await getDashboard()
        // Build topic name map
        this.topicMap = {}
        if (data.topic_stats) {
          data.topic_stats.forEach(t => {
            this.topicMap[t.code] = t.name
          })
        }
        // Sessions from topic_stats (we need session-level data)
        // The dashboard endpoint doesn't return individual sessions,
        // so we build a simplified view from topic_stats
        this.sessions = (data.topic_stats || []).map(t => ({
          session_id: '',
          topic_name: t.name,
          topic_code: t.code,
          total_questions: t.questions,
          correct_count: t.correct,
          accuracy: t.accuracy,
          created_at: null
        }))
      } catch (e) {
        console.error('Failed to load history:', e)
      }
    },
    async retryWrong(sessionId) {
      if (!sessionId) {
        uni.showToast({ title: '此功能需要從練習結果頁使用', icon: 'none' })
        return
      }
      try {
        const session = await retryWrongSession(sessionId)
        uni.navigateTo({
          url: `/pages/practice/practice?sessionId=${session.session_id}&name=錯題重練`
        })
      } catch (e) {
        uni.showToast({ title: '重練失敗', icon: 'none' })
      }
    },
    formatTime(ts) {
      if (!ts) return ''
      const d = new Date(ts)
      return `${d.getMonth() + 1}/${d.getDate()} ${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}`
    }
  }
}
</script>

<style scoped>
.page {
  min-height: 100vh;
  background: #F5F5F5;
  padding-bottom: 120rpx;
}

.tabs {
  display: flex;
  background: #fff;
  padding: 16rpx 20rpx;
  gap: 16rpx;
}

.tab {
  flex: 1;
  text-align: center;
  padding: 16rpx;
  border-radius: 12rpx;
  font-size: 28rpx;
  color: #666;
  background: #F5F5F5;
}

.tab.active {
  background: #4A90D9;
  color: #fff;
  font-weight: bold;
}

.empty {
  text-align: center;
  padding: 100rpx 0;
  color: #999;
  font-size: 28rpx;
}

.session-card {
  background: #fff;
  border-radius: 16rpx;
  padding: 24rpx;
  margin: 16rpx 20rpx;
  box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.06);
}

.session-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12rpx;
}

.session-topic {
  font-size: 30rpx;
  font-weight: bold;
  color: #333;
}

.session-time {
  font-size: 24rpx;
  color: #999;
}

.session-stats {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8rpx;
}

.session-questions {
  font-size: 26rpx;
  color: #666;
}

.session-accuracy {
  font-size: 28rpx;
  font-weight: bold;
  color: #4A90D9;
}

.session-bar {
  height: 12rpx;
  background: #E8E8E8;
  border-radius: 6rpx;
  margin: 8rpx 0;
  overflow: hidden;
}

.session-fill {
  height: 100%;
  background: linear-gradient(90deg, #4A90D9, #52C41A);
  border-radius: 6rpx;
}

.session-detail {
  font-size: 24rpx;
  color: #999;
  margin-bottom: 12rpx;
}

.session-actions {
  display: flex;
  justify-content: flex-end;
}

.btn-small {
  padding: 12rpx 24rpx;
  border: 2rpx solid #4A90D9;
  border-radius: 8rpx;
  color: #4A90D9;
  font-size: 24rpx;
}

.wrong-card {
  background: #fff;
  border-radius: 16rpx;
  padding: 24rpx;
  margin: 16rpx 20rpx;
  box-shadow: 0 2rpx 8rpx rgba(0,0,0,0.06);
}

.wrong-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12rpx;
}

.wrong-topic {
  font-size: 28rpx;
  font-weight: bold;
  color: #4A90D9;
}

.wrong-count {
  font-size: 24rpx;
  color: #FF4D4F;
  background: #FFF2F0;
  padding: 4rpx 12rpx;
  border-radius: 8rpx;
}

.wrong-question {
  font-size: 26rpx;
  color: #333;
  display: block;
  margin-bottom: 8rpx;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.wrong-time {
  font-size: 22rpx;
  color: #999;
}
</style>
```

---

## Task 13: TOWXML integration

**Files:**
- Create: `miniprogram/components/towxml/` (third-party library)
- Modify: `miniprogram/components/question-card.vue`

- [ ] **Step 1: Install TOWXML**

Run in the project root:
```bash
npm install towxml-mpvue --save
```

Or manually download TOWXML from https://github.com/nicebug/towxml and copy the `towxml` folder into `miniprogram/components/towxml/`.

- [ ] **Step 2: Register TOWXML component in question-card.vue**

In `miniprogram/components/question-card.vue`, replace the basic `rich-text` approach with TOWXML:

```vue
<template>
  <view class="card">
    <!-- Question text -->
    <view class="question-text">
      <towxml :nodes="renderedQuestion" />
    </view>

    <!-- Question image -->
    <image
      v-if="question.image"
      :src="question.image"
      mode="widthFix"
      class="question-image"
    />

    <!-- Options -->
    <view class="options">
      <option-item
        v-for="opt in question.options"
        :key="opt.label"
        :label="opt.label"
        :text="opt.text"
        :selected="selectedAnswer === opt.label"
        :submitted="submitted"
        :correctAnswer="question.correct_answer"
        @select="onSelect"
      />
    </view>

    <!-- Feedback -->
    <view v-if="submitted" class="feedback">
      <view class="feedback-header" :class="isCorrect ? 'correct' : 'wrong'">
        <text class="feedback-icon">{{ isCorrect ? '✓' : '✗' }}</text>
        <text class="feedback-text">{{ isCorrect ? '回答正確！' : '回答錯誤' }}</text>
      </view>

      <view v-if="!isCorrect" class="correct-answer">
        <text>正確答案：{{ question.correct_answer }}</text>
      </view>

      <view v-if="question.hkdse_trap" class="trap-section">
        <text class="section-title">DSE 常見陷阱</text>
        <towxml :nodes="renderedTrap" />
      </view>

      <view v-if="question.solution" class="solution-section">
        <text class="section-title">詳細解題步驟</text>
        <towxml :nodes="renderedSolution" />
      </view>
    </view>
  </view>
</template>

<script>
import towxml from '../components/towxml/towxml'
import optionItem from '../components/option-item.vue'

export default {
  components: { towxml, optionItem },
  props: {
    question: Object,
    selectedAnswer: String,
    submitted: Boolean,
    isCorrect: Boolean
  },
  computed: {
    renderedQuestion() {
      return this.toTowxml(this.question.question || '')
    },
    renderedTrap() {
      return this.toTowxml(this.question.hkdse_trap || '')
    },
    renderedSolution() {
      return this.toTowxml(this.question.solution || '')
    }
  },
  methods: {
    toTowxml(text) {
      // TOWXML parses markdown with $...$ KaTeX support
      try {
        return towxml(text, 'markdown')
      } catch (e) {
        // Fallback: return plain text node
        return [{ type: 'text', text: text }]
      }
    },
    onSelect(label) {
      this.$emit('select', label)
    }
  }
}
</script>
```

---

## Task 14: Testing and deployment guide

- [ ] **Step 1: Test backend changes locally**

```bash
cd backend
python app.py
# In another terminal:
curl -X POST http://localhost:5001/api/auth/wx-login -H "Content-Type: application/json" -d '{"code":"test"}'
# Expected: error about missing WX_APPID config (since env vars not set)

curl http://localhost:5001/api/leaderboard -H "Authorization: Bearer <token>"
# Expected: leaderboard JSON response
```

- [ ] **Step 2: Build Docker image**

```bash
cd backend
docker build -t dse-math-backend .
docker run -p 5001:5001 -e WX_APPID=your_appid -e WX_SECRET=your_secret dse-math-backend
```

- [ ] **Step 3: Configure uni-app project**

1. Open `miniprogram/manifest.json`, set your WeChat appid
2. Open `miniprogram/utils/config.js`, set your cloud hosting URL
3. In HBuilderX, run to WeChat DevTools

- [ ] **Step 4: Test in WeChat DevTools**

1. Login flow: verify wx.login works and token is stored
2. Knowledge graph: verify 14 topics load and display
3. Practice: verify session creation, question display, answer submission
4. Leaderboard: verify rankings display
5. Dashboard: verify stats display

- [ ] **Step 5: Deploy to WeChat Cloud Hosting**

1. Push Docker image to WeChat Cloud Hosting registry
2. Configure environment variables (WX_APPID, WX_SECRET, DATABASE_URL)
3. Submit mini program for review

---

## Summary

| Task | Description | Estimated Time |
|------|-------------|---------------|
| 1 | Backend: wx_openid field + migration | 15 min |
| 2 | Backend: wx-login endpoint | 20 min |
| 3 | Backend: leaderboard endpoint | 20 min |
| 4 | Backend: Docker packaging | 10 min |
| 5 | Frontend: uni-app project scaffolding | 15 min |
| 6 | Frontend: API layer + auth | 20 min |
| 7 | Frontend: Knowledge graph page | 30 min |
| 8 | Frontend: Practice page + components | 40 min |
| 9 | Frontend: Result page | 20 min |
| 10 | Frontend: Leaderboard page | 20 min |
| 11 | Frontend: Dashboard page | 20 min |
| 12 | Frontend: History page | 20 min |
| 13 | TOWXML integration | 15 min |
| 14 | Testing + deployment guide | 15 min |
