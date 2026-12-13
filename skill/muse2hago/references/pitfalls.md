# 坑同解法

**冇開發者模式開關**：裝置未連過 Xcode，設定入面唔會有開關，唔係搵唔到，係未出現。裝 idevice-tools 行 `amfi show` 令開關出現，開咗重啟確認：

```bash
git clone https://github.com/jkcoxson/idevice && cd idevice
cargo build --release -p idevice-tools --bin idevice-tools
./target/release/idevice-tools --udid <裝置UDID> amfi show
```

**Poki 撳唔到**：iOS 27 以下冇 displayservice，Poki 類工具讀到畫面但撳唔到。要行 WDA 路線，即 iphone-control。

**iPad 座標偏移**：HA Go 喺 iPad 係放大版 iPhone app（375x667 置中），座標要加置中偏移（`TAP_OFFSET_X=324.5`、`TAP_OFFSET_Y=50.5`）；iPhone 用 0。

**假守候**：log 每 30 秒出 cycle，但畫面可以凍結舊時間，白守兩小時。解法：每輪撳完「更新」讀回畫面，驗目標診所格可見 + 「截至」時間有郁；`VERIFY-STALE` 即大聲警告，唔好扮守緊。
