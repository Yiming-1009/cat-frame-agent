import os
import shutil
import streamlit as st
import database as db
from utils import (
    analyze_image, calc_phash, phash_distance, extract_frames,
    split_scene_to_beats, ai_select_beat_frames, pick_background,
    load_memory, add_memory, get_memory_text, route_user_message,
    MEM_LABELS,
)

UPLOAD_DIR = "uploads"
EXPORT_DIR = "exports"
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(EXPORT_DIR, exist_ok=True)
db.init_db()

st.set_page_config(page_title="家庭素材库 · 智能选帧", page_icon="🐱", layout="wide")
st.markdown("""<style>.stApp{background:#f5f8ff;}h1,h2,h3{color:#2b4c7e;}</style>""",
            unsafe_allow_html=True)

for k, v in {"uploader_key": 0, "beat_results": [], "bg_results": [],
             "beats": [], "beats_dirty": False, "chat_log": [],
             "mem_toggle": {"cat": True, "home": True, "pref": True, "feedback": True},
             "last_import": None}.items():
    if k not in st.session_state:
        st.session_state[k] = v


def enabled_mem_text():
    en = [c for c, on in st.session_state.mem_toggle.items() if on]
    return get_memory_text(en)


def current_paths():
    return [a[1] for a in db.get_all_assets() if os.path.exists(a[1])]


# ================= 侧边栏 =================
with st.sidebar:
    st.header("🧠 记忆开关")
    st.caption("勾上的记忆才会用于这次选帧。换场景时可关掉🏠家环境。")
    mem = load_memory()
    for c in ["cat", "home", "pref", "feedback"]:
        st.session_state.mem_toggle[c] = st.checkbox(
            f"{MEM_LABELS[c]}({len(mem[c])}条)",
            value=st.session_state.mem_toggle[c], key=f"tg_{c}")
    with st.expander("查看/管理已存记忆"):
        for c in ["cat", "home", "pref", "feedback"]:
            st.markdown(f"**{MEM_LABELS[c]}**")
            if mem[c]:
                for item in mem[c]:
                    st.write("・" + item)
            else:
                st.caption("(空)")
    st.divider()
    st.header("🗂 素材库")
    st.metric("当前素材数", f"{len(current_paths())} 张")
    if st.button("🗑️ 清空整个素材库"):
        n = db.clear_all_assets()
        st.session_state.last_import = None
        st.success(f"已清空 {n} 条记录")
    if st.button("🧹 只清理失效记录"):
        n = db.remove_missing_assets()
        st.success(f"清理了 {n} 条失效记录")

# ================= 主页面 =================
st.title("🐱 家庭素材库 · 智能选帧")

st.subheader("1️⃣ 描述你想拍的场景")
scene_text = st.text_input("用一句话描述",
                           placeholder="例:小猫在我工作时钻到凳子底下玩绳子,打扰我")

st.subheader("2️⃣ 上传照片或视频")
interval = st.slider("视频抽帧间隔(秒),抓动作建议调到 0.5", 0.3, 3.0, 1.0, 0.1)
files = st.file_uploader("拖入图片/视频", accept_multiple_files=True,
                         key=f"up_{st.session_state.uploader_key}")


def import_one(path):
    r = analyze_image(path)
    if not r:
        return False
    ph = calc_phash(path)
    for old in db.get_all_phashes():
        if phash_distance(ph, old) <= 5:
            return False
    db.add_asset(path, r["total"], ph)
    return True


if files and st.button("📥 导入并分析"):
    added, skipped, new_paths = 0, 0, []
    prog = st.progress(0.0, text="正在导入…")
    for i, f in enumerate(files):
        save_path = os.path.join(UPLOAD_DIR, f.name)
        with open(save_path, "wb") as out:
            out.write(f.getbuffer())
        ext = os.path.splitext(f.name)[1].lower()
        if ext in (".mp4", ".mov", ".avi", ".mkv"):
            for fr in extract_frames(save_path, interval, UPLOAD_DIR):
                if import_one(fr):
                    added += 1
                    new_paths.append(fr)
                else:
                    skipped += 1
        else:
            if import_one(save_path):
                added += 1
                new_paths.append(save_path)
            else:
                skipped += 1
        prog.progress((i + 1) / len(files), text=f"已处理 {i+1}/{len(files)} 个文件")
    prog.empty()
    st.session_state.last_import = {"added": added, "skipped": skipped,
                                    "preview": new_paths[:12]}
    st.session_state.uploader_key += 1
    st.rerun()

if st.session_state.last_import:
    li = st.session_state.last_import
    st.success(f"✅ 上次导入成功:新增 **{li['added']}** 张,"
               f"跳过(重复/无效){li['skipped']} 张。素材库现共 {len(current_paths())} 张。")
    if li["preview"]:
        st.caption("新导入的部分预览:")
        cols = st.columns(6)
        for k, p in enumerate(li["preview"]):
            if os.path.exists(p):
                with cols[k % 6]:
                    st.image(p, use_container_width=True)

# --- 3 选帧 ---
st.subheader("3️⃣ AI 拆分镜 + 选起始/结束帧")
st.caption("确认素材导入好了再点(会调用 AI,稍花时间)")
if st.button("🎬 开始智能选帧"):
    if not scene_text:
        st.warning("请先在第 1 步描述场景")
    elif not current_paths():
        st.warning("素材库是空的,先上传素材")
    else:
        with st.spinner("正在拆分镜、选帧、生成建议…"):
            st.session_state.beats = split_scene_to_beats(scene_text)
            st.session_state.beat_results = ai_select_beat_frames(
                current_paths(), st.session_state.beats,
                scene_text=scene_text, extra_memory=enabled_mem_text())
            st.session_state.bg_results = pick_background(current_paths())
        st.session_state.beats_dirty = False
        st.success(f"完成!共 {len(st.session_state.beats)} 个分镜")

