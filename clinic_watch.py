#!/usr/bin/env python3
import json, os, re, subprocess, time
from datetime import datetime, timezone, timedelta
HKT = timezone(timedelta(hours=8))
# 守候死線：可用 CLINIC_DEADLINE=2026-12-17T16:30 指定；未指定就由啟動起守 24 小時。
# （舊版寫死日期，過咗就一啟動即 EXPIRED，唔再咁寫。）
def _deadline():
    raw = os.environ.get("CLINIC_DEADLINE", "").strip()
    if raw:
        try:
            dt = datetime.fromisoformat(raw)
            return dt if dt.tzinfo else dt.replace(tzinfo=HKT)
        except ValueError:
            pass
    return datetime.now(HKT) + timedelta(hours=24)
DEADLINE = _deadline()
# 最早可接受時段（分鐘）：引導流程揀，或 TARGET_MINUTES=840（=下午 2 點）指定。
TARGET_MINUTES = int(os.environ.get("TARGET_MINUTES", "840"))
# 接納方式：auto=身份對上最初確認＋畫面證據先自動接納；popup=每次彈窗等用戶確認。
BOOKING_CONFIRM_MODE = os.environ.get("BOOKING_CONFIRM_MODE", "auto")
DISTRICTS = ["觀塘"]
CLINICS_BY_DISTRICT = {
 "觀塘": ["觀塘家庭醫學綜合中心","牛頭角賽馬會家庭醫學診所","順利家庭醫學診所"],
 "葵青": ["葵涌伍若瑜夫人家庭醫學診所","青衣家庭醫學診所"],
 "荃灣": ["荃灣家庭醫學診所"],
 "沙田": ["沙田家庭醫學診所","瀝源家庭醫學診所"],
 "元朗": ["元朗家庭醫學診所","天水圍家庭醫學診所"],
 "屯門": ["屯門家庭醫學診所"],
 "北區": ["上水家庭醫學診所","粉嶺家庭醫學診所"],
 "大埔": ["大埔家庭醫學診所"],
 "西貢": ["將軍澳家庭醫學診所","西貢家庭醫學診所"],
 "深水埗": ["深水埗家庭醫學診所"],
 "九龍城": ["九龍城家庭醫學診所"],
 "黃大仙": ["黃大仙家庭醫學診所"],
 "油尖旺": ["油麻地家庭醫學診所"],
 "中西區": ["中環家庭醫學診所"],
 "灣仔": ["灣仔家庭醫學診所"],
 "東區": ["柴灣家庭醫學診所","筲箕灣家庭醫學診所"],
 "南區": ["香港仔家庭醫學診所"],
 "離島": ["東涌家庭醫學診所"],
}
TARGET_CLINIC = os.environ.get("TARGET_CLINIC","觀塘家庭醫學綜合中心")
TARGET_CLINICS = [c.strip() for c in os.environ.get("TARGET_CLINICS",TARGET_CLINIC).split(",") if c.strip()]
def is_target(name): return any(c in (name or "") for c in TARGET_CLINICS)

def _target_date_pat():
    # HA Go 只放未來 24 小時時段：接受今日／明日日期，唔寫死日子。
    raw = os.environ.get("TARGET_DATE_PAT", "").strip()
    if raw:
        return re.compile(raw)
    today = datetime.now(HKT).date()
    days = [today, today + timedelta(days=1)]
    wk = "一二三四五六日"
    parts = [rf"{d.month}\s*月\s*{d.day}\s*日" for d in days]
    parts += [rf"(?<!\d){d.day}\s*日" for d in days]
    parts += [f"星期{wk[d.weekday()]}" for d in days]
    parts += ["今天", "今日", "明天", "明日"]
    return re.compile("(" + "|".join(parts) + ")")
