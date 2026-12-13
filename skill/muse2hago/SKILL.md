---
name: muse2hago
version: 1.0.0
display_name_zh: muse2HAgo 診所預約守候
display_name_en: muse2HAgo Clinic Slot Watcher
description_zh: 用 iphone-control 操控插住 Mac 嘅 iPhone/iPad，每 30 秒刷新 HA Go 家庭醫學診所收藏頁，見到目標診所合資格時段自動接納，驗證預約成功頁同排隊頁後通知。只用自己部機、自己帳號、搶自己需要嘅一個位。
description_en: Watch HA Go family-medicine clinic favourites via iphone-control on a Mac-connected iPhone/iPad, refresh every 30 seconds, accept only an eligible slot at the target clinic, then verify the success and queue pages before notifying. Personal use, own device and account, one slot only.
description: Watch HA Go clinic slots and accept one eligible appointment on the user's own device. Use when the user asks to monitor HA Go family medicine clinic availability, wait for a clinic slot, or auto-accept a target clinic/date/time slot.
---

# muse2HAgo

將呢個 skill 交俾你嘅 agent，話佢知診所、日期、最早時間，agent 處理其餘步驟。

## 需要

- Mac + iPhone/iPad（iOS/iPadOS 17+，USB 插住 Mac）
- HA Go 已登入正式會員，目標診所已收藏
- Python 3
- iphone-control：`brew install derrors/tap/iphone-control`，跟指示 login + sign

## 用法

全部個人/目標值經環境變數傳入，唔好寫入檔案或 commit：

```bash
export TARGET_CLINIC='某某家庭醫學綜合中心'
export DISTRICTS='某某區'
export TARGET_DATE_LABELS='明天,12月14日'
export EARLIEST_HOUR=14 EARLIEST_MINUTE=0
export DEADLINE_ISO='2026-01-01T16:30:00+08:00'
# iPad 放大版 iPhone app 座標偏移；iPhone 保持 0
export TAP_OFFSET_X=324.5 TAP_OFFSET_Y=50.5
python3 scripts/muse2HAgo.py --check-config   # 先驗設定，唔掂裝置
python3 scripts/muse2HAgo.py                  # GUI Terminal 行
```

HA Go 登出要填身份證表單時，先 set 環境變數（值只留喺本機 shell，唔入檔案）：
`HKID_PREFIX / HKID_DIGITS / HKID_CHECK / DOB_YEAR / DOB_MONTH / DOB_DAY`。
缺任何一格，腳本唔填表。

睇 log `VERIFY target_visible=... asof=...` 確認真係刷新緊；見 `VERIFY-STALE` 即係畫面凍結，白守，要人手檢查。

## 安全邊界

- 只接納目標診所 + 目標日期 + 指定時間之後嘅時段，唔合資格即放棄。
- 接納後必須見「預約成功」頁，再去「排隊」頁核實，先算成功。
- 身份資料只經環境變數傳入，唔入 skill 包。
- 個人自用，請遵守 HA Go 條款同診所預約規則。唔囤積、唔代他人搶位。

## 坑

見 `references/pitfalls.md`：開發者模式開關、Poki 撳唔到、iPad 座標偏移、假守候驗證。
