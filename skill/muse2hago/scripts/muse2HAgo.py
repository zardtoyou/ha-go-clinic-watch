#!/usr/bin/env python3
import json, os, re, subprocess, time
from datetime import datetime, timezone, timedelta
HKT = timezone(timedelta(hours=8))
# --- Config: all personal/target values come from environment, never hardcode identity ---
TARGET_CLINIC = os.environ.get("TARGET_CLINIC", "")          # e.g. 某某家庭醫學綜合中心
DISTRICTS = [d for d in os.environ.get("DISTRICTS", "").split(",") if d]
EARLIEST_MIN = int(os.environ.get("EARLIEST_HOUR", "14")) * 60 + int(os.environ.get("EARLIEST_MINUTE", "0"))
_deadline = os.environ.get("DEADLINE_ISO", "")
DEADLINE = datetime.fromisoformat(_deadline) if _deadline else datetime.now(HKT) + timedelta(hours=12)
if DEADLINE.tzinfo is None: DEADLINE = DEADLINE.replace(tzinfo=HKT)
_date_labels = [d.strip() for d in os.environ.get("TARGET_DATE_LABELS", "明天").split(",") if d.strip()]
TARGET_DATE_PAT = re.compile("(" + "|".join(re.escape(d) for d in _date_labels) + ")")
IPHONE_CONTROL_BIN = os.environ.get("IPHONE_CONTROL_BIN", "iphone-control")
TAP_OFFSET_X = float(os.environ.get("TAP_OFFSET_X", "0"))   # iPad centred iPhone app: try 324.5
TAP_OFFSET_Y = float(os.environ.get("TAP_OFFSET_Y", "0"))   # iPad centred iPhone app: try 50.5
TIME_PAT = re.compile(r"(上午|下午|晚上|AM|PM)?\s*(\d{1,2})[:：](\d{2})")
IGNORE = {"更新","返回","收藏","資訊","離開","搜尋其他診所","暫時額滿禁用","輸入診所名字或地址","附近診所"}
LOG = open(os.environ.get("LOG_FILE", "/tmp/muse2HAgo.log"), "a", buffering=1)
ENV = {**os.environ, "PATH": "/opt/homebrew/bin:" + os.environ.get("PATH","")}
def notify(title, body):
    # 成功即通知：macOS 通知中心彈窗 + log，唔好淨係寫 log 等人發現
    try:
        subprocess.run(["osascript","-e",f'display notification "{body}" with title "{title}" sound name "Glass"'],timeout=10)
    except Exception: pass
def log(msg):
    line = f"{datetime.now(HKT):%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True); LOG.write(line + "\n")