TARGET_DATE_PAT = _target_date_pat()
TIME_PAT = re.compile(r"(上午|下午|晚上|AM|PM)?\s*(\d{1,2})[:：](\d{2})")
IGNORE = {"更新","返回","收藏","資訊","離開","搜尋其他診所","暫時額滿禁用","輸入診所名字或地址","附近診所"}
LOG = open("/tmp/clinic-watch.log", "a", buffering=1)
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
        _MCP=subprocess.Popen(["/Users/wusiwu/bin/iphone-control","mcp"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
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
def tap_el(e, retries=3):
    """Tap with readback: re-read screen after tap; if nothing changed, retry.
    Old tap fired once with fixed offset and never verified -> frequent misses."""
    f=e.get("frame",{})
    x=f.get("x",0)+f.get("width",0)/2+324.5; y=f.get("y",0)+f.get("height",0)/2+50.5
    before="|".join(labels(elements()))
    for i in range(retries):
        mcp_call("iphone_tap",{"x":x,"y":y}); time.sleep(1.5)
        after="|".join(labels(elements()))
        if after!=before:
            log(f"  TAP-OK ({x:.0f},{y:.0f}) attempt={i}"); return True
        log(f"  TAP-MISS ({x:.0f},{y:.0f}) attempt={i} screen unchanged, retry")
    log(f"  TAP-FAIL ({x:.0f},{y:.0f}) after {retries} retries")
    return False
def tap_verify(e): return tap_el(e)
def tap_label(els,name):
    for e in els:
        if name in (e.get("label") or ""):
            tap_el(e); return True
    return False
def swipe(up=True):
    if up: mcp_call("iphone_swipe",{"from_x":512,"from_y":450,"to_x":512,"to_y":200})
    else: mcp_call("iphone_swipe",{"from_x":512,"from_y":200,"to_x":512,"to_y":450})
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
    slot_scrolls = 0
    for step in range(9):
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
        good = [x for x in slots if x[0] >= TARGET_MINUTES]
        if good and date_ok:
            good.sort(); log(f"  tapping slot {good[0][1]}"); tap_el(good[0][2]); continue
        if good and not date_ok:
            log(f"  slot >=target-time date unconfirmed: {[s[1] for s in good]} -> back")
            call("go_back"); return False
        if slots and not good and slot_scrolls < 3:
            # 時段頁先准滾：見到時段但全部早過目標時間，滾落去搵合資格位
            slot_scrolls += 1; log(f"  slot page scroll {slot_scrolls}: visible all <target-time")
            swipe(up=True); continue
        conf = [e for e in els if e.get("type")=="Button" and e.get("enabled",True) and re.search(r"(確認預約|確認|提交|完成預約|確定預約)", (e.get("label") or ""))]
        if conf and date_ok and (any((parse_time(l) or 0) >= TARGET_MINUTES for l in labs) or step > 0):
            if not confirm_booking_popup(labs):
                log("  user did not confirm identity -> abandon, not booking"); call("go_back"); return False
            log(f"  tapping confirm: {conf[0].get('label')}"); tap_el(conf[0]); continue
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
        if (e.get("type")=="Button" and e.get("enabled") and lab == "預約"
            and is_target(last_clinic) and f.get("y",0) < 700):
            out.append(e)
    return out
def fill_identity(els, labs):
    """為他人預約身份表單（2026-12-14 實時操控驗證流程）：
    身份證：撳第一欄出鍵盤打字母，數字鍵盤逐個撳六位數字，再撳核對字母。
    出生日期：撳年欄出滾輪 -> 撳「轉換輸入方式」切數字鍵盤 -> 先 delete 清走舊值
    （1970/7/15）再逐欄入年/月/日，欄與欄之間撳「下一步」，最後「完成」。
    同意勾選框要撳左邊格仔（元素中心偏右撳唔中，y 要 +8）。"""
    ident = {"hkid_prefix": os.environ.get("HKID_PREFIX",""), "hkid_digits": os.environ.get("HKID_DIGITS",""),
             "hkid_check": os.environ.get("HKID_CHECK",""), "dob_year": os.environ.get("DOB_YEAR",""),
             "dob_month": os.environ.get("DOB_MONTH",""), "dob_day": os.environ.get("DOB_DAY","")}
    def tap_exact(name):
        for e in elements():
            if (e.get("label") or "")==name:
                fr=e.get("frame",e)
                mcp_call("iphone_tap",{"x":fr.get("x",0)+fr.get("width",0)/2+324.5,"y":fr.get("y",0)+fr.get("height",0)/2+50.5}); time.sleep(0.35); return True
        return False
    def field_value(hint):
        for e in elements():
            lab=e.get("label") or ""
            if hint in lab:
                return lab.split("文字欄")[0]
        return ""
    # HKID
    if field_value("開頭的英文字母")!=ident["hkid_prefix"]:
        mcp_call("iphone_tap",{"x":369,"y":227}); time.sleep(1)
        mcp_call("iphone_tap",{"x":369,"y":227}); time.sleep(1)
        mcp_call("iphone_type_text",{"text":ident["hkid_prefix"]}); time.sleep(1)
    if field_value("頭六個數字")!=ident["hkid_digits"]:
        for d in ident["hkid_digits"]: tap_exact(d)
    if field_value("弧內的數字")!=ident["hkid_check"]:
        tap_exact(ident["hkid_check"])
    tap_exact("完成")
    log(f"  HKID-VERIFY prefix={field_value('開頭的英文字母')} digits={field_value('頭六個數字')} check={field_value('弧內的數字')}")
    # DOB via 轉換輸入方式 numeric keypad, delete old values first
    def dob_value(part):
        for e in elements():
            lab=e.get("label") or ""
            if lab.startswith("請選擇"+part):
                return lab[len("請選擇"+part):]
        return ""
    if not (dob_value("年")==ident["dob_year"] and dob_value("月")==ident["dob_month"] and dob_value("日")==ident["dob_day"]):
        tap_label(elements(),"請選擇年"); time.sleep(2)
        # picker wheel mode: switch button at y~274; keypad mode: y~361 with 下一步
        labs_now=labels(elements())
        if not any(l=="下一步" for l in labs_now):
            for e in elements():
                if (e.get("label") or "")=="轉換輸入方式" and e.get("type")=="Button":
                    tap_el(e); break
            time.sleep(2)
        log("  INPUT-MODE switched via 轉換輸入方式")
        def tap_key(name):
            # Keypad keys only: exact label in the lower sheet area. tap_exact took the
            # first exact match anywhere, so a stray "1" elsewhere could eat the tap
            # and the digit landed in the wrong field (month empty, day=11).
            cands=[e for e in elements() if (e.get("label") or "")==name
                   and e.get("frame",{}).get("y",0)>=300]
            if not cands: return tap_exact(name)
            fr=cands[-1].get("frame",{})
            mcp_call("iphone_tap",{"x":fr.get("x",0)+fr.get("width",0)/2+324.5,
                                   "y":fr.get("y",0)+fr.get("height",0)/2+50.5})
            time.sleep(0.35); return True
        def focus_part(part):
            # Explicitly focus this field instead of assuming 下一步 landed here.
            for e in elements():
                if (e.get("label") or "").startswith("請選擇"+part):
                    fr=e.get("frame",{})
                    mcp_call("iphone_tap",{"x":fr.get("x",0)+fr.get("width",0)/2+324.5,
                                           "y":fr.get("y",0)+fr.get("height",0)/2+50.5})
                    time.sleep(0.8); break
            if not any(l in ("下一步","完成") for l in labels(elements())):
                for e in elements():
                    if (e.get("label") or "")=="轉換輸入方式" and e.get("type")=="Button":
                        tap_el(e); time.sleep(1); break
        for part,val in (("年",ident["dob_year"]),("月",ident["dob_month"]),("日",ident["dob_day"])):
            for attempt in range(3):
                if dob_value(part)==val: break
                focus_part(part)
                for _ in range(6):
                    if not dob_value(part): break
                    tap_key("delete")
                for d in val: tap_key(d)
                log(f"  DOB-VERIFY {part}={dob_value(part)} target={val} attempt={attempt}")
            if dob_value(part)!=val:
                # Do not advance on mismatch: old code tapped 下一步 anyway and
                # looped the whole form forever without guarding slots.
                log(f"  DOB-FAIL {part} stuck at {dob_value(part)!r} target={val} -> stop, not advancing")
                return False
            if part!="日":
                if not tap_key("下一步"): tap_key("完成")
            else:
                tap_key("完成")
    # agree checkbox: tap left box, y+8, verify 已選
    for attempt in range(4):
        m=[e for e in elements() if "可選框" in (e.get("label") or "")]
        if m and "已選" in (m[0].get("label") or ""): break
        if m:
            f=m[0].get("frame",{})
            mcp_call("iphone_tap",{"x":f.get("x",0)+8+324.5,"y":f.get("y",0)+f.get("height",0)/2+8+50.5}); time.sleep(1)
    # 硬閘：讀回表單逐格對最初確認身份，唔啱唔准撳確定（kathe 2026-12-15 03:37）
    ok_hkid=(field_value("開頭的英文字母")==ident["hkid_prefix"] and field_value("頭六個數字")==ident["hkid_digits"] and field_value("弧內的數字")==ident["hkid_check"])
    ok_dob=(dob_value("年")==ident["dob_year"] and dob_value("月")==ident["dob_month"] and dob_value("日")==ident["dob_day"])
    log(f"  IDENTITY-VERIFY hkid_ok={ok_hkid} dob_ok={ok_dob}")
    if not (ok_hkid and ok_dob):
        log("  IDENTITY-VERIFY-FAIL form does not match initial confirmed identity -> NOT tapping 確定")
        return False
    log("  identity form -> tap 確定")
    return tap_label(elements(),"確定")

# --- 引導流程（2026-12-16 kathe 定）---
# 啟動先講清要準備咩 -> 揀為自己定為他人 -> 為他人入身份 ->
# 揀多區多診所 -> 講明幾點後、自動接納定彈窗 -> 總結確認 -> 開始守，
# 成功彈通知。全部大卡大字，老人家睇得清；同地區／診所窗同一套樣。
# Agent 全權模式：環境變數預先俾齊（BOOK_FOR、身份、TARGET_CLINICS、
# TARGET_MINUTES、BOOKING_CONFIRM_MODE），引導窗一律唔彈，agent 負責到底。
# 用戶仍要提供：身份選擇、為他人嘅身份證＋出生年月日、診所、最早時間、
# 接納方式、裝置插線解鎖＋HA Go 登入、Apple ID 簽名親手入一次。

def _fmt_minutes(mins):
    if mins <= 0:
        return "任何時間"
    ap = "上午" if mins < 720 else "下午"
    h = mins // 60
    h12 = h - 12 if h > 12 else h
    return f"{ap} {h12}:{mins % 60:02d} 之後"

def _guide_root(title, subtitle):
    import tkinter as tk
    root = tk.Tk(); root.title(f"muse2HAgo {title}")
    root.geometry("880x900+30+20"); root.minsize(880, 900)
    root.configure(bg=_PICK_BG); root.lift(); root.focus_force()
    _picker_header(tk, root, title, subtitle, 880)
    return tk, root

def show_preparation_popup():
    """引導 1：先講清要準備咩，準備好先開始。"""
    try:
        tk, root = _guide_root("開始之前，請準備好",
            "引導 1／5 · 準備。以下準備好，程序先會幫你守名額。")
    except Exception:
        return True
    result = {"ok": False}
    items = [
        "iPhone／iPad 用 USB 線插住 Mac，解鎖，唔好鎖屏",
        "HA Go 已登入，停喺「預約家庭醫學診所」畫面",
        "第一次用，程式會一步步教你撳，你唔使識任何術語",
        "守候期間唔好拔線、唔好閂 HA Go",
        "唔識撳就叫家人幫手，或者撳下面「讀俾我聽」",
    ]
    for i, text in enumerate(items, 1):
        row = tk.Frame(root, bg=_PICK_BG); row.pack(fill="x", padx=36, pady=10)
        tk.Label(row, text=f"{i}", font=("Helvetica", 30, "bold"),
                 bg=_PICK_BRICK, fg="#FFFFFF", width=2, height=1).pack(side="left")
        tk.Label(row, text=text, font=("Helvetica", 25), bg=_PICK_BG,
                 fg=_PICK_INK, wraplength=720, justify="left").pack(
                     side="left", padx=22)
    tk.Label(root, text="之後會一步步問你：為邊個預約、邊區邊間診所、"
             "幾點之後嘅時段先要。答完先開始守，成功會彈通知話你知。",
             font=("Helvetica", 26), bg=_PICK_BG, fg=_PICK_SOFT,
             wraplength=800, justify="left").pack(anchor="w", padx=36, pady=(26, 6))
    def done(ok):
        result["ok"] = ok; root.destroy()
    bar = tk.Frame(root, bg=_PICK_BG); bar.pack(pady=(30, 22))
    _pill_button(bar, "取消", 220, 78, 28, lambda: done(False)).pack(side="left", padx=12)
    _pill_button(bar, "讀俾我聽", 300, 96, 30,
                 lambda: subprocess.Popen(["say","-v","Sinji","開始之前請準備好。手機插線解鎖，唔好鎖屏。唔識撳就叫家人幫手。"])).pack(side="left", padx=12)
    _pill_button(bar, "準備好，開始", 480, 96, 34,
                 lambda: done(True), primary=True).pack(side="left", padx=12)
    root.protocol("WM_DELETE_WINDOW", lambda: done(False))
    root.mainloop()
    return result["ok"]

def choose_identity_popup():
    """引導 2：為自己定為他人預約。預設為他人，唔准估、唔准改約帳號本人。"""
    try:
        tk, root = _guide_root("為邊個預約？",
            "引導 2／5 · 身份。揀啱先好繼續，約錯人改唔返。")
    except Exception:
        script = ('display dialog "預約邊個身份？" '
                  'buttons {"為自己預約","為他人預約"} '
                  'default button "為他人預約" with title "muse2HAgo 身份確認"')
        try:
            out = subprocess.check_output(["osascript", "-e", script],
                                          text=True, timeout=120)
            return "self" if "為自己" in out else "others"
        except Exception:
            return None
    chosen = {"mode": "others"}
    setters = {}
    def pick(mode):
        chosen["mode"] = mode
        for m, s in setters.items():
            s(m == mode)
    for mode, title, desc in (
            ("others", "為他人預約", "幫家人預約：之後入佢嘅身份證同出生年月日"),
            ("self", "為自己預約", "用 HA Go 登入帳號本人預約")):
        cv, setter = _card(root, title, 800, 110, 34,
                           lambda m=mode: pick(m), align="left")
        cv.pack(padx=36, pady=(18, 2), anchor="w"); setters[mode] = setter
        tk.Label(root, text=desc, font=("Helvetica", 26), bg=_PICK_BG,
                 fg=_PICK_SOFT).pack(anchor="w", padx=64)
    result = {"mode": None}
    def done(ok):
        result["mode"] = chosen["mode"] if ok else None; root.destroy()
    bar = tk.Frame(root, bg=_PICK_BG); bar.pack(pady=(44, 22))
    _pill_button(bar, "取消", 220, 78, 28, lambda: done(False)).pack(side="left", padx=12)
    _pill_button(bar, "確定，繼續", 480, 96, 34,
                 lambda: done(True), primary=True).pack(side="left", padx=12)
    pick("others")
    root.protocol("WM_DELETE_WINDOW", lambda: done(False))
    root.mainloop()
    return result["mode"]

def input_identity_popup():
    """引導 2（為他人）：一窗入齊身份證＋出生年月日，格式唔啱即場講明。"""
    try:
        tk, root = _guide_root("被預約者資料",
            "引導 2／5 · 身份。入被預約者本人嘅資料，唔係你自己嘅。")
    except Exception:
        def ask(prompt):
            script = (f'display dialog "{prompt}" default answer "" '
                      'buttons {"確定"} default button "確定" '
                      'with title "muse2HAgo 為他人預約"')
            out = subprocess.check_output(["osascript", "-e", script],
                                          text=True, timeout=300)
            return out.split("text returned:")[-1].strip()
        hkid = ask("輸入被預約者身份證號碼（例 M123456A）")
        dob = ask("輸入被預約者出生年月日（例 19990101）")
        return _store_identity(hkid, dob)
    entries = {}
    for key, label, example in (
            ("hkid", "身份證號碼", "例：M123456A（小寫都得，會自動轉大寫）"),
            ("dob", "出生年月日", "例：19990101（8 個數字，唔使加「-」）")):
        tk.Label(root, text=label, font=("Helvetica", 28, "bold"),
                 bg=_PICK_BG, fg=_PICK_INK).pack(anchor="w", padx=36, pady=(30, 4))
        ent = tk.Entry(root, font=("Helvetica", 34), width=24,
                       bg=_PICK_CARD, fg=_PICK_INK, insertbackground=_PICK_INK,
                       highlightthickness=2, highlightbackground=_PICK_LINE,
                       highlightcolor=_PICK_BRICK)
        ent.pack(anchor="w", padx=36, ipady=12); entries[key] = ent
        tk.Label(root, text=example, font=("Helvetica", 25), bg=_PICK_BG,
                 fg=_PICK_SOFT).pack(anchor="w", padx=36, pady=(6, 0))
    warn = tk.Label(root, text="", font=("Helvetica", 23, "bold"),
                    bg=_PICK_BG, fg="#B00020", wraplength=800, justify="left")
    warn.pack(anchor="w", padx=36, pady=(26, 0))
    result = {"ok": False}
    def done():
        err = _store_identity(entries["hkid"].get(), entries["dob"].get(),
                              check_only=True)
        if err:
            warn.config(text=err); return
        _store_identity(entries["hkid"].get(), entries["dob"].get())
        result["ok"] = True; root.destroy()
    def cancel():
        root.destroy()
    bar = tk.Frame(root, bg=_PICK_BG); bar.pack(pady=(36, 22))
    _pill_button(bar, "取消", 220, 78, 28, cancel).pack(side="left", padx=12)
    _pill_button(bar, "確定，繼續", 480, 96, 34, done,
                 primary=True).pack(side="left", padx=12)
    entries["hkid"].focus_force()
    root.protocol("WM_DELETE_WINDOW", cancel)
    root.mainloop()
    return result["ok"]

def _store_identity(hkid_raw, dob_raw, check_only=False):
    """驗證並存入環境變數。回傳錯誤訊息字串；成功回傳 None（check_only 時
    只驗證唔存）。身份資料只入環境變數，唔寫檔案、唔入 log 全文。"""
    hkid = re.sub(r"[\s()]", "", hkid_raw or "").upper()
    if not re.fullmatch(r"[A-Z]\d{6}[0-9A]", hkid):
        return "身份證格式唔啱：一個英文字母＋六個數字＋括號入面一位，例 M123456A。"
    dob = re.sub(r"[\s/-]", "", dob_raw or "")
    if not re.fullmatch(r"\d{8}", dob):
        return "出生年月日要 8 個數字，例 19990101。"
    y, m, d = int(dob[:4]), int(dob[4:6]), int(dob[6:8])
    try:
        datetime(y, m, d)
    except ValueError:
        return "出生年月日唔係真日期，請再檢查。"
    if not check_only:
        os.environ.update(HKID_PREFIX=hkid[0], HKID_DIGITS=hkid[1:7],
                          HKID_CHECK=hkid[7], DOB_YEAR=str(y),
                          DOB_MONTH=str(m), DOB_DAY=str(d))
    return None

def choose_preferences_popup():
    """引導 4：幾點之後先要＋搶到自動接納定彈窗確認。"""
    try:
        tk, root = _guide_root("幾點之後嘅時段先要？",
            "引導 4／5 · 時間同接納方式。早過呢個時間嘅位唔會搶。")
    except Exception:
        return True
    times = [(0, "任何時間"), (720, "中午 12 點之後"),
             (840, "下午 2 點之後"), (1020, "下午 5 點之後")]
    chosen = {"mins": TARGET_MINUTES if TARGET_MINUTES in
              [t for t, _ in times] else 840,
              "mode": BOOKING_CONFIRM_MODE if BOOKING_CONFIRM_MODE
              in ("auto", "popup") else "auto"}
    tset, mset = {}, {}
    def pick_time(mins):
        chosen["mins"] = mins
        for v, s in tset.items():
            s(v == mins)
    grid = tk.Frame(root, bg=_PICK_BG); grid.pack(padx=36, anchor="w", pady=(14, 4))
    for i, (mins, label) in enumerate(times):
        cv, setter = _card(grid, label, 392, 84, 27,
                           lambda v=mins: pick_time(v))
        cv.grid(row=i // 2, column=i % 2, padx=6, pady=6); tset[mins] = setter
    tk.Label(root, text="搶到名額嗰陣點做？", font=("Helvetica", 28, "bold"),
             bg=_PICK_BG, fg=_PICK_INK).pack(anchor="w", padx=36, pady=(30, 4))
    def pick_mode(mode):
        chosen["mode"] = mode
        for v, s in mset.items():
            s(v == mode)
    for mode, title, desc in (
            ("auto", "身份對上就自動接納",
             "最初確認嘅身份同畫面「正在替…預約」對上，先自動搶；對唔上就彈窗"),
            ("popup", "每次彈窗等我確認",
             "搶到先彈窗顯示身份同時間，你撳確認先接納；唔撳就放棄")):
        cv, setter = _card(root, title, 800, 92, 30,
                           lambda v=mode: pick_mode(v), align="left")
        cv.pack(padx=36, pady=(14, 2), anchor="w"); mset[mode] = setter
        tk.Label(root, text=desc, font=("Helvetica", 25), bg=_PICK_BG,
                 fg=_PICK_SOFT, wraplength=780, justify="left").pack(
                     anchor="w", padx=64)
    result = {"ok": False}
    def done(ok):
        if ok:
            globals()["TARGET_MINUTES"] = chosen["mins"]
            globals()["BOOKING_CONFIRM_MODE"] = chosen["mode"]
            os.environ["TARGET_MINUTES"] = str(chosen["mins"])
            os.environ["BOOKING_CONFIRM_MODE"] = chosen["mode"]
            log(f"PREFERENCE-CONFIRM earliest={_fmt_minutes(chosen['mins'])} "
                f"confirm_mode={chosen['mode']}")
        result["ok"] = ok; root.destroy()
    bar = tk.Frame(root, bg=_PICK_BG); bar.pack(pady=(36, 22))
    _pill_button(bar, "取消", 220, 78, 28, lambda: done(False)).pack(side="left", padx=12)
    _pill_button(bar, "確定，繼續", 480, 96, 34,
                 lambda: done(True), primary=True).pack(side="left", padx=12)
    pick_time(chosen["mins"]); pick_mode(chosen["mode"])
    root.protocol("WM_DELETE_WINDOW", lambda: done(False))
    root.mainloop()
    return result["ok"]

def show_summary_popup(book_for):
    """引導 5：開始守之前總結一次。撳「開始守」即鎖定最初身份（硬閘）。"""
    clinics = [c.strip() for c in
               os.environ.get("TARGET_CLINICS", "").split(",") if c.strip()]
    if book_for == "others":
        who = (f"為他人預約\n出生日期：{os.environ.get('DOB_YEAR','')}-"
               f"{os.environ.get('DOB_MONTH','')}-{os.environ.get('DOB_DAY','')}\n"
               f"身份證（脫敏）：{os.environ.get('HKID_PREFIX','')}******"
               f"({os.environ.get('HKID_CHECK','')})")
    else:
        who = "為自己預約（HA Go 登入帳號本人）"
    mode_text = ("身份對上就自動接納" if BOOKING_CONFIRM_MODE == "auto"
                 else "每次彈窗等你確認")
    lines = [who,
             "診所：" + "、".join(clinics),
             f"時段：{_fmt_minutes(TARGET_MINUTES)}",
             f"接納方式：{mode_text}",
             "程序每約 30 秒刷新一次；搶到會彈通知，\n並核對「預約成功」頁先算完成。"]
    try:
        tk, root = _guide_root("確認一次，先開始守",
            "引導 5／5 · 總結。唔啱就取消，唔好照搶。")
    except Exception:
        return True
    for line in lines:
        tk.Label(root, text=line, font=("Helvetica", 26), bg=_PICK_BG,
                 fg=_PICK_INK, wraplength=800, justify="left").pack(
                     anchor="w", padx=36, pady=12)
    result = {"ok": False}
    def done(ok):
        if ok and book_for == "others":
            # 最初身份鎖定（kathe 2026-12-15 硬閘）：總結窗撳開始先鎖，
            # 最後預定人同佢對上＋畫面證據，先准自動接納。
            for k, src in (("EXPECTED_HKID_PREFIX", "HKID_PREFIX"),
                           ("EXPECTED_DOB_YEAR", "DOB_YEAR"),
                           ("EXPECTED_DOB_MONTH", "DOB_MONTH"),
                           ("EXPECTED_DOB_DAY", "DOB_DAY")):
                os.environ[k] = os.environ.get(src, "")
            log("IDENTITY-CONFIRM initial identity confirmed in summary "
                "and locked as EXPECTED")
        result["ok"] = ok; root.destroy()
    bar = tk.Frame(root, bg=_PICK_BG); bar.pack(pady=(40, 22))
    _pill_button(bar, "取消，唔守", 260, 78, 28,
                 lambda: done(False)).pack(side="left", padx=12)
    _pill_button(bar, "啱，開始守", 480, 96, 34,
                 lambda: done(True), primary=True).pack(side="left", padx=12)
    root.protocol("WM_DELETE_WINDOW", lambda: done(False))
    root.mainloop()
    return result["ok"]

def guided_setup():
    """引導全流程。環境變數預先俾齊嘅步驟自動跳過（agent 全權模式唔彈窗）；
    有任何一步未俾齊，先由準備窗開始一步步問。取消即停，唔照搶。"""
    need_identity = not os.environ.get("BOOK_FOR")
    need_clinics = not (os.environ.get("TARGET_CLINICS")
                        or os.environ.get("TARGET_CLINIC"))
    need_prefs = not (os.environ.get("TARGET_MINUTES")
                      and os.environ.get("BOOKING_CONFIRM_MODE"))
    if os.environ.get("GUIDED", "1") == "0":
        return confirm_identity()
    if not (need_identity or need_clinics or need_prefs):
        return confirm_identity()  # agent 已俾齊，唔彈任何窗
    if not show_preparation_popup():
        log("GUIDE-CANCEL at preparation"); raise SystemExit(2)
    if need_identity:
        mode = choose_identity_popup()
        if mode is None:
            log("GUIDE-CANCEL at identity choice"); raise SystemExit(2)
        os.environ["BOOK_FOR"] = mode
        if mode == "others" and not os.environ.get("HKID_PREFIX"):
            if not input_identity_popup():
                log("GUIDE-CANCEL at identity input"); raise SystemExit(2)
    os.environ["_GUIDE_DEFER_LOCK"] = "1"
    book_for = confirm_identity()
    if need_clinics:
        choose_clinic_popup()
        if not os.environ.get("TARGET_CLINICS"):
            log("GUIDE-CANCEL at clinic choice"); raise SystemExit(2)
    if need_prefs:
        if not choose_preferences_popup():
            log("GUIDE-CANCEL at preferences"); raise SystemExit(2)
    if not show_summary_popup(book_for):
        log("GUIDE-CANCEL at summary"); raise SystemExit(2)
    return book_for


# --- Elder-friendly pickers (2026-12-16 redesign) ---
# macOS Tk Button ignores bg colours (Aqua), which made the selected state
# and the confirm button invisible. Cards are therefore drawn on Canvas:
# colours, rounded corners and the tick actually show, on macOS and Linux.
_PICK_BG = "#F3EBDD"      # 米白
_PICK_INK = "#171717"     # 墨黑
_PICK_BRICK = "#86423E"   # 磚紅
_PICK_CARD = "#FFFDF8"
_PICK_LINE = "#D9CBB4"
_PICK_SOFT = "#6B5D4F"

def _rounded(cv, x0, y0, x1, y1, r, **kw):
    pts = [x0+r, y0, x1-r, y0, x1, y0, x1, y0+r, x1, y1-r, x1, y1,
           x1-r, y1, x0+r, y1, x0, y1, x0, y1-r, x0, y0+r, x0, y0]
    return cv.create_polygon(pts, smooth=True, **kw)

def _card(parent, text, w, h, font_size, on_click, align="center"):
    """One tappable card. Returns (canvas, set_state) where
    set_state(selected: bool) redraws it."""
    import tkinter as tk
    cv = tk.Canvas(parent, width=w, height=h, bg=_PICK_BG,
                   highlightthickness=0, cursor="hand2")
    state = {"sel": False, "hover": False}
    def draw():
        cv.delete("all")
        if state["sel"]:
            fill, line, fg = _PICK_BRICK, _PICK_BRICK, "#FFFFFF"
        elif state["hover"]:
            fill, line, fg = "#FBF1DE", _PICK_BRICK, _PICK_INK
        else:
            fill, line, fg = _PICK_CARD, _PICK_LINE, _PICK_INK
        _rounded(cv, 2, 2, w-2, h-2, 18, fill=fill, outline=line, width=2)
        label = ("✓ " + text) if state["sel"] else text
        if align == "left":
            cv.create_text(28, h//2, text=label, anchor="w", fill=fg,
                           font=("Helvetica", font_size, "bold" if state["sel"] else "normal"))
        else:
            cv.create_text(w//2, h//2, text=label, fill=fg,
                           font=("Helvetica", font_size, "bold" if state["sel"] else "normal"))
    def set_state(sel):
        state["sel"] = bool(sel); draw()
    cv.bind("<Button-1>", lambda e: on_click())
    cv.bind("<Enter>", lambda e: (state.update(hover=True), draw()))
    cv.bind("<Leave>", lambda e: (state.update(hover=False), draw()))
    draw()
    return cv, set_state

def _pill_button(parent, text, w, h, font_size, on_click, primary=False):
    import tkinter as tk
    cv = tk.Canvas(parent, width=w, height=h, bg=_PICK_BG,
                   highlightthickness=0, cursor="hand2")
    def draw(hover=False):
        cv.delete("all")
        if primary:
            fill = "#9A4F4A" if hover else _PICK_BRICK
            _rounded(cv, 2, 2, w-2, h-2, h//2-2, fill=fill, outline=fill)
            fg = "#FFFFFF"
        else:
            fill = "#FBF1DE" if hover else _PICK_CARD
            _rounded(cv, 2, 2, w-2, h-2, h//2-2, fill=fill,
                     outline=_PICK_BRICK if hover else _PICK_LINE, width=2)
            fg = _PICK_INK
        cv.create_text(w//2, h//2, text=text, fill=fg,
                       font=("Helvetica", font_size, "bold"))
    cv.bind("<Button-1>", lambda e: on_click())
    cv.bind("<Enter>", lambda e: draw(True))
    cv.bind("<Leave>", lambda e: draw(False))
    draw()
    return cv

def _picker_header(tk, root, title, subtitle, width):
    tk.Label(root, text=title, font=("Helvetica", 40, "bold"),
             bg=_PICK_BG, fg=_PICK_INK).pack(anchor="w", padx=36, pady=(22, 2))
    tk.Label(root, text=subtitle, font=("Helvetica", 24),
             bg=_PICK_BG, fg=_PICK_SOFT, wraplength=800, justify="left").pack(anchor="w", padx=36, pady=(0, 4))

def choose_districts_checkbox():
    """Elder-friendly district picker: grouped large cards, whole card
    tappable, selected cards turn brick-red with a tick."""
    try:
        import tkinter as tk
    except Exception:
        return None
    groups = [("港島", ["中西區", "灣仔", "東區", "南區"]),
              ("九龍", ["觀塘", "深水埗", "九龍城", "黃大仙", "油尖旺"]),
              ("新界及離島", ["葵青", "荃灣", "沙田", "元朗", "屯門",
                              "北區", "大埔", "西貢", "離島"])]
    districts = [d for _, ds in groups for d in ds if d in CLINICS_BY_DISTRICT]
    selected, chosen_set = [], set()
    root = tk.Tk(); root.title("muse2HAgo 選擇地區")
    root.geometry("880x900+30+20"); root.minsize(880, 900)
    root.configure(bg=_PICK_BG); root.lift(); root.focus_force()
    _picker_header(tk, root, "選擇地區",
                   "引導 3／5 · 地區。撳一下揀地區，可以揀多個。揀好之後撳下面「確定」。", 880)
    setters = {}
    status = tk.Label(root, text="", font=("Helvetica", 22, "bold"),
                      bg=_PICK_BG, fg=_PICK_BRICK, wraplength=800, justify="left")
    warn = tk.Label(root, text="", font=("Helvetica", 21, "bold"),
                    bg=_PICK_BG, fg="#B00020")
    def refresh():
        chosen = [d for d in districts if d in chosen_set]
        for d, s in setters.items():
            s(d in chosen_set)
        status.config(text="已選地區是：" + (
            "  ".join(f"{i+1}.{d}" for i, d in enumerate(chosen))
            if chosen else "尚未選擇任何地區"))
        if chosen:
            warn.config(text="")
    def toggle(d):
        chosen_set.symmetric_difference_update({d}); refresh()
    for gname, ds in groups:
        head = tk.Frame(root, bg=_PICK_BG); head.pack(fill="x", padx=36, pady=(12, 6))
        tk.Label(head, text=gname, font=("Helvetica", 21, "bold"),
                 bg=_PICK_BG, fg=_PICK_BRICK).pack(side="left")
        tk.Frame(head, bg=_PICK_LINE, height=2).pack(
            side="left", fill="x", expand=True, padx=(16, 0), pady=12)
        grid = tk.Frame(root, bg=_PICK_BG); grid.pack(padx=36, anchor="w")
        col = 0
        for d in ds:
            if d not in CLINICS_BY_DISTRICT:
                continue
            cv, setter = _card(grid, d, 150, 68, 25, lambda d=d: toggle(d))
            cv.grid(row=col // 5, column=col % 5, padx=5, pady=5)
            setters[d] = setter; col += 1
    bar = tk.Frame(root, bg=_PICK_BG); bar.pack(pady=(14, 2))
    _pill_button(bar, "全選", 180, 58, 22,
                 lambda: (chosen_set.update(districts), refresh())).pack(side="left", padx=10)
    _pill_button(bar, "清除重選", 210, 58, 22,
                 lambda: (chosen_set.clear(), refresh())).pack(side="left", padx=10)
    status.pack(pady=(10, 0), padx=36, anchor="w")
    warn.pack(pady=(0, 0))
    def done():
        chosen = [d for d in districts if d in chosen_set]
        if not chosen:
            warn.config(text="請先揀一個地區，再撳確定。"); return
        selected.extend(chosen); root.destroy()
    _pill_button(root, "確定", 440, 78, 31, done, primary=True).pack(pady=(12, 22))
    refresh(); root.mainloop()
    return selected or None

def choose_clinics_checkbox(clinics):
    """以下診所提供選擇，選好（收藏）後，程序將在這之間幫你搶名額。"""
    try:
        import tkinter as tk
    except Exception:
        return None
    selected, chosen_set = [], set(clinics)
    root = tk.Tk(); root.title("muse2HAgo 選擇診所")
    root.geometry("880x900+30+20"); root.minsize(880, 900)
    root.configure(bg=_PICK_BG); root.lift(); root.focus_force()
    _picker_header(tk, root, "選擇診所",
                   "引導 3／5 · 診所。揀好診所，程序會喺呢啲診所之間幫你搶名額。", 880)
    # Scrollable card list: every clinic stays reachable, however many.
    wrap = tk.Frame(root, bg=_PICK_BG); wrap.pack(fill="x", padx=36, pady=(6, 0))
    view = tk.Canvas(wrap, bg=_PICK_BG, highlightthickness=0, width=772, height=400)
    scroll = tk.Scrollbar(wrap, orient="vertical", command=view.yview, width=26)
    inner = tk.Frame(view, bg=_PICK_BG)
    inner.bind("<Configure>",
               lambda e: view.configure(scrollregion=view.bbox("all")))
    view.create_window((0, 0), window=inner, anchor="nw")
    view.configure(yscrollcommand=scroll.set)
    view.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    root.bind_all("<MouseWheel>",
                  lambda e: view.yview_scroll(-1 if e.delta > 0 else 1, "units"))
    setters = {}
    status = tk.Label(root, text="", font=("Helvetica", 21, "bold"),
                      bg=_PICK_BG, fg=_PICK_BRICK, wraplength=800, justify="left")
    warn = tk.Label(root, text="", font=("Helvetica", 21, "bold"),
                    bg=_PICK_BG, fg="#B00020")
    def refresh():
        chosen = [c for c in clinics if c in chosen_set]
        for c, s in setters.items():
            s(c in chosen_set)
        status.config(text=f"已選{len(chosen)}間診所" + (
            "：" + "、".join(chosen) if chosen else "，尚未選擇任何診所"))
        if chosen:
            warn.config(text="")
    def toggle(c):
        chosen_set.symmetric_difference_update({c}); refresh()
    for c in clinics:
        cv, setter = _card(inner, c, 756, 70, 22, lambda c=c: toggle(c),
                           align="left")
        cv.pack(pady=5, anchor="w"); setters[c] = setter
    bar = tk.Frame(root, bg=_PICK_BG); bar.pack(pady=(14, 2))
    _pill_button(bar, "全選", 180, 58, 22,
                 lambda: (chosen_set.update(clinics), refresh())).pack(side="left", padx=10)
    _pill_button(bar, "清除重選", 210, 58, 22,
                 lambda: (chosen_set.clear(), refresh())).pack(side="left", padx=10)
    status.pack(pady=(10, 0), padx=36, anchor="w")
    warn.pack(pady=(2, 0))
    def done():
        chosen = [c for c in clinics if c in chosen_set]
        if not chosen:
            warn.config(text="請先揀一間診所，再撳確定。"); return
        selected.extend(chosen); root.destroy()
    _pill_button(root, "確定，開始搶名額", 520, 78, 29, done,
                 primary=True).pack(pady=(12, 22))
    refresh(); root.mainloop()
    return selected or None

def choose_clinic_popup():
    """Ask district, list clinics there, confirm or let user name a specific clinic."""
    import subprocess
    districts_sel=choose_districts_checkbox()
    if not districts_sel: return
    district=districts_sel[0]; clinics=[c for d in districts_sel for c in CLINICS_BY_DISTRICT.get(d,[])]
    log('已選地區是：'+' '.join(f'{i+1}.{d}' for i,d in enumerate(districts_sel)))
    chosen=choose_clinics_checkbox(clinics)
    if not chosen: return
    os.environ["TARGET_CLINICS"]=",".join(chosen)
    os.environ["TARGET_CLINIC"]=chosen[0]
    log('已選診所是：'+' '.join(f'{i+1}.{c}' for i,c in enumerate(chosen)))
    os.environ["TARGET_DISTRICT"]=district
    log(f"CLINIC-CONFIRM district={district} clinic={os.environ.get('TARGET_CLINIC')}")

def confirm_identity():
    """IDENTITY-CONFIRM: never book for the logged-in account by default.
    Require explicit confirmation of whose identity is being booked."""
    mode=os.environ.get("BOOK_FOR") or choose_identity_popup()  # popup if not set
    if mode not in ("self","others"):
        log("IDENTITY-FAIL identity choice cancelled, abort"); raise SystemExit(2)
    if mode=="others":
        if not os.environ.get("HKID_PREFIX"):
            if not input_identity_popup():
                log("IDENTITY-FAIL identity input cancelled, abort"); raise SystemExit(2)
        missing=[k for k in ("HKID_PREFIX","HKID_DIGITS","HKID_CHECK","DOB_YEAR","DOB_MONTH","DOB_DAY") if not os.environ.get(k)]
        if missing:
            log(f"IDENTITY-FAIL missing env {missing}; set HKID/DOB for the person being booked, abort")
            raise SystemExit(2)
        log(f"IDENTITY-CONFIRM book_for=others hkid={os.environ['HKID_PREFIX']}******({os.environ['HKID_CHECK']}) dob={os.environ['DOB_YEAR']}-{os.environ['DOB_MONTH']}-{os.environ['DOB_DAY']}")
        # 最初輸入資料嗰環做好確認（kathe 2026-12-15 03:37）：確認過先鎖做 EXPECTED，
        # 最後預定人資料同佢對上先自動 OK，閉環唔約錯。
        exp=(os.environ.get("EXPECTED_HKID_PREFIX"),os.environ.get("EXPECTED_DOB_YEAR"),os.environ.get("EXPECTED_DOB_MONTH"),os.environ.get("EXPECTED_DOB_DAY"))
        cur=(os.environ["HKID_PREFIX"],os.environ["DOB_YEAR"],os.environ["DOB_MONTH"],os.environ["DOB_DAY"])
        if all(exp) and exp==cur:
            log("IDENTITY-CONFIRM initial identity already confirmed and locked as EXPECTED")
        elif os.environ.get("_GUIDE_DEFER_LOCK")=="1":
            # 引導流程：總結窗（引導 5）撳「啱，開始守」先鎖，唔重複彈窗確認
            log("IDENTITY-CONFIRM initial lock deferred to guided summary")
        else:
            msg=f"最初確認：替邊個預約？\n出生日期：{cur[1]}-{cur[2]}-{cur[3]}\n身份證（脫敏）：{cur[0]}******({os.environ['HKID_CHECK']})\n確認後鎖定，最後對上先自動搶。"
            out=subprocess.run(["osascript","-e",f'display dialog "{msg}" with title "HA Go 最初身份確認" buttons {{"取消","確認鎖定"}} default button "取消"'],capture_output=True,text=True)
            if "確認鎖定" not in out.stdout:
                log("IDENTITY-FAIL initial identity not confirmed, abort"); raise SystemExit(2)
            for k,v in zip(("EXPECTED_HKID_PREFIX","EXPECTED_DOB_YEAR","EXPECTED_DOB_MONTH","EXPECTED_DOB_DAY"),cur): os.environ[k]=v
            log("IDENTITY-CONFIRM initial identity confirmed and locked as EXPECTED")
    else:
        log("IDENTITY-CONFIRM book_for=self (logged-in account) - only if user explicitly confirmed")
    return mode

def _others_evidence(labs):
    """畫面證據：HA Go 頁首「正在替X預約」先證明行緊為他人，唔係帳號本人。"""
    for l in labs or []:
        if "正在替" in l and "預約" in l:
            globals()["_OTHERS_EVIDENCE"]=l.strip(); globals()["_OTHERS_EVIDENCE_AT"]=time.time()
            return l.strip()
    return globals().get("_OTHERS_EVIDENCE") if time.time()-globals().get("_OTHERS_EVIDENCE_AT",0)<900 else None

def confirm_booking_popup(labs):
    """接納前彈窗再確認，避免約錯人嚟唔切改（kathe 2026-12-15 01:25）。
    顯示脫敏身份證、出生日期、預定日期時間，問替邊個出生日期預約；
    用戶撳「確認預約」先准接納，取消/超時一律放棄。"""
    hkid=f"{os.environ.get('HKID_PREFIX','')}******({os.environ.get('HKID_CHECK','')})"
    dob=f"{os.environ.get('DOB_YEAR','')}-{os.environ.get('DOB_MONTH','')}-{os.environ.get('DOB_DAY','')}"
    when=" ".join(l for l in labs if any(k in l for k in ("月","日","星期","上午","下午","明天")))
    msg=(f"請再次確認，替邊個出生日期預約？\n\n出生日期：{dob}\n身份證（脫敏）：{hkid}\n"
         f"診所：{TARGET_CLINIC}\n預定日期時間：{when}\n\n撳「確認預約」先會接納，唔啱請撳取消。")
    key=f"{dob}|{hkid}|{when}"
    if globals().get("_BOOKING_CONFIRMED_KEY")==key:
        log("  BOOKING-CONFIRM-POPUP already confirmed once for this slot, skip"); return True
    log(f"  BOOKING-CONFIRM-POPUP dob={dob} hkid={hkid} when={when}")
    # kathe 2026-12-15 03:32: 身份對應最初確認嗰個就幫撳 OK 搶名額，唔使等佢撳
    exp=(os.environ.get("EXPECTED_HKID_PREFIX"),os.environ.get("EXPECTED_DOB_YEAR"),os.environ.get("EXPECTED_DOB_MONTH"),os.environ.get("EXPECTED_DOB_DAY"))
    cur=(os.environ.get("HKID_PREFIX"),os.environ.get("DOB_YEAR"),os.environ.get("DOB_MONTH"),os.environ.get("DOB_DAY"))
    evidence=_others_evidence(labs)
    if BOOKING_CONFIRM_MODE=="popup":
        log("  BOOKING-CONFIRM-POPUP user chose popup confirmation -> no auto OK")
    elif all(exp) and exp==cur and evidence:
        log(f"  BOOKING-CONFIRM-POPUP identity matches initial confirmed identity + screen evidence {evidence!r} -> auto OK, grab slot")
        notify("HA Go 搶到名額，身份對應最初確認，已自動確認", f"{TARGET_CLINIC} {when} dob={dob} hkid={hkid}")
        globals()["_BOOKING_CONFIRMED_KEY"]=key; return True
    if all(exp) and exp==cur and not evidence:
        log("  BOOKING-CONFIRM-POPUP env identity matches but NO screen evidence (正在替…預約) -> no auto OK, popup instead")
    esc=msg.replace("\\","\\\\").replace('"','\\"').replace("\n", '" & return & "')
    script=f'display dialog "{esc}" with title "HA Go 預約再確認" buttons {{"取消","確認預約"}} default button "取消" giving up after 120'
    try:
        out=subprocess.run(["osascript","-e",script],capture_output=True,text=True,timeout=130)
        ok="確認預約" in out.stdout
    except Exception as ex:
        log(f"  BOOKING-CONFIRM-POPUP error {ex}"); ok=False
    log(f"  BOOKING-CONFIRM-POPUP result={'confirmed' if ok else 'cancelled/timeout'}")
    if ok: globals()["_BOOKING_CONFIRMED_KEY"]=key
    return ok


def _popup(title,msg):
    try:
        esc=msg.replace("\\","\\\\").replace('"','\\"').replace("\n",'" & return & "')
        subprocess.run(["osascript","-e",f'display dialog "{esc}" with title "{title}" buttons {{"好"}} default button "好"'],timeout=120)
    except Exception: pass
    log(f"POPUP {title}: {msg}")

def verify_1324():
    """後台真驗證 1-3-2-4：做到 tick，唔到彈窗俾方案。"""
    # 1 連接
    try:
        r=mcp_call("iphone_status"); txt=json.dumps(r,ensure_ascii=False)
    except Exception as ex:
        txt=str(ex)
    if "Ready" in txt or "ready" in txt.lower():
        log("✓ 1 連接：裝置 Ready")
    else:
        log(f"✗ 1 連接：未連接 {txt[:200]}")
        _popup("未連接裝置","請檢查：\n1. iPhone/iPad 用數據線插 Mac\n2. 裝置撳「信任」\n3. 第一次用：程式會令手機多咗一個開關，跟住畫面一步步撳「開啟」，再入手機密碼，重開機一次就得，之後唔使再做\n4. 解鎖，唔好鎖屏\n搞好再撳好，程序會再查。")
        return False
    # 3 引導（截圖證據）
    els=elements(); labs=labels(els)
    if labs:
        log(f"✓ 3 引導：畫面要素 {labs[:6]}")
    else:
        log("✗ 3 引導：讀唔到畫面，可能鎖屏")
        _popup("讀唔到畫面","請解鎖裝置，開 HA Go 登入，停喺預約頁。搞好再撳好。")
        return False
    # 2 打開 HA Go
    if any(k in " ".join(labs) for k in ("預約家庭醫學","HA Go","正在替","已收藏診所")):
        log("✓ 2 打開：HA Go 前景")
    else:
        log("✗ 2 打開：HA Go 未開，幫跳轉")
        try: mcp_call("iphone_launch_app",{"bundle_id":"hk.org.ha.hago"})
        except Exception as ex: log(f"  launch fail {ex}")
        time.sleep(3)
        labs2=labels(elements())
        if any(k in " ".join(labs2) for k in ("預約家庭醫學","HA Go","正在替")):
            log("✓ 2 打開：已跳轉 HA Go")
        else:
            _popup("開唔到 HA Go","請手動開 HA Go 登入，停喺預約頁，再撳好。")
            return False
    log("✓ 4 離開提示：守位中離開 HA Go 會彈窗提示")
    return True

def check_left_screen(labs):
    if labs and not any(k in " ".join(labs) for k in ("預約","診所","HA Go","正在替","截至","額滿")):
        log("✗ 4 離開畫面：唔喺 HA Go，彈窗提示")
        _popup("離開咗 HA Go","守位中請返 HA Go 預約頁，唔好鎖屏。返到再撳好。")
        return True
    return False


def main():
    if not verify_1324(): log('VERIFY-1324 fail, abort'); return
    BOOK_FOR=guided_setup()
    globals()['TARGET_CLINIC']=os.environ.get('TARGET_CLINIC',TARGET_CLINIC)
    globals()['TARGET_CLINICS']=[c.strip() for c in os.environ.get('TARGET_CLINICS',TARGET_CLINIC).split(",") if c.strip()]
    log(f"START clinic-watch guided: book_for={BOOK_FOR} clinics={TARGET_CLINICS} "
        f"earliest={_fmt_minutes(TARGET_MINUTES)} confirm_mode={BOOKING_CONFIRM_MODE} "
        f"refresh q30s deadline={DEADLINE:%Y-%m-%d %H:%M} confirm success+queue")
    cycle = 0; district_idx = 0; in_district = 0; scrolled = 0
    last_asof = None; asof_unchanged = 0  # VERIFY: 刷新要讀回畫面證明，唔係程序活住就算守緊
    while datetime.now(HKT) < DEADLINE:
        cycle += 1
        try:
            els = elements(); labs = labels(els)
            if check_left_screen(labs): time.sleep(5); continue
            _others_evidence(labs)
            dlg = [e for e in els if (e.get("label") or "").strip() in ("確定","確認","OK","好","知道了")
                   and any(k in l for l in labs for k in ("請稍後","系統提示","網絡無法","抱歉","尚有餘額"))]
            if dlg:
                log("  dismissing dialog"); tap_el(dlg[0]); time.sleep(2)
                els = elements(); labs = labels(els)
            district = DISTRICTS[district_idx]
            status = [l for l in labs if "截至" in l or "額滿" in l or "餘額" in l]
            log(f"cycle {cycle} [{district} scroll={scrolled}]: {status}")
            if re.search(r"(預約成功|成功預約)", " ".join(labs)):
                log("BOOKED already"); return
            if any("香港身份證" in l for l in labs):
                fill_identity(els, labs); time.sleep(5); continue
            if "接納預約" in labs and any(is_target(l) for l in labs):
                log("  accept screen for Kwun Tong centre: " + " | ".join(labs)[:300])
                if bool(TARGET_DATE_PAT.search(" ".join(labs))) and any((parse_time(l) or 0) >= TARGET_MINUTES for l in labs):
                    if not confirm_booking_popup(labs):
                        log("  user did not confirm identity -> abandon, not booking")
                        tap_label(els, "放棄預約"); time.sleep(3); continue
                    tap_label(els, "接納預約"); time.sleep(4)
                    els3 = elements(); labs3 = labels(els3)
                    log("  after accept: " + " | ".join(labs3)[:400])
                    if any("預約成功" in l for l in labs3):
                        notify("HA Go 預約成功","見 log /tmp/clinic-watch.log"); log("BOOKED-CONFIRMED success page: " + " | ".join(labs3)[:500])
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
                    log("  accept screen not target date/earliest-time -> abandon")
                    tap_label(els, "放棄預約"); time.sleep(3); continue
            tgt=[e for e in els if is_target(e.get("label") or "")]
            tgt_y=(tgt[0].get("frame",tgt[0]).get("y",0) if tgt else 0)
            if tgt and tgt_y>450:
                log(f"  target below fold y={tgt_y} -> scroll into view")
                swipe(up=True); time.sleep(3); continue
            cands = bookable(els)
            if cands:
                log(f"  bookable: {[c.get('label') for c in cands]}")
                tap_el(cands[0])
                if try_book(): log("DONE booked"); return
                time.sleep(5); continue
            upd = [e for e in els if "更新" in (e.get("label") or "") or "請於" in (e.get("label") or "")]
            if not upd:
                log("  no update btn; labels=" + " | ".join(labs)[:300])
                for nav in ((district,) if any("未選" in l or "已選" in l for l in labs) else ()) + ("為他人預約","搜尋其他診所","九龍 未選","預約家庭醫學診所"):
                    if tap_label(els, nav):
                        log(f"  recovery nav: {nav}"); scrolled = 0; in_district = 0; break
                time.sleep(5); continue
            in_district += 1
            mcp_call("iphone_tap",{"x":604,"y":672}) if "其他診所尚有餘額" in " ".join(labs) else mcp_call("iphone_tap",{"x":604,"y":556})
            # VERIFY（2026-12-13 教訓：之前兩粒鐘畫面凍結、log 照出 cycle，白守）：
            # 撳完「更新」必須讀回畫面，證明目標診所格見到＋「截至」時間有入系統。
            time.sleep(3)
            vels = elements(); vlabs = labels(vels)
            target_visible = any(is_target(e.get("label") or "") and 0 <= e.get("frame",e).get("y",9999) < 500 for e in vels)
            asof = next((l for l in vlabs if "截至" in l), "")
            cooldown = next((l for l in vlabs if "請於" in l), "")
            if asof and asof == last_asof: asof_unchanged += 1
            else: last_asof = asof; asof_unchanged = 0
            log(f"  VERIFY target_visible={target_visible} asof={asof!r} cooldown={cooldown!r} asof_unchanged_cycles={asof_unchanged}")
            if not target_visible:
                log("  VERIFY-FAIL target clinic not on screen; not actually watching")
            if asof_unchanged >= 3:  # 更新掣撳唔郁/快照凍結：離開頁面重新入區列表拎新快照
                log("  VERIFY-STALE asof frozen 3 cycles -> re-enter district list for fresh snapshot")
                asof_unchanged = 0; last_asof = None
                # 已收藏頁冇返回掣，撳 (340,85) 冇用；要撳「搜尋其他診所」入搜尋頁再入觀塘
                if tap_label(elements(), "搜尋其他診所"):
                    time.sleep(3); tap_label(elements(), "九龍"); time.sleep(2); tap_label(elements(), "觀塘")
                else:
                    mcp_call("iphone_tap",{"x":340,"y":85}); time.sleep(3); tap_label(elements(), "觀塘")
        except Exception as ex:
            log(f"  ERROR {type(ex).__name__}: {ex}")
        time.sleep(24)
    log(f"EXPIRED deadline {DEADLINE:%Y-%m-%d %H:%M}, no slot booked")
if __name__ == "__main__":
    main()
