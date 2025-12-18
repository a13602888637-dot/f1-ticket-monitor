import streamlit as st
import requests
import time
import random
import datetime
import pandas as pd
import json
import os

# ================= 1. 页面配置 =================
st.set_page_config(
    page_title="F1 监控 (微信原生版)",
    page_icon="🏎️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ================= 2. 核心配置 =================

CONFIG_FILE = "config.json"

# 默认配置
DEFAULT_CONFIG = {
    "wx_appid": "wx40bca91a4c5fde5a",
    "wx_secret": "54c2332e7bf40470193e729d9188c59",
    "wx_template_id": "_Ab9lUpLP8uz5sWTHtbLtXZCRo1Fyc5yCKx-MPbT2Q",
    "wx_openids": "ofzOS2PpGnKk2eCoTW2FxdZagWTU", "ofzOS2JzRAwLRNmmofopZUHAOsU8"# 多个ID用逗号分隔
    "tasks": [
        {
            "id": "default_f1_k_sat",
            "name": "F1周六 K区 (默认)",
            "url": "https://ztmen.jussyun.com/cyy_gatewayapi/show/pub/v3/show/693152ad04da960001255d56/show_session/693152ae04da960001255d91/seat_plans_dynamic_data?src=WEB&channelId=&terminalSrc=WEB&lang=en",
            "target_id": "693152ae04da960001255d9d"
        }
    ]
}

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                data = json.load(f)
                if "tasks" not in data: data["tasks"] = DEFAULT_CONFIG["tasks"]
                return data
        except: pass
    return DEFAULT_CONFIG

def save_global_config():
    config_data = {
        "wx_appid": st.session_state.wx_appid,
        "wx_secret": st.session_state.wx_secret,
        "wx_template_id": st.session_state.wx_template_id,
        "wx_openids": st.session_state.wx_openids,
        "tasks": st.session_state.tasks
    }
    with open(CONFIG_FILE, "w") as f:
        json.dump(config_data, f)

# ================= 3. 微信模板消息逻辑 (Native WeChat) =================

def get_access_token(appid, secret):
    """获取微信 Access Token"""
    url = f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}"
    try:
        resp = requests.get(url, timeout=5)
        data = resp.json()
        if "access_token" in data:
            return data["access_token"]
        else:
            return None
    except:
        return None

def send_template_msg(appid, secret, template_id, openids_str, count, seat_name, task_name, buy_url):
    """发送模版消息给所有用户"""
    if not appid or not secret or not template_id or not openids_str:
        return False, "配置缺失"

    token = get_access_token(appid, secret)
    if not token:
        return False, "无法获取 Token，请检查 AppID 和 Secret"

    # 处理多个用户
    openid_list = [oid.strip() for oid in openids_str.replace("，", ",").split(",") if oid.strip()]
    
    if not openid_list:
        return False, "用户 OpenID 列表为空"

    success_count = 0
    fail_msg = ""
    
    url = f"https://api.weixin.qq.com/cgi-bin/message/template/send?access_token={token}"
    current_time = datetime.datetime.now().strftime('%H:%M:%S')

    # 构造数据 payload (对应你在后台申请的模板变量)
    data_payload = {
        "thing1": {"value": task_name[:20]}, # 限制字数
        "number2": {"value": str(count)},
        "thing3": {"value": seat_name[:20]},
        "time4": {"value": current_time}
    }

    for openid in openid_list:
        body = {
            "touser": openid,
            "template_id": template_id,
            "url": buy_url, # 点击跳转链接
            "data": data_payload
        }
        try:
            resp = requests.post(url, json=body, timeout=5)
            res = resp.json()
            if res.get("errcode") == 0:
                success_count += 1
            else:
                fail_msg = res.get("errmsg")
        except Exception as e:
            fail_msg = str(e)

    if success_count > 0:
        return True, f"成功发送给 {success_count} 人"
    else:
        return False, f"发送失败: {fail_msg}"

def check_ticket(task):
    """查询逻辑"""
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": "https://ztmen.jussyun.com/"
        }
        resp = requests.get(task['url'], headers=headers, timeout=5)
        if resp.status_code == 200:
            data = resp.json()
            seat_plans = data.get("data", {}).get("seatPlans", [])
            
            if not task['target_id']:
                total_count = 0
                names = []
                for plan in seat_plans:
                    c = plan.get("canBuyCount", 0)
                    if c > 0:
                        total_count += c
                        names.append(plan.get("seatPlanName"))
                if total_count > 0:
                    return {"status": "success", "found": True, "name": ",".join(names), "count": total_count}
                return {"status": "success", "found": False, "msg": "暂无余票"}

            for plan in seat_plans:
                if plan.get("seatPlanId") == task['target_id']:
                    return {
                        "status": "success",
                        "found": True,
                        "name": plan.get("seatPlanName", "未知区域"),
                        "count": plan.get("canBuyCount", 0)
                    }
            return {"status": "success", "found": False, "msg": "ID未匹配"}
        return {"status": "error", "code": resp.status_code}
    except Exception as e:
        return {"status": "exception", "msg": str(e)[:20]}

# ================= 4. 初始化 =================

