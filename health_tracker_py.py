import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from sqlalchemy import Column, Integer, Float, String, Date, DateTime, ForeignKey, func, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from datetime import datetime, timedelta
import requests
import json
import os

# --- Constants & Configuration ---
DB_URL = "sqlite:///health_py.db"
SPARK_API_KEY = "EegQOTYICiFuyJKXvtMP:AgqDhtrWntvFaRYSVYQk"
SPARK_URL = "https://spark-api-open.xf-yun.com/v1/chat/completions"

# --- Database Setup ---
Base = declarative_base()

class User(Base):
    __tablename__ = 'user'
    id = Column(Integer, primary_key=True)
    username = Column(String(80), unique=True, nullable=False)
    height = Column(Float)
    target_weight = Column(Float)
    created_at = Column(DateTime, default=datetime.utcnow)

class WeightLog(Base):
    __tablename__ = 'weight_log'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('user.id'), nullable=False)
    weight = Column(Float, nullable=False)
    log_date = Column(Date, default=datetime.utcnow().date)

class DietLog(Base):
    __tablename__ = 'diet_log'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('user.id'), nullable=False)
    food_name = Column(String(200), nullable=False)
    calories = Column(Float)
    protein = Column(Float)
    carbs = Column(Float)
    fat = Column(Float)
    log_date = Column(Date, default=datetime.utcnow().date)

class ExerciseLog(Base):
    __tablename__ = 'exercise_log'
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('user.id'), nullable=False)
    exercise_type = Column(String(200), nullable=False)
    duration_mins = Column(Integer)
    calories_burned = Column(Float)
    log_date = Column(Date, default=datetime.utcnow().date)

engine = create_engine(DB_URL)
Base.metadata.create_all(engine)
Session = sessionmaker(bind=engine)
session = Session()

# Ensure demo user exists
def init_db():
    user = session.query(User).filter_by(username='demo_user').first()
    if not user:
        user = User(username='demo_user', height=175.0, target_weight=70.0)
        session.add(user)
        session.commit()
    return user

user = init_db()

# --- AI Helper Functions ---
def call_spark(prompt):
    headers = {"Authorization": f"Bearer {SPARK_API_KEY}"}
    payload = {
        "model": "lite",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.5
    }
    try:
        response = requests.post(SPARK_URL, headers=headers, json=payload)
        response.raise_for_status()
        return response.json()['choices'][0]['message']['content']
    except Exception as e:
        st.error(f"AI 服务调用失败: {e}")
        return None

def parse_food_ai(text):
    prompt = f"""解析以下饮食内容并返回 JSON 格式数据。包含字段：food_name, calories (kcal), protein (g), carbs (g), fat (g)。
    如果包含多种食物，请合并计算。
    内容："{text}"
    仅返回 JSON，不要有其他解释文字。返回格式：
    {{ "food_name": "...", "calories": 0, "protein": 0, "carbs": 0, "fat": 0 }}
    """
    result = call_spark(prompt)
    if result:
        try:
            json_str = result.strip()
            if '```' in json_str:
                json_str = json_str.split('```')[1]
                if json_str.startswith('json'):
                    json_str = json_str[4:].strip()
            
            # Handle possible multiple JSON objects (NDJSON)
            lines = [line.strip() for line in json_str.split('\n') if line.strip().startswith('{')]
            if len(lines) > 1:
                objects = [json.loads(l) for l in lines]
                aggregated = {
                    "food_name": "合并记录",
                    "calories": sum(float(obj.get('calories', 0)) for obj in objects),
                    "protein": sum(float(obj.get('protein', 0)) for obj in objects),
                    "carbs": sum(float(obj.get('carbs', 0)) for obj in objects),
                    "fat": sum(float(obj.get('fat', 0)) for obj in objects)
                }
                return aggregated
            return json.loads(json_str)
        except Exception as e:
            st.error(f"解析食物数据出错: {e}")
            st.code(result, language="text")
    return None

