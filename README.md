# muse2HAgo

用 [iphone-control](https://github.com/Derrors/iphone-control) 操控插住 Mac 嘅 iPhone／iPad，每 30 秒刷新 HA Go「預約家庭醫學診所」收藏頁；見到目標診所合資格時段自動接納，驗證「預約成功」頁＋「排隊」頁後通知。

只用自己部機、自己帳號、搶自己需要嘅一個位。唔囤積。

## 最簡單用法

將呢個 repo 交俾你嘅 agent，話佢知診所、日期、最早時間。呢個腳本交給你的 agent，讓它處理。

## 需要

- Mac + iPhone／iPad（iOS／iPadOS 17+，USB 插住 Mac）
- HA Go 已登入正式會員，目標診所已收藏
- Python 3
- iphone-control：`brew install derrors/tap/iphone-control`，跟指示 login + sign

## 用法

1. 改 `muse2HAgo.py` 頂部：`DEADLINE`、`TARGET_DATE_PAT`、目標診所名、最早時間（搜尋 `14*60`）。
2. HA Go 登出要填身份證表單時，先 set 環境變數，唔好寫入檔案或 commit：
   `HKID_PREFIX / HKID_DIGITS / HKID_CHECK / DOB_YEAR / DOB_MONTH / DOB_DAY`
3. 喺 GUI Terminal 行 `python3 muse2HAgo.py`，log 喺 `/tmp/muse2HAgo.log`。
4. 睇 log `VERIFY target_visible=... asof=...` 確認真係刷新緊；見 `VERIFY-STALE` 即係畫面凍結，白守。

## 坑同解法

**冇開發者模式開關**：裝置未連過 Xcode，設定入面唔會有開關，唔係搵唔到，係未出現。裝 idevice-tools 行 `amfi show` 令開關出現，開咗重啟確認：

```bash
git clone https://github.com/jkcoxson/idevice && cd idevice
cargo build --release -p idevice-tools --bin idevice-tools
./target/release/idevice-tools --udid <裝置UDID> amfi show
```

**Poki 撳唔到**：iOS 27 以下冇 displayservice，Poki 類工具讀到畫面但撳唔到。要行 WDA 路線，即 iphone-control。

**iPad 座標偏移**：HA Go 喺 iPad 係放大版 iPhone app（375x667 置中），座標要加置中偏移，腳本已處理；iPhone 用將偏移改 0。

**假守候**：2026-12-13 實例——log 每 30 秒出 cycle，但畫面凍結舊時間，白守兩小時。解法就係上面第 4 步：每輪讀回畫面驗證，冇驗證過唔算守緊。

**實例**：iPad 第6代、iPadOS 17.7.11 插 MacBook Air，行晒上面啲坑，2026-12-13 17:11 搶到觀塘家庭醫學綜合中心翌日下午 6:45。

## 安全

- 只接納目標診所＋目標日期＋指定時間之後嘅時段，唔合資格即放棄。
- 接納後必須見「預約成功」頁，再去「排隊」頁核實，先算成功。
- 身份資料只經環境變數傳入，唔入 repo。
- 個人自用，請遵守 HA Go 條款同診所預約規則。

## 身份認證（重要）
預設 `BOOK_FOR=others`：行「為他人預約」，用環境變數 HKID_PREFIX/HKID_DIGITS/HKID_CHECK/DOB_YEAR/DOB_MONTH/DOB_DAY 填被預約者身份，缺一即停，唔會用登入帳號本人頂替。啟動 log 會出 `IDENTITY-CONFIRM` 行，跑之前核對身份係邊個。`BOOK_FOR=self` 只限用戶明確確認約自己先用。

## 引導流程（唔使改 code）

喺 GUI Terminal 行 `python3 muse2HAgo.py`，程序會一步步引導，大卡大字：

1. **準備**：裝置 USB 插 Mac、解鎖唔鎖屏、HA Go 已登入停喺預約畫面。
2. **身份**：揀「為自己預約」定「為他人預約」（預設為他人）；為他人入被預約者身份證（例 `M123456A`，小寫自動轉大寫）同出生年月日（例 `19990101`），格式唔啱即場講明。
3. **地區同診所**：多區多選（港島／九龍／新界及離島分區大卡），再揀診所，程序喺揀好嘅診所之間搶。
4. **時間同接納方式**：幾點之後嘅時段先要（預設下午 2 點之後）；搶到係「身份對上就自動接納」定「每次彈窗等我確認」。
5. **總結確認**：顯示脫敏身份、診所、時段、接納方式，撳「啱，開始守」先開始；呢一下同時鎖定最初身份，最後預定人對唔上唔會自動接納。

之後每約 30 秒刷新，成功彈 macOS 通知，並核對「預約成功」頁＋「排隊」頁先算完成。任何一步撳取消即停，唔會照搶。

守候死線預設由啟動起 24 小時，可用 `CLINIC_DEADLINE=2026-12-17T16:30` 指定；目標日期自動取今日／明日（HA Go 只放未來 24 小時時段），唔使改 code。

## 交俾 agent／做成 skill：用戶仍要提供咩

全權交 agent 都好，以下嘢 agent 唔准估、必須由用戶俾：

1. **身份**：為自己定為他人；為他人要被預約者身份證＋出生年月日。
2. **目標**：邊區邊間診所（可多區多間、邊間優先／排除）、幾點之後先要。
3. **接納方式**：身份對上自動接納，定每次彈窗確認；成功點通知。
4. **裝置**：iPhone／iPad USB 插 Mac、解鎖、HA Go 前景登入、開發者模式開好。
5. **簽名**：Apple ID 登入簽名要用戶親手入一次，唔經聊天俾密碼／驗證碼。

Agent 預先用環境變數俾齊，程序就唔彈任何引導窗，全程 agent 負責：

```bash
BOOK_FOR=others HKID_PREFIX=M HKID_DIGITS=123456 HKID_CHECK=A \
DOB_YEAR=1999 DOB_MONTH=1 DOB_DAY=1 \
TARGET_CLINICS="觀塘家庭醫學綜合中心,牛頭角賽馬會家庭醫學診所" \
TARGET_MINUTES=840 BOOKING_CONFIRM_MODE=auto \
python3 muse2HAgo.py
```

（上面身份係例子，唔好將真身份寫入檔案或 commit。）`TARGET_MINUTES=840` 即下午 2 點之後；`BOOKING_CONFIRM_MODE=popup` 即每次彈窗確認。身份硬閘、每約 30 秒刷新、截至推進驗證、只做必要動作、成功頁核對，全部寫死喺腳本，agent 照行就得。
