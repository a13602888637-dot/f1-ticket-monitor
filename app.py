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
    page_title="全能票务雷达 V10",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ================= 2. 核心配置与数据管理 =================

CONFIG_FILE = "config.json"

# 默认配置 (已升级结构)
DEFAULT_CONFIG = {
    "wx_appid": "",
    "wx_secret": "",
    "wx_template_id": "",
    "wx_openids": "",
    "tasks": [
        {
            "id": "default_f1_k_sat",
            "name": "F1周六 K区 (示例)",
            "url": "https://ztmen.jussyun.com/cyy_gatewayapi/show/pub/v3/show/693152ad04da960001255d56/show_session/693152ae04da960001255d91/seat_plans_dynamic_data?src=WEB&channelId=&terminalSrc=WEB&lang=en",
            "target_id": "693152ae04da960001255d9d",
            "buy_url": "https://ztmen.jussyun.com/", # 自定义跳转
            "enabled": True # 默认开启
        }
    ]
}

def load_config():
    """加载配置并自动修复旧数据结构"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                data = json.load(f)
                # 数据清洗：确保所有任务都有新字段
                if "tasks" in data:
                    for task in data["tasks"]:
                        if "enabled" not in task: task["enabled"] = True
                        if "buy_url" not in task: task["buy_url"] = "https://ztmen.jussyun.com/"
                else:
                    data["tasks"] = DEFAULT_CONFIG["tasks"]
                return data
        except: pass
    return DEFAULT_CONFIG

def save_global_config():
    """保存当前所有状态"""
    config_data = {
        "wx_appid": st.session_state.wx_appid,
        "wx_secret": st.session_state.wx_secret,
        "wx_template_id": st.session_state.wx_template_id,
        "wx_openids": st.session_state.wx_openids,
        "tasks": st.session_state.tasks
    }
    with open(CONFIG_FILE, "w") as f:
        json.dump(config_data, f)

# ================= 3. 微信通知逻辑 (支持动态跳转) =================

def get_access_token(appid, secret):
    url = f"https://api.weixin.qq.com/cgi-bin/token?grant_type=client_credential&appid={appid}&secret={secret}"
    try:
        resp = requests.get(url, timeout=5)
        data = resp.json()
        return data.get("access_token")
    except: return None

def send_template_msg(appid, secret, template_id, openids_str, count, seat_name, task_name, buy_url):
    """发送消息，支持动态跳转链接"""
    if not appid or not secret or not template_id or not openids_str:
        return False, "配置不完整"

    token = get_access_token(appid, secret)
    if not token: return False, "Token获取失败"

    # 兼容中英文逗号
    openid_list = [oid.strip() for oid in openids_str.replace("，", ",").split(",") if oid.strip()]
    if not openid_list: return False, "接收人列表为空"

    success_count = 0
    fail_msg = ""
    
    url = f"https://api.weixin.qq.com/cgi-bin/message/template/send?access_token={token}"
    current_time = datetime.datetime.now().strftime('%H:%M:%S')

    data_payload = {
        "thing1": {"value": task_name[:20]},
        "number2": {"value": str(count)},
        "thing3": {"value": seat_name[:20]},
        "time4": {"value": current_time}
    }

    for openid in openid_list:
        body = {
            "touser": openid,
            "template_id": template_id,
            "url": buy_url, # 🔥 这里使用了任务专属的跳转链接
            "data": data_payload
        }
        try:
            resp = requests.post(url, json=body, timeout=5)
            res = resp.json()
            if res.get("errcode") == 0: success_count += 1
            else: fail_msg = res.get("errmsg")
        except Exception as e: fail_msg = str(e)

    if success_count > 0: return True, f"已推给 {success_count} 人"
    else: return False, f"发送失败: {fail_msg}"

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
            
            # 如果没填 Target ID，则监控所有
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

            # 精确匹配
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

# ================= 4. 初始化状态 =================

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

# ================= 5. 侧边栏：任务管理中心 =================

with st.sidebar:
    st.title("📡 控制台")
    
    # --- 微信配置 ---
    with st.expander("⚙️ 微信通知设置", expanded=False):
        new_appid = st.text_input("appID", value=st.session_state.wx_appid, type="password")
        new_secret = st.text_input("appsecret", value=st.session_state.wx_secret, type="password")
        new_temp_id = st.text_input("模板ID", value=st.session_state.wx_template_id)
        new_openids = st.text_area("OpenIDs (逗号分隔)", value=st.session_state.wx_openids, height=60)
        
        if st.button("💾 更新微信配置"):
            st.session_state.wx_appid = new_appid
            st.session_state.wx_secret = new_secret
            st.session_state.wx_template_id = new_temp_id
            st.session_state.wx_openids = new_openids
            save_global_config()
            st.success("配置已保存")

    st.divider()
    
    # --- 任务列表 (全新UI) ---
    st.subheader(f"📋 任务列表 ({len(st.session_state.tasks)})")
    
    if st.session_state.tasks:
        # 遍历显示所有任务
        for i, task in enumerate(st.session_state.tasks):
            with st.container():
                c1, c2, c3 = st.columns([1, 4, 1])
                
                # 1. 启用开关
                is_checked = c1.checkbox("", value=task.get('enabled', True), key=f"chk_{i}", help="勾选以启用监控")
                
                # 状态变更立即保存
                if is_checked != task.get('enabled', True):
                    st.session_state.tasks[i]['enabled'] = is_checked
                    save_global_config()
                    st.rerun()

                # 2. 任务名称 (加粗显示)
                status_icon = "🟢" if is_checked else "💤"
                c2.markdown(f"**{task['name']}**")
                
                # 3. 删除按钮
                if c3.button("🗑️", key=f"del_{i}"):
                    st.session_state.tasks.pop(i)
                    save_global_config()
                    st.rerun()
                
                # 任务详情 (折叠显示，显得干净)
                with st.expander(f"详情: {task['name']}", expanded=False):
                    st.caption(f"跳转链接: {task.get('buy_url', '默认')}")
                    st.caption(f"监控接口: {task['url'][:40]}...")
                    st.caption(f"TargetID: {task['target_id']}")
    else:
        st.info("👋 暂无任务，请在下方添加")

    st.markdown("---")

    # --- 添加新任务 (支持自定义跳转) ---
    with st.expander("➕ 添加新监控", expanded=True):
        with st.form("add_task_form"):
            name = st.text_input("任务名称 (如: 周杰伦演唱会)")
            url = st.text_input("监控接口 URL (抓包获取)")
            tid = st.text_input("目标 ID (选填)")
            # 🔥 新增：自定义跳转链接
            buy_url = st.text_input("购票跳转页 (点击通知跳哪里?)", value="https://ztmen.jussyun.com/")
            
            if st.form_submit_button("添加到列表"):
                if name and url:
                    st.session_state.tasks.append({
                        "id": str(random.randint(1000,9999)),
                        "name": name,
                        "url": url,
                        "target_id": tid.strip(),
                        "buy_url": buy_url, # 保存跳转链接
                        "enabled": True     # 默认开启
                    })
                    save_global_config()
                    st.success("已保存")
                    time.sleep(0.5)
                    st.rerun()

    st.divider()
    col1, col2 = st.columns(2)
    start_btn = col1.button("🚀 启动监控", type="primary", use_container_width=True)
    stop_btn = col2.button("🛑 停止运行", type="secondary", use_container_width=True)

# ================= 6. 主监控逻辑 =================

st.title("📡 全能票务雷达 (Pro)")

if start_btn: st.session_state.running = True
if stop_btn: st.session_state.running = False

status_ph = st.empty()
log_ph = st.empty()

if st.session_state.running:
    # 筛选出“已启用”的任务
    active_tasks = [t for t in st.session_state.tasks if t.get('enabled', True)]
    
    if not active_tasks:
        status_ph.warning("⚠️ 没有处于[启用]状态的任务！请在侧边栏勾选任务。")
        st.session_state.running = False
    elif not st.session_state.wx_appid:
        status_ph.error("⚠️ 微信配置缺失！")
        st.session_state.running = False
    else:
        status_ph.success(f"🟢 正在监控 {len(active_tasks)} 个任务...")
        
        while st.session_state.running:
            # 重新获取活跃任务（防止中途关闭）
            current_active = [t for t in st.session_state.tasks if t.get('enabled', True)]
            
            for task in current_active:
                result = check_ticket(task)
                timestamp = datetime.datetime.now().strftime('%H:%M:%S')
                log_entry = {}
                
                if result['status'] == 'success':
                    if result['found']:
                        count = result['count']
                        if count > 0:
                            msg = f"🔥 {task['name']} 发现 {count} 张！"
                            st.toast(msg, icon="🎉")
                            # 🔥 这里传入任务专属的 buy_url
                            send_template_msg(
                                st.session_state.wx_appid,
                                st.session_state.wx_secret,
                                st.session_state.wx_template_id,
                                st.session_state.wx_openids,
                                count, result['name'], task['name'], 
                                task.get('buy_url', 'https://www.baidu.com') 
                            )
                            time.sleep(5) # 稍微冷却防止重复轰炸
                        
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