def parse_exercise_ai(text):
    prompt = f"""解析以下运动描述并估算消耗热量。返回 JSON 格式。
    包含字段：exercise_type, duration_mins (整数), calories_burned (kcal)。
    如果包含多种运动，请合并计算。
    内容："{text}"
    仅返回 JSON，不要有其他解释文字。返回格式：
    {{ "exercise_type": "...", "duration_mins": 0, "calories_burned": 0 }}
    """
    result = call_spark(prompt)
    if result:
        try:
            json_str = result.strip()
            if '```' in json_str:
                json_str = json_str.split('```')[1]
                if json_str.startswith('json'):
                    json_str = json_str[4:].strip()
            
            # Handle possible multiple JSON objects (NDJSON)
            lines = [line.strip() for line in json_str.split('\n') if line.strip().startswith('{')]
            if len(lines) > 1:
                objects = [json.loads(l) for l in lines]
                aggregated = {
                    "exercise_type": "合并运动",
                    "duration_mins": sum(int(obj.get('duration_mins', 0)) for obj in objects),
                    "calories_burned": sum(float(obj.get('calories_burned', 0)) for obj in objects)
                }
                return aggregated
            return json.loads(json_str)
        except Exception as e:
            st.error(f"解析运动数据出错: {e}")
            st.code(result, language="text")
    return None

# --- Streamlit UI ---
st.set_page_config(page_title="Health Tracker AI", layout="wide")

# Custom CSS for high contrast and modern look
st.markdown("""
<style>
    /* Force high contrast for key elements */
    .stApp {
        background-color: #ffffff;
    }
    h1, h2, h3, h4, h5, h6, p, span, label, .stMarkdown, .stCaption {
        color: #0f172a !important;
    }
    /* Buttons */
    .stButton>button {
        border-radius: 8px !important;
        font-weight: 600 !important;
        background-color: #2563eb !important;
        color: #ffffff !important;
        border: 1px solid #2563eb !important;
        padding: 0.5rem 1rem !important;
    }
    .stButton>button:hover {
        background-color: #1d4ed8 !important;
        border-color: #1d4ed8 !important;
        color: #ffffff !important;
    }
    /* Sidebar */
    [data-testid="stSidebar"] {
        background-color: #f8fafc !important;
        border-right: 1px solid #e2e8f0;
    }
    /* Specifically fix text visibility inside buttons and sidebar */
    .stButton>button p, [data-testid="stSidebar"] p, [data-testid="stSidebar"] span {
        color: #1e293b !important;
    }
    .stButton>button p {
        color: #ffffff !important;
    }
    /* Metrics */
    [data-testid="stMetric"] {
        background-color: #ffffff !important;
        padding: 20px !important;
        border-radius: 12px !important;
        border: 1px solid #e2e8f0 !important;
        box-shadow: 0 1px 2px 0 rgba(0, 0, 0, 0.05) !important;
    }
    [data-testid="stMetricLabel"] > div > p {
        color: #64748b !important;
        font-size: 0.9rem !important;
    }
    [data-testid="stMetricValue"] > div {
        color: #1e293b !important;
        font-weight: 700 !important;
    }
    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
    }
    .stTabs [data-baseweb="tab"] {
        height: 50px;
        white-space: pre-wrap;
        background-color: #f1f5f9;
        border-radius: 8px 8px 0px 0px;
        color: #475569;
    }
    .stTabs [aria-selected="true"] {
        background-color: #ffffff;
        color: #2563eb !important;
        font-weight: bold;
    }
    /* Input fields */
    .stTextInput input {
        color: #1e293b !important;
        background-color: #ffffff !important;
    }
</style>
""", unsafe_allow_html=True)

st.title("健康追踪系统")

# Sidebar - User Info & Quick Record
with st.sidebar:
    st.header("👤 用户资料")
    st.info(f"当前用户: {user.username}")
    st.metric("身高", f"{user.height} cm")
    st.metric("目标体重", f"{user.target_weight} kg")
    
    st.divider()
    st.header("⚖️ 记录体重")
    new_weight = st.number_input("体重 (kg)", min_value=30.0, max_value=200.0, value=75.0, step=0.1)
    if st.button("提交体重"):
        log = WeightLog(user_id=user.id, weight=new_weight, log_date=datetime.now().date())
        session.add(log)
        session.commit()
        st.success("体重已记录！")
        st.rerun()

# Main Tabs
tab1, tab2, tab3 = st.tabs(["📊 仪表盘", "🍎 饮食管理", "💪 运动管理"])