if 'config_loaded' not in st.session_state:
    config = load_config()
    st.session_state.wx_appid = config.get("wx_appid", "")
    st.session_state.wx_secret = config.get("wx_secret", "")
    st.session_state.wx_template_id = config.get("wx_template_id", "")
    st.session_state.wx_openids = config.get("wx_openids", "")
    st.session_state.tasks = config.get("tasks", [])
    st.session_state.config_loaded = True
    st.session_state.logs = []
    st.session_state.running = False

# ================= 5. 侧边栏 =================

with st.sidebar:
    st.title("🏎️ 监控配置")
    
    # --- 微信原生配置 ---
    with st.expander("🟢 微信测试号配置 (推荐)", expanded=True):
        st.caption("请填入 mp.weixin.qq.com 测试号页面的信息")
        new_appid = st.text_input("appID", value=st.session_state.wx_appid, type="password")
        new_secret = st.text_input("appsecret", value=st.session_state.wx_secret, type="password")
        new_temp_id = st.text_input("模板ID (Template ID)", value=st.session_state.wx_template_id)
        new_openids = st.text_area("接收人OpenID (多个用逗号隔开)", value=st.session_state.wx_openids, height=70, help="扫测试号二维码后，在右侧用户列表里复制")
        
        if st.button("💾 保存配置"):
            st.session_state.wx_appid = new_appid
            st.session_state.wx_secret = new_secret
            st.session_state.wx_template_id = new_temp_id
            st.session_state.wx_openids = new_openids
            save_global_config()
            st.success("已保存")

        st.markdown("---")
        if st.button("📨 发送测试消息"):
            if not st.session_state.wx_appid:
                st.error("请先保存配置")
            else:
                ok, msg = send_template_msg(
                    st.session_state.wx_appid,
                    st.session_state.wx_secret,
                    st.session_state.wx_template_id,
                    st.session_state.wx_openids,
                    99, "K区-测试", "连通性测试", "https://ztmen.jussyun.com/"
                )
                if ok:
                    st.toast("发送成功！", icon="✅")
                    st.success(f"✅ {msg}")
                else:
                    st.error(f"❌ 失败: {msg}")

    st.divider()
    
    # --- 任务管理 ---
    st.subheader(f"📋 任务队列 ({len(st.session_state.tasks)})")
    if st.session_state.tasks:
        for i, task in enumerate(st.session_state.tasks):
            col1, col2 = st.columns([5, 1])
            col1.text(f"{task['name']}")
            if col2.button("🗑️", key=f"del_{i}"):
                st.session_state.tasks.pop(i)
                save_global_config()
                st.rerun()
    else:
        st.info("暂无任务")

    with st.expander("➕ 新增任务"):
        with st.form("add_task"):
            name = st.text_input("任务名称")
            url = st.text_input("接口URL")
            tid = st.text_input("目标ID (选填)")
            if st.form_submit_button("添加"):
                if name and url:
                    st.session_state.tasks.append({
                        "id": str(random.randint(1000,9999)),
                        "name": name, "url": url, "target_id": tid.strip()
                    })
                    save_global_config()
                    st.rerun()

    st.divider()
    col1, col2 = st.columns(2)
    start_btn = col1.button("🚀 启动", type="primary", use_container_width=True)
    stop_btn = col2.button("🛑 停止", type="secondary", use_container_width=True)

# ================= 6. 主逻辑 =================

st.title("🛸 F1 票务雷达 (微信原生版)")

if start_btn: st.session_state.running = True
if stop_btn: st.session_state.running = False

status_ph = st.empty()
log_ph = st.empty()

if st.session_state.running:
    if not st.session_state.tasks or not st.session_state.wx_appid:
        status_ph.error("⚠️ 请检查任务和微信配置")
        st.session_state.running = False
    else:
        status_ph.success("🟢 监控运行中...")
        while st.session_state.running:
            for task in st.session_state.tasks:
                result = check_ticket(task)
                timestamp = datetime.datetime.now().strftime('%H:%M:%S')
                log_entry = {}
                
                if result['status'] == 'success':
                    if result['found']:
                        count = result['count']
                        if count > 0:
                            msg = f"🔥 {task['name']} 发现 {count} 张！"
                            st.toast(msg, icon="🎉")
                            send_template_msg(
                                st.session_state.wx_appid,
                                st.session_state.wx_secret,
                                st.session_state.wx_template_id,
                                st.session_state.wx_openids,
                                count, result['name'], task['name'], "https://ztmen.jussyun.com/"
                            )
                            time.sleep(5)
                        log_entry = {"时间": timestamp, "任务": task['name'], "状态": "🟢 有票" if count>0 else "⚪️ 无票", "详情": f"余 {count}"}
                    else:
                        log_entry = {"时间": timestamp, "任务": task['name'], "状态": "⚪️ 无票", "详情": "暂无库存"}
                else:
                    log_entry = {"时间": timestamp, "任务": task['name'], "状态": "🔴 异常", "详情": f"Code {result.get('code')}"}
                
                st.session_state.logs.insert(0, log_entry)
                if len(st.session_state.logs) > 50: st.session_state.logs.pop()
            
            with log_ph.container():
                st.dataframe(pd.DataFrame(st.session_state.logs), use_container_width=True, height=500)
            time.sleep(3)
else:
    status_ph.info("⏸️ 系统待机中")
    if st.session_state.logs:
        with log_ph.container():
            st.dataframe(pd.DataFrame(st.session_state.logs), use_container_width=True)
