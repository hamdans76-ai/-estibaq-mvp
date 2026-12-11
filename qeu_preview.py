import hmac
import streamlit as st
from supabase import create_client
from qeu_monitoring import render

st.set_page_config(page_title="استباق | معاينة كيو", layout="wide")
st.title("نسخة تجريبية للقراءة فقط")
try:
    password = str(st.secrets["ADMIN_PASSWORD"])
    url = str(st.secrets["SUPABASE_URL"])
    key = str(st.secrets["SUPABASE_SERVICE_ROLE_KEY"])
except Exception:
    st.error("إعدادات الخادم غير مكتملة")
    st.stop()
if not password or not url or not key:
    st.error("إعدادات الخادم غير مكتملة")
    st.stop()
if not st.session_state.get("preview_authenticated"):
    with st.form("login"):
        entered = st.text_input("كلمة المرور", type="password")
        submitted = st.form_submit_button("دخول")
    if submitted and hmac.compare_digest(entered.encode(), password.encode()):
        st.session_state.preview_authenticated = True
        st.rerun()
    st.stop()
if st.sidebar.button("خروج"):
    st.session_state.preview_authenticated = False
    st.rerun()
render(create_client(url, key), st)
