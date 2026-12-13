# clinic-watch — HA Go 家庭醫學診所名額守候腳本

用開源工具 [iphone-control](https://github.com/Derrors/iphone-control) 操控插住 Mac 嘅 iPhone／iPad，
每 30 秒自動刷新 HA Go「預約家庭醫學診所」已收藏診所頁，見到目標診所合資格時段就自動接納，
並驗證「預約成功」頁＋「排隊」頁，先至通知你。

## 點解要咁做
公立家庭醫學診所唔預約唔可以就診，名額半小時放一次、好快額滿。人手每 30 秒撳更新唔現實，
所以用自己部機、自己帳號自動守候。只搶自己需要嘅一個診所、一個時段，唔囤積、唔轉售。

## 需要
- Mac（macOS 11+）+ iPhone／iPad（iOS／iPadOS 17+，USB 數據線插住 Mac）
- HA Go 已登入正式會員，目標診所已加入收藏
- iphone-control：`brew install derrors/tap/iphone-control`，跟佢指示 login + sign（iOS 27 以下要免費 Apple ID 簽 WDA）
- Python 3

## 用法
1. 改 `clinic_watch.py` 頂部：`DEADLINE`（守到幾時）、`TARGET_DATE_PAT`（目標日期）、
   目標診所名（搜尋「觀塘家庭醫學綜合中心」換成你嗰間）、最早可接受時間（搜尋 `14*60`）。
2. 如果 HA Go 登出了要填身份證表單，先 set 環境變數（唔好寫入檔案、唔好 commit）：
   `HKID_PREFIX / HKID_DIGITS / HKID_CHECK / DOB_YEAR / DOB_MONTH / DOB_DAY`
   已登入正式會員就唔使。
3. `python3 clinic_watch.py`，log 喺 `/tmp/clinic-watch.log`。
   注意 macOS 背景程序可能連唔到裝置，建議喺 GUI Terminal 開，或者用 `.command` 檔開。
4. iPad 上 HA Go 係放大版 iPhone app（375x667 置中），腳本座標已加置中偏移；iPhone 用要將偏移改 0。

## 安全守則（腳本內置）
- 只接納目標診所＋目標日期＋指定時間之後嘅時段，唔合資格即放棄，唔會亂 book。
- 接納後必須見「預約成功」頁，再去「排隊」頁核實，先算成功。
- 身份資料只經環境變數傳入，唔入 repo。

## 免責
個人自用工具，請遵守 HA Go 使用條款同診所預約規則；唔好用嚟囤積名額或影響其他病人。

## 驗證（唔好重犯我嘅錯）
2026-12-13 我守咗兩個鐘先發現畫面一直凍結喺舊「截至」時間、目標診所格仲要捲落去先見到——
log 每 30 秒出 cycle，但根本冇真刷新，白守。保活冇意思，達唔到目的就係白做。
而家腳本每輪撳完「更新」即讀回畫面，log 出 `VERIFY target_visible=... asof=...`：
目標格唔見會自動捲動搵；「截至」約 30 分鐘冇郁會出 `VERIFY-STALE` 大聲警告。
看守嗰邊亦唔好淨睇程序活唔活，要睇 VERIFY 行同截圖對版，冇驗證過唔算守緊。

## 最簡單用法：交俾你嘅 agent
唔使自己睇晒上面。將呢個 repo 連結交俾你嘅 AI agent（Muse／Codex 等），話佢知：
「用呢個腳本幫我守 HA Go 名額：診所係 X、日期係 Y、最早時間係 Z，搶到見預約成功頁即通知我。」
Agent 會自己裝 iphone-control、改設定、開腳本、睇 VERIFY 行驗證係咪真係守緊。
前提你俾到：Mac、插住 Mac 嘅 iPhone／iPad、HA Go 已登入、目標診所已收藏。

## 坑：開發者模式開關唔見咗
iPad／iPhone 未連過 Xcode 嘅話，設定→私隱與保安最底根本冇「開發者模式」開關，唔係你搵唔到，係佢未出現。
解法（唔使裝 Xcode）：用 idevice-tools（Poki 內置或自己裝）行
`idevice-tools --udid <裝置UDID> amfi show`
開關就會出現，開咗之後裝置要重啟一次確認。之後先至裝到 WDA、操控得到。
另外：iOS 27 以下冇 displayservice，Poki 類工具撳唔到畫面，要行 WDA 路線（iphone-control 就係咁做）；
iPad 上 HA Go 係放大版 iPhone app 置中，座標要加置中偏移，腳本已處理。

## 實例：我部 iPad
我用嘅係 iPad（第6代，iPadOS 17.7.11）插 MacBook Air。呢部機未連過 Xcode，
設定入面冇開發者模式開關，用 `amfi show` 先出現；開咗重啟確認。
iPadOS 17 冇 displayservice，Poki 讀到畫面但撳唔到，最後行 iphone-control（WDA 路線）先通。
HA Go 喺 iPad 係放大版 iPhone app（375x667 置中喺 1024x768），座標偏移 +324.5/+50.5。
2026-12-13 17:11 搶到觀塘家庭醫學綜合中心翌日下午6:45，成功頁連登記繳費碼。
