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
    page_title="票务监控指挥中心 V7 (Auto-Save)",
    page_icon="🏎️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ================= 2. 核心配置与数据管理 =================

CONFIG_FILE = "config.json"

# 🔥 核心升级：内置 F1 默认配置
DEFAULT_CONFIG = {
    "wx_token": "",
    "wx_uid": "",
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
    """加载配置（带默认值回滚）"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                data = json.load(f)
                # 确保读取的数据包含 tasks 字段，如果是旧版配置则补全
                if "tasks" not in data:
                    data["tasks"] = DEFAULT_CONFIG["tasks"]
                return data
        except:
            pass
    # 如果文件不存在或损坏，返回默认配置
    return DEFAULT_CONFIG

def save_global_config():
    """统一保存所有配置（Token + Tasks）"""
    config_data = {
        "wx_token": st.session_state.wx_token,
        "wx_uid": st.session_state.wx_uid,
        "tasks": st.session_state.tasks
    }
    with open(CONFIG_FILE, "w") as f:
        json.dump(config_data, f)

# ================= 3. 业务逻辑函数 =================

def send_wxpusher(token, uid, count, seat_name, task_name, buy_url):
    """发送微信通知（带调试反馈）"""
    if not token or not uid:
        st.error("❌ 发送失败：Token 或 UID 为空")
        return False
        
    content = f"""
    <h1>🚨 {task_name} 有票提醒</h1>
    <p style='color:red; font-size:18px;'><b>区域: {seat_name}</b></p>
    <p>当前余票: <span style='color:red; font-weight:bold; font-size:24px;'>{count}</span> 张</p>
    <p>监控时间: {datetime.datetime.now().strftime('%H:%M:%S')}</p>
    <br>
    <a href='{buy_url}'>👉 点击直达购票页面</a>
    """
    url = "https://wxpusher.zjiecode.com/api/send/message"
    data = {
        "appToken": token,
        "content": content,
        "contentType": 2, 
        "uids": [uid]
    }
    try:
        resp = requests.post(url, json=data, timeout=5)
        res_json = resp.json()
        
        # WxPusher 成功码是 1000
        if res_json.get('code') == 1000:
            return True, "发送成功"
        else:
            # 返回具体错误信息，例如“用户未关注应用”
            error_msg = res_json.get('msg', '未知错误')
            return False, f"API报错: {error_msg}"
    except Exception as e:
        return False, f"网络异常: {str(e)}"

def check_ticket(task):
    """单次查询逻辑"""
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

# ================= 4. 初始化 Session =================

# 首次加载配置
if 'config_loaded' not in st.session_state:
    config = load_config()
    st.session_state.wx_token = config.get("wx_token", "")
    st.session_state.wx_uid = config.get("wx_uid", "")
    st.session_state.tasks = config.get("tasks", [])
    st.session_state.config_loaded = True
    st.session_state.logs = []
    st.session_state.running = False

# ================= 5. 侧边栏：配置与控制 =================

with st.sidebar:
    st.title("🏎️ 监控配置中心")
    
    # --- WxPusher 设置 (自动保存) ---
    with st.expander("📡 消息推送设置", expanded=True):
        new_token = st.text_input("App Token", value=st.session_state.wx_token, type="password")
        new_uid = st.text_input("User UID", value=st.session_state.wx_uid, type="password")
        
        # 只要输入框内容改变，就尝试保存
        if new_token != st.session_state.wx_token or new_uid != st.session_state.wx_uid:
            st.session_state.wx_token = new_token
            st.session_state.wx_uid = new_uid
            save_global_config()
            st.toast("Token已自动保存")
            # --- 新增：测试按钮 ---
        st.markdown("---")
        if st.button("📨 发送测试消息"):
            if not st.session_state.wx_token or not st.session_state.wx_uid:
                st.error("请先填写并保存 Token 和 UID")
            else:
                success, msg = send_wxpusher(
                    st.session_state.wx_token, 
                    st.session_state.wx_uid, 
                    99, "测试区域", "功能测试", "https://www.baidu.com"
                )
                if success:
                    st.success("✅ 测试成功！请查看微信")
                    st.toast("微信消息已发送", icon="📨")
                else:
                    st.error(f"❌ 发送失败：{msg}")

    st.divider()
    
    # --- 任务管理 (自动保存) ---
    st.subheader("📋 任务队列")
    
    # 任务列表显示
    if st.session_state.tasks:
        for i, task in enumerate(st.session_state.tasks):
            with st.container():
                col1, col2 = st.columns([5, 1])
                col1.text(f"{i+1}. {task['name']}")
                if col2.button("🗑️", key=f"del_{i}"):
                    st.session_state.tasks.pop(i)
                    save_global_config() # 删除后立即保存
                    st.rerun()
    else:
        st.info("暂无任务，请添加")

    # 添加新任务
    with st.expander("➕ 新增监控任务"):
        with st.form("add_task_form"):
            new_name = st.text_input("任务名称")
            new_url = st.text_input("接口 URL")
            new_id = st.text_input("目标 ID (选填)")
            if st.form_submit_button("添加并保存"):
                if new_name and new_url:
                    st.session_state.tasks.append({
                        "id": str(random.randint(1000,9999)),
                        "name": new_name,
                        "url": new_url,
                        "target_id": new_id.strip()
                    })
                    save_global_config() # 添加后立即保存
                    st.success("任务已保存")
                    time.sleep(0.5)
                    st.rerun()

    st.divider()
    
    # --- 启动控制 ---
    refresh_rate = st.slider("刷新频率 (秒)", 2.0, 10.0, 3.0)
    col1, col2 = st.columns(2)
    start_btn = col1.button("🚀 启动", type="primary", use_container_width=True)
    stop_btn = col2.button("🛑 停止", type="secondary", use_container_width=True)

# ================= 6. 主监控界面 =================

st.title("🛸 F1 票务雷达 (Auto-Save版)")

# 状态控制
if start_btn:
    st.session_state.running = True
if stop_btn:
    st.session_state.running = False

status_placeholder = st.empty()
log_placeholder = st.empty()

if st.session_state.running:
    if not st.session_state.tasks:
        status_placeholder.error("⚠️ 任务队列为空！请添加或恢复默认配置。")
        st.session_state.running = False
    elif not st.session_state.wx_token or not st.session_state.wx_uid:
        status_placeholder.error("⚠️ 请先填写推送 Token 和 UID！")
        st.session_state.running = False
    else:
        status_placeholder.success("🟢 监控运行中... (任务配置已自动保存)")
        
        while st.session_state.running:
            for task in st.session_state.tasks:
                result = check_ticket(task)
                timestamp = datetime.datetime.now().strftime('%H:%M:%S')
                
                log_entry = {}
                if result['status'] == 'success':
                    if result['found']:
                        count = result['count']
                        if count > 0:
                            msg = f"🔥 {task['name']} 发现 {count} 张票！"
                            st.toast(msg, icon="🎉")
                            send_wxpusher(st.session_state.wx_token, st.session_state.wx_uid, count, result['name'], task['name'], "https://ztmen.jussyun.com/")
                            time.sleep(5)
                        
                        log_entry = {"时间": timestamp, "任务": task['name'], "状态": "🟢 有票" if count > 0 else "⚪️ 无票", "详情": f"余 {count}"}
                    else:
                        log_entry = {"时间": timestamp, "任务": task['name'], "状态": "⚪️ 无票", "详情": "暂无库存"}
                else:
                    log_entry = {"时间": timestamp, "任务": task['name'], "状态": "🔴 异常", "详情": f"Code {result.get('code')}"}
                
                st.session_state.logs.insert(0, log_entry)
                if len(st.session_state.logs) > 50:
                    st.session_state.logs.pop()
                
            with log_placeholder.container():
                st.dataframe(pd.DataFrame(st.session_state.logs), use_container_width=True, height=500)
            
            time.sleep(refresh_rate)

else:
    status_placeholder.info("⏸️ 系统待机中")
    # 如果是刚打开，且列表里有默认任务，提示用户可以直接开始
    if st.session_state.tasks:
        st.caption(f"✅ 已加载 {len(st.session_state.tasks)} 个预设任务 (包含F1默认配置)，点击启动即可。")
    with log_placeholder.container():
        if st.session_state.logs:
            st.dataframe(pd.DataFrame(st.session_state.logs), use_container_width=True)