with tab1:
    col1, col2 = st.columns([2, 1])
    
    with col1:
        st.subheader("体重趋势")
        weights = session.query(WeightLog).filter_by(user_id=user.id).order_by(WeightLog.log_date.asc()).all()
        if weights:
            df_w = pd.DataFrame([{'Date': w.log_date, 'Weight': w.weight} for w in weights])
            fig_w = px.line(df_w, x='Date', y='Weight', markers=True, template="plotly_white")
            fig_w.update_traces(line_color='#2563eb')
            st.plotly_chart(fig_w, use_container_width=True)
        else:
            st.info("暂无体重数据")

    with col2:
        st.subheader("营养构成")
        diet_total = session.query(
            func.sum(DietLog.protein).label('p'),
            func.sum(DietLog.carbs).label('c'),
            func.sum(DietLog.fat).label('f')
        ).filter_by(user_id=user.id).first()
        
        if diet_total and any(v for v in (diet_total.p, diet_total.c, diet_total.f)):
            labels = ['蛋白质', '碳水', '脂肪']
            values = [diet_total.p or 0, diet_total.c or 0, diet_total.f or 0]
            fig_p = px.pie(values=values, names=labels, hole=0.4, color_discrete_sequence=['#3b82f6', '#f59e0b', '#ef4444'], template="plotly_white")
            st.plotly_chart(fig_p, use_container_width=True)
        else:
            st.info("暂无饮食数据")

    st.divider()
    st.subheader("热量摄入 vs 消耗 (近 7 天)")
    # Aggregating daily stats
    days_ago = datetime.now().date() - timedelta(days=7)
    
    daily_intake = session.query(DietLog.log_date, func.sum(DietLog.calories).label('intake')).filter(DietLog.log_date >= days_ago).group_by(DietLog.log_date).all()
    daily_burn = session.query(ExerciseLog.log_date, func.sum(ExerciseLog.calories_burned).label('burn')).filter(ExerciseLog.log_date >= days_ago).group_by(ExerciseLog.log_date).all()
    
    all_dates = sorted(list(set([d.log_date for d in daily_intake] + [b.log_date for b in daily_burn])))
    if all_dates:
        stats = []
        for d in all_dates:
            i = next((x.intake for x in daily_intake if x.log_date == d), 0)
            b = next((x.burn for x in daily_burn if x.log_date == d), 0)
            stats.append({'Date': d, 'Type': '摄入', 'Calories': i})
            stats.append({'Date': d, 'Type': '消耗', 'Calories': b})
        
        df_s = pd.DataFrame(stats)
        fig_s = px.bar(df_s, x='Date', y='Calories', color='Type', barmode='group', color_discrete_map={'摄入': '#10b981', '消耗': '#ef4444'}, template="plotly_white")
        st.plotly_chart(fig_s, use_container_width=True)
    else:
        st.info("暂无热量统计数据")

with tab2:
    st.subheader("🤖 AI 饮食解析")
    
    # Initialize session state for diet parsing
    if 'parsed_diet' not in st.session_state:
        st.session_state.parsed_diet = None
    
    food_input = st.text_input("输入饮食内容", placeholder="例如：早餐喝了一杯牛奶，吃了一个煎蛋和两片吐司")
    
    # Clear state if input changes
    if st.session_state.get('last_food_input') != food_input:
        st.session_state.parsed_diet = None
        st.session_state.last_food_input = food_input

    if st.button("开始解析", key="btn_food"):
        if food_input:
            with st.spinner("AI 正在解析营养数据..."):
                st.session_state.parsed_diet = parse_food_ai(food_input)
        else:
            st.warning("请输入饮食描述")

    if st.session_state.parsed_diet:
        parsed = st.session_state.parsed_diet
        st.success(f"解析成功: {parsed['food_name']}")
        col_a, col_b, col_c, col_d = st.columns(4)
        col_a.metric("热量", f"{parsed['calories']} kcal")
        col_b.metric("蛋白", f"{parsed['protein']} g")
        col_c.metric("碳水", f"{parsed['carbs']} g")
        col_d.metric("脂肪", f"{parsed['fat']} g")
        
        if st.button("确认并保存"):
            new_diet = DietLog(
                user_id=user.id,
                food_name=parsed['food_name'],
                calories=float(parsed['calories']),
                protein=float(parsed['protein']),
                carbs=float(parsed['carbs']),
                fat=float(parsed['fat']),
                log_date=datetime.now().date()
            )
            session.add(new_diet)
            session.commit()
            st.session_state.parsed_diet = None # Clear after save
            st.success("已存入记录！")
            st.rerun()

    st.divider()
    st.subheader("📝 历史饮食")
    diets = session.query(DietLog).filter_by(user_id=user.id).order_by(DietLog.log_date.desc()).all()
    if diets:
        df_diet = pd.DataFrame([{
            'ID': d.id, '日期': d.log_date, '名称': d.food_name, 
            '热量(kcal)': d.calories, '蛋白(g)': d.protein, 
            '碳水(g)': d.carbs, '脂肪(g)': d.fat
        } for d in diets])
        st.dataframe(df_diet, use_container_width=True)
        
        del_id = st.number_input("输入要删除的记录 ID", min_value=0, step=1)
        if st.button("删除记录"):
            target = session.query(DietLog).get(del_id)
            if target:
                session.delete(target)
                session.commit()
                st.success("记录已删除")
                st.rerun()
    else:
        st.info("暂无饮食记录")

