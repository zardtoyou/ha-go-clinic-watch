# clinic-watch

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

1. 改 `clinic_watch.py` 頂部：`DEADLINE`、`TARGET_DATE_PAT`、目標診所名、最早時間（搜尋 `14*60`）。
2. HA Go 登出要填身份證表單時，先 set 環境變數，唔好寫入檔案或 commit：
   `HKID_PREFIX / HKID_DIGITS / HKID_CHECK / DOB_YEAR / DOB_MONTH / DOB_DAY`
3. 喺 GUI Terminal 行 `python3 clinic_watch.py`，log 喺 `/tmp/clinic-watch.log`。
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