import urllib.request, xml.etree.ElementTree as ET
import subprocess, os
_MCP=None; _MID=0
def _mcp():
    global _MCP
    if _MCP is None or _MCP.poll() is not None:
        _MCP=subprocess.Popen([IPHONE_CONTROL_BIN,"mcp"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
        _MCP.stdin.write(json.dumps({"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"clinic","version":"1"}}})+"\n"); _MCP.stdin.flush(); _MCP.stdout.readline()
        _MCP.stdin.write(json.dumps({"jsonrpc":"2.0","method":"notifications/initialized"})+"\n"); _MCP.stdin.flush()
    return _MCP
def mcp_call(name,args=None):
    global _MID; _MID+=1
    p=_mcp()
    p.stdin.write(json.dumps({"jsonrpc":"2.0","id":_MID,"method":"tools/call","params":{"name":name,"arguments":args or {}}})+"\n"); p.stdin.flush()
    return json.loads(p.stdout.readline())["result"]
def call(tool,args=None):
    if tool=="go_back":
        els=elements(); tap_label(els,"返回"); return {}
    return {}
def elements():
    try:
        r=mcp_call("iphone_list_elements")
        out=[]
        for e in r.get("structuredContent",{}).get("elements",[]):
            out.append({"type":e.get("type"),"label":e.get("label") or "","enabled":True,
                        "frame":{"x":e.get("x",0),"y":e.get("y",0),"width":e.get("width",0),"height":e.get("height",0)}})
        return out
    except Exception as ex:
        log(f"  MCP elements error: {ex}"); return []
def labels(els):
    return [(e.get("label") or "").strip() for e in els if (e.get("label") or "").strip()]
def tap_el(e):
    f=e.get("frame",{})
    x=f.get("x",0)+f.get("width",0)/2+TAP_OFFSET_X; y=f.get("y",0)+f.get("height",0)/2+TAP_OFFSET_Y
    mcp_call("iphone_tap",{"x":x,"y":y}); time.sleep(1)
def tap_label(els,name):
    for e in els:
        if name in (e.get("label") or ""):
            tap_el(e); return True
    return False
def swipe(up=True):
    if up: mcp_call("iphone_swipe",{"x1":512,"y1":600,"x2":512,"y2":250})
    else: mcp_call("iphone_swipe",{"x1":512,"y1":250,"x2":512,"y2":600})
    time.sleep(1)
def wda_set_by_label(hint,val):
    els=elements(); tap_label(els,hint); time.sleep(1)
    mcp_call("iphone_type_text",{"text":val})
def wda_picker_set(val):
    els=elements(); return tap_label(els,val)
def parse_time(label):
    m = TIME_PAT.search(label)
    if not m: return None
    ap, h, mi = m.group(1), int(m.group(2)), int(m.group(3))
    if ap in ("下午","晚上","PM") and h < 12: h += 12
    if ap in ("上午","AM") and h == 12: h = 0
    return h*60+mi
def try_book():
    for step in range(6):
        time.sleep(3)
        els = elements(); labs = labels(els); text = " | ".join(labs)
        log(f"  booking-screen[{step}]: {text[:400]}")
        if re.search(r"(預約成功|成功預約|已成功|預約編號|確認編號)", text):
            log("BOOKED: success text seen"); return True
        if "請稍後再嘗試" in text or "網絡無法" in text:
            log("  dialog in booking flow, dismiss + back")
            tap_label(els, "確定"); time.sleep(2); call("go_back"); return False
        date_ok = bool(TARGET_DATE_PAT.search(text))
        slots = []
        for e in els:
            lab = (e.get("label") or "").strip(); t = parse_time(lab)
            if t is not None and e.get("enabled", True): slots.append((t, lab, e))
        good = [x for x in slots if x[0] >= EARLIEST_MIN]
        if good and date_ok:
            good.sort(); log(f"  tapping slot {good[0][1]}"); tap_el(good[0][2]); continue
        if good and not date_ok:
            log(f"  slot >=earliest date unconfirmed: {[s[1] for s in good]} -> back")
            call("go_back"); return False
        conf = [e for e in els if e.get("type")=="Button" and e.get("enabled",True) and re.search(r"(確認預約|確認|提交|完成預約|確定預約)", (e.get("label") or ""))]
        if conf and date_ok and any((parse_time(l) or 0) >= EARLIEST_MIN for l in labs):
            log(f"  tapping confirm: {conf[0].get('label')}"); tap_el(conf[0]); continue
        if conf and step > 0 and date_ok:
            log(f"  tapping confirm (post-slot): {conf[0].get('label')}"); tap_el(conf[0]); continue
        log("  unknown booking screen, backing out"); call("go_back"); return False
    return False
def bookable(els):
    out = []
    last_clinic = ""
    for e in sorted(els, key=lambda x: x.get("frame", {}).get("y", 0)):
        lab0 = (e.get("label") or "").strip()
        if "家庭醫學" in lab0 and "預約家庭醫學診所" not in lab0:
            last_clinic = lab0
        lab = (e.get("label") or "").strip(); f = e.get("frame", {})
        if (e.get("type")=="Button" and e.get("enabled") and lab and lab not in IGNORE
            and "收藏" not in lab and "額滿" not in lab and "請選擇" not in lab
            and re.search(r"(預約|餘額|尚有|選擇|時段|登記)", lab) and lab not in ("接納預約", "放棄預約") and TARGET_CLINIC and TARGET_CLINIC in last_clinic
            and f.get("y",0) < 700):
            out.append(e)
    return out
def fill_identity(els, labs):
    """Logged-out identity form: fill HKID + DOB from environment variables, agree, 確定."""
    ident = {"hkid_prefix": os.environ.get("HKID_PREFIX",""), "hkid_digits": os.environ.get("HKID_DIGITS",""),
             "hkid_check": os.environ.get("HKID_CHECK",""), "dob_year": os.environ.get("DOB_YEAR",""),
             "dob_month": os.environ.get("DOB_MONTH",""), "dob_day": os.environ.get("DOB_DAY","")}
    if not all(ident.values()):
        log("  identity env vars missing; not filling identity form"); return False
    fields = [("開頭的英文字母", ident["hkid_prefix"]),
              ("頭六個數字", ident["hkid_digits"]),
              ("弧內的數字", ident["hkid_check"])]
    for hint, val in fields:
        try: wda_set_by_label(hint,val)
        except Exception as ex: log(f"  field {hint} err {ex}")
        time.sleep(1)
    # DOB pickers: tap each, then tap the matching number if a picker appears
    for hint, val, suffix in (("請選擇年", ident["dob_year"], "年"), ("請選擇月", ident["dob_month"], "月"), ("請選擇日", ident["dob_day"], "日")):
        m = [e for e in elements() if hint in (e.get("label") or "")]
        if m:
            tap_el(m[0]); time.sleep(2)
            els2 = elements()
            if not tap_label(els2, val + suffix):
                if not tap_label(els2, val): wda_picker_set(val + suffix)
            time.sleep(1)
            els2 = elements()
            tap_label(els2, "確定")
            time.sleep(1)
    els = elements(); labs = labels(els)
    if any("未選可選框" in l for l in labs):
        m = [e for e in els if "可選框" in (e.get("label") or "")]
        if m: tap_el(m[0]); time.sleep(1)
    log("  identity form -> tap 確定")
    return tap_label(elements(), "確定")

def main():
    log(f"START muse2HAgo: clinic={TARGET_CLINIC!r} districts={DISTRICTS} earliest={EARLIEST_MIN//60:02d}:{EARLIEST_MIN%60:02d} deadline={DEADLINE.isoformat()}")
    cycle = 0; district_idx = 0; in_district = 0; scrolled = 0
    last_asof = None; asof_unchanged = 0  # VERIFY: 刷新要讀回畫面證明，唔係程序活住就算守緊
    while datetime.now(HKT) < DEADLINE:
        cycle += 1
        try:
            els = elements(); labs = labels(els)
            dlg = [e for e in els if (e.get("label") or "").strip() in ("確定","確認","OK","好","知道了")
                   and any(k in l for l in labs for k in ("請稍後","系統提示","網絡無法","抱歉","尚有餘額"))]
            if dlg:
                log("  dismissing dialog"); tap_el(dlg[0]); time.sleep(2)
                els = elements(); labs = labels(els)
            district = DISTRICTS[district_idx] if DISTRICTS else ""
            status = [l for l in labs if "截至" in l or "額滿" in l or "餘額" in l]
            log(f"cycle {cycle} [{district} scroll={scrolled}]: {status}")
            if re.search(r"(預約成功|成功預約)", " ".join(labs)):
                log("BOOKED already"); return
            if any("香港身份證" in l for l in labs):
                fill_identity(els, labs); time.sleep(5); continue
            if "接納預約" in labs and TARGET_CLINIC and any(TARGET_CLINIC in l for l in labs):
                log("  accept screen for Kwun Tong centre: " + " | ".join(labs)[:300])
                if any("12月14日" in l or "明天" in l for l in labs) and any((parse_time(l) or 0) >= EARLIEST_MIN for l in labs):
                    tap_label(els, "接納預約"); time.sleep(4)
                    els3 = elements(); labs3 = labels(els3)
                    log("  after accept: " + " | ".join(labs3)[:400])
                    if any("預約成功" in l for l in labs3):
                        notify("HA Go 預約成功","見 log 檔"); log("BOOKED-CONFIRMED success page: " + " | ".join(labs3)[:500])
                        for nav in ("離開", "返回", "完成"):
                            if tap_label(els3, nav): break
                        time.sleep(3)
                        els4 = elements()
                        if tap_label(els4, "排隊"):
                            time.sleep(3)
                            log("  queue page: " + " | ".join(labels(elements()))[:400])
                        log("DONE booked"); return
                    continue
                else:
                    log("  accept screen not target date/earliest -> abandon")
                    tap_label(els, "放棄預約"); time.sleep(3); continue
            cands = bookable(els)
            if cands:
                log(f"  bookable: {[c.get('label') for c in cands]}")
                tap_el(cands[0])
                if try_book(): log("DONE booked"); return
                time.sleep(5); continue
            upd = [e for e in els if "更新" in (e.get("label") or "") or "請於" in (e.get("label") or "")]
            if not upd:
                log("  no update btn; labels=" + " | ".join(labs)[:300])
                for nav in ((district,) if any("未選" in l or "已選" in l for l in labs) else ()) + ("為自己預約","搜尋其他診所","九龍 未選","預約家庭醫學診所"):
                    if tap_label(els, nav):
                        log(f"  recovery nav: {nav}"); scrolled = 0; in_district = 0; break
                time.sleep(5); continue
            in_district += 1
            if len(DISTRICTS) > 1 and in_district >= 7 and scrolled == 0:
                district_idx = 1 - district_idx; in_district = 0
                log(f"  switching district -> {DISTRICTS[district_idx]}")
                if tap_label(els, "返回"):
                    time.sleep(3); els2 = elements()
                    if not tap_label(els2, DISTRICTS[district_idx]):
                        log("  district tap failed; labels=" + " | ".join(labels(els2))[:200])
                time.sleep(5); continue
            if district == os.environ.get("SCROLL_DISTRICT","") and district and scrolled < 2:
                if scrolled == 0 and "更新" in (upd[0].get("label") or ""): tap_el(upd[0]); time.sleep(3)
                swipe(up=True); scrolled += 1; time.sleep(5); continue
            if scrolled:
                swipe(up=False); swipe(up=False); scrolled = 0; time.sleep(5); continue
            if "更新" in (upd[0].get("label") or ""): tap_el(upd[0])
            # VERIFY（教訓：畫面凍結、log 照出 cycle，白守）：
            # 撳完「更新」必須讀回畫面，證明目標診所格見到＋「截至」時間有入系統。
            time.sleep(3)
            vels = elements(); vlabs = labels(vels)
            target_visible = TARGET_CLINIC and any(TARGET_CLINIC in l for l in vlabs)
            if not target_visible:
                swipe(up=True); time.sleep(3)
                vels = elements(); vlabs = labels(vels)
                target_visible = TARGET_CLINIC and any(TARGET_CLINIC in l for l in vlabs)
            asof = next((l for l in vlabs if "截至" in l), "")
            cooldown = next((l for l in vlabs if "請於" in l), "")
            if asof and asof == last_asof: asof_unchanged += 1
            else: last_asof = asof; asof_unchanged = 0
            log(f"  VERIFY target_visible={target_visible} asof={asof!r} cooldown={cooldown!r} asof_unchanged_cycles={asof_unchanged}")
            if not target_visible:
                log("  VERIFY-FAIL target clinic not on screen; not actually watching")
            if asof_unchanged >= 60:  # 約 30 分鐘「截至」冇郁：大聲警告，唔好扮守緊
                log("  VERIFY-STALE as-of time unchanged ~30min; check screenshot/update cooldown manually")
        except Exception as ex:
            log(f"  ERROR {type(ex).__name__}: {ex}")
        time.sleep(28)
    log(f"EXPIRED deadline {DEADLINE.isoformat()}, no slot booked")
if __name__ == "__main__":
    import sys
    if "--check-config" in sys.argv:
        print(json.dumps({"target_clinic_set": bool(TARGET_CLINIC), "districts": DISTRICTS,
                          "earliest": f"{EARLIEST_MIN//60:02d}:{EARLIEST_MIN%60:02d}",
                          "deadline": DEADLINE.isoformat(), "date_labels": _date_labels,
                          "iphone_control_bin": IPHONE_CONTROL_BIN,
                          "tap_offset": [TAP_OFFSET_X, TAP_OFFSET_Y]}, ensure_ascii=False))
    elif not TARGET_CLINIC:
        print("TARGET_CLINIC env var required"); sys.exit(2)
    else:
        main()