with tab3:
    st.subheader("🔥 AI 运动估算")
    
    # Initialize session state for exercise parsing
    if 'parsed_exercise' not in st.session_state:
        st.session_state.parsed_exercise = None
    
    ex_input = st.text_input("输入运动描述", placeholder="例如：刚才慢跑了5公里，大概耗时30分钟")
    
    # Clear state if input changes
    if st.session_state.get('last_ex_input') != ex_input:
        st.session_state.parsed_exercise = None
        st.session_state.last_ex_input = ex_input

    if st.button("开始估算", key="btn_ex"):
        if ex_input:
            with st.spinner("AI 正在计算热量消耗..."):
                st.session_state.parsed_exercise = parse_exercise_ai(ex_input)
        else:
            st.warning("请输入运动描述")

    if st.session_state.parsed_exercise:
        parsed = st.session_state.parsed_exercise
        st.success(f"识别运动: {parsed['exercise_type']}")
        col_e1, col_e2 = st.columns(2)
        col_e1.metric("运动时长", f"{parsed['duration_mins']} 分钟")
        col_e2.metric("预计消耗", f"{parsed['calories_burned']} kcal")
        
        if st.button("确认并记录运动"):
            new_ex = ExerciseLog(
                user_id=user.id,
                exercise_type=parsed['exercise_type'],
                duration_mins=int(parsed['duration_mins']),
                calories_burned=float(parsed['calories_burned']),
                log_date=datetime.now().date()
            )
            session.add(new_ex)
            session.commit()
            st.session_state.parsed_exercise = None # Clear after save
            st.success("运动记录已保存！")
            st.rerun()

    st.divider()
    st.subheader("🏋️‍♂️ 历史运动")
    exercises = session.query(ExerciseLog).filter_by(user_id=user.id).order_by(ExerciseLog.log_date.desc()).all()
    if exercises:
        df_ex = pd.DataFrame([{
            'ID': e.id, '日期': e.log_date, '类型': e.exercise_type, 
            '时长(min)': e.duration_mins, '消耗(kcal)': e.calories_burned
        } for e in exercises])
        st.dataframe(df_ex, use_container_width=True)

        del_ex_id = st.number_input("输入要删除的运动记录 ID", min_value=0, step=1, key="del_ex_input")
        if st.button("删除运动记录"):
            target = session.query(ExerciseLog).get(del_ex_id)
            if target:
                session.delete(target)
                session.commit()
                st.success("运动记录已删除")
                st.rerun()
            else:
                st.error("未找到该 ID 的记录")
    else:
        st.info("暂无运动记录")

# --- Footer Advice ---
st.divider()
st.subheader("💡 AI 健康建议")
if st.button("获取分析报告"):
    summary = f"用户体重趋势数据量: {len(weights)}, 饮食记录量: {len(diets)}, 运动记录量: {len(exercises)}。"
    advice_prompt = f"基于以下数据提供简洁的健康建议 (150字以内)：\n{summary}\n最近饮食：{[d.food_name for d in diets[:3]]}\n最近运动：{[e.exercise_type for e in exercises[:3]]}"
    with st.spinner("AI 正在查看您的健康档案..."):
        advice = call_spark(advice_prompt)
        if advice:
            st.write(advice)