# --- 分镜结构被聊天改过 → 提示重选 ---
if st.session_state.beats_dirty:
    st.info("📝 分镜方案已按你的话调整。当前分镜:" +
            " / ".join(f"{i+1}.{b}" for i, b in enumerate(st.session_state.beats)))
    if st.button("🔄 按新分镜重新选帧"):
        with st.spinner("重新选帧中…"):
            st.session_state.beat_results = ai_select_beat_frames(
                current_paths(), st.session_state.beats,
                scene_text=scene_text, extra_memory=enabled_mem_text())
        st.session_state.beats_dirty = False
        st.success("已按新分镜重选完成")


def show_frame(r, box_key):
    if not r:
        st.caption("没找到合适的帧,建议补拍")
        return
    st.image(r["path"], use_container_width=True)
    q = r["qwen"]
    st.caption(f"{q['verdict']} · 综合{r['score']} · 清晰{r['sharp']} {r['warn']}")
    if q["reason"]:
        st.caption("💬 " + q["reason"])
    st.checkbox("选它导出", key=box_key)


for i, br in enumerate(st.session_state.beat_results):
    st.markdown(f"**分镜 {i+1}:{br['beat']}**")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("▶️ 起始帧")
        show_frame(br["start"], f"sel_start_{i}")
    with c2:
        st.markdown("⏹️ 结束帧")
        show_frame(br["end"], f"sel_end_{i}")
    with st.expander("💡 这个分镜的详细拍摄建议"):
        st.write(br["advice"])
    if br["best_score"] < 60:
        st.warning("这个分镜现有素材都不太理想,建议按上面的建议补拍")
    st.divider()

if st.session_state.bg_results:
    st.subheader("🏠 可做 AI 视频背景的房间空镜")
    cols = st.columns(len(st.session_state.bg_results))
    for j, bg in enumerate(st.session_state.bg_results):
        with cols[j]:
            st.image(bg["path"], use_container_width=True)
            st.caption(f"评分{bg['score']} · 清晰{bg['sharp']}")
            st.checkbox("选它导出", key=f"sel_bg_{j}")

# --- 4 导出 ---
st.subheader("4️⃣ 导出选中的帧")
if st.button("📤 导出到 exports 文件夹"):
    picked = []
    for i, br in enumerate(st.session_state.beat_results):
        if st.session_state.get(f"sel_start_{i}") and br["start"]:
            picked.append(br["start"]["path"])
        if st.session_state.get(f"sel_end_{i}") and br["end"]:
            picked.append(br["end"]["path"])
    for j, bg in enumerate(st.session_state.bg_results):
        if st.session_state.get(f"sel_bg_{j}"):
            picked.append(bg["path"])
    if not picked:
        st.warning("还没勾选任何帧")
    else:
        for p in picked:
            shutil.copy2(p, os.path.join(EXPORT_DIR, os.path.basename(p)))
        st.success(f"已导出 {len(picked)} 张到 exports/ 文件夹")

# ================= 底部聊天框(意图识别 + 改分镜 + 建议 + 记忆)=================
st.divider()
st.subheader("💬 跟它聊(可以说含糊的话)")
st.caption('例:"第4个拍不到删了吧" / "镜头太多了" / "第1个太糊换一张" / "素材不够你看着办" / "记住猫是橘白色"')

for role, msg in st.session_state.chat_log:
    with st.chat_message(role):
        st.write(msg)

user_msg = st.chat_input("跟它说点什么…")
if user_msg:
    st.session_state.chat_log.append(("user", user_msg))
    r = route_user_message(user_msg, st.session_state.beats, scene_text)
    act = r["action"]

    if act == "save":
        add_memory(r["category"], r["content"])
        reply = f"已记住,归到 {MEM_LABELS.get(r['category'],'偏好')}:{r['content']}"
    elif act == "toggle_off":
        st.session_state.mem_toggle[r["category"]] = False
        reply = f"这次先不用 {MEM_LABELS.get(r['category'],'')} 记忆了"
    elif act == "toggle_on":
        st.session_state.mem_toggle[r["category"]] = True
        reply = f"已重新启用 {MEM_LABELS.get(r['category'],'')} 记忆"
    elif act == "edit_beats":
        if r["new_beats"]:
            st.session_state.beats = r["new_beats"]
            st.session_state.beats_dirty = True
            reply = r["reply"] + "(上方点『按新分镜重新选帧』生效)"
        else:
            reply = "我没听清要怎么改分镜,能说得具体点吗?"
    elif act == "refine_beat":
        idx = int(r["beat_index"]) - 1
        if 0 <= idx < len(st.session_state.beat_results):
            br = st.session_state.beat_results[idx]
            excl = [x["path"] for x in (br["start"], br["end"]) if x]
            with st.spinner(f"重新处理分镜 {idx+1}…"):
                new = ai_select_beat_frames(
                    current_paths(), [br["beat"]], scene_text=scene_text,
                    extra_memory=enabled_mem_text(), exclude=excl)[0]
            st.session_state.beat_results[idx] = new
            reply = f"分镜 {idx+1} 已换新的帧和建议,上方看看~"
        else:
            reply = "你说的是第几个分镜?我没对上号。"
    elif act == "advise":
        reply = r["reply"]
    else:  # clarify / chat
        reply = r["reply"]

    st.session_state.chat_log.append(("assistant", reply))
    st.rerun()