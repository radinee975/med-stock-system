import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime
import io
from fpdf import FPDF # Библиотека для PDF

# ==========================================
# 1. НАСТРОЙКА СТРАНИЦЫ И СТИЛИ
# ==========================================
st.set_page_config(page_title="Система управления запасами", layout="wide")

st.markdown("""
<style>
    h1, h2, h3 { color: #0056b3 !important; font-family: 'Segoe UI', sans-serif; }
    .stButton>button { background-color: #0056b3; color: white; border-radius: 8px; border: none; padding: 0.5rem 1rem; font-weight: 600; }
    .stButton>button:hover { background-color: #004494; color: white; }
    div[data-testid="stMetricValue"] { color: #0056b3; font-size: 2rem !important; font-weight: bold; }
    section[data-testid="stSidebar"] { background-color: #ffffff; border-right: 1px solid #e0e0e0; }
</style>
""", unsafe_allow_html=True)

st.title("Автоматизированная система управления запасами")

# ==========================================
# 2. АВТОРИЗАЦИЯ И РОЛИ
# ==========================================
if 'role' not in st.session_state:
    st.session_state['role'] = None

if st.session_state['role'] is None:
    st.subheader("Вход в систему")
    login = st.text_input("Логин (admin или doctor)")
    password = st.text_input("Пароль", type="password")
    
    if st.button("Войти"):
        if login == "admin" and password == "admin":
            st.session_state['role'] = 'admin'
            st.rerun()
        elif login == "doctor" and password == "doctor":
            st.session_state['role'] = 'doctor'
            st.rerun()
        else:
            st.error("Неверный логин или пароль!")
    st.stop()

# ==========================================
# 3. ПОДКЛЮЧЕНИЕ К БАЗЕ ДАННЫХ SQLite
# ==========================================
conn = sqlite3.connect('stocks.db', check_same_thread=False)
c = conn.cursor()

c.execute('''CREATE TABLE IF NOT EXISTS stocks 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, category TEXT, current_qty REAL, min_level REAL, expiry_date TEXT)''')
c.execute('''CREATE TABLE IF NOT EXISTS history 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, action TEXT, med_name TEXT, qty REAL)''')
c.execute('''CREATE TABLE IF NOT EXISTS notifications 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, med_name TEXT, current_qty REAL, min_level REAL)''')
conn.commit()

def get_stocks():
    return pd.read_sql("SELECT * FROM stocks", conn)

def get_history():
    return pd.read_sql("SELECT * FROM history ORDER BY id DESC", conn)

def get_notifications():
    return pd.read_sql("SELECT * FROM notifications ORDER BY id DESC", conn)

# ==========================================
# 4. ГЛОБАЛЬНЫЕ УВЕДОМЛЕНИЯ
# ==========================================
df_check = get_stocks()
if not df_check.empty:
    warnings_check = df_check[df_check['current_qty'] <= df_check['min_level']]
    if not warnings_check.empty:
        st.toast(f"Внимание! {len(warnings_check)} препарат(ов) заканчивается на складе!", icon="⚠️")

# ==========================================
# 5. БОКОВАЯ ПАНЕЛЬ
# ==========================================
with st.sidebar:
    st.markdown(f"### ПОЛЬЗОВАТЕЛЬ: {st.session_state['role'].upper()}")
    st.divider()
    menu = st.radio(
        "Навигация",
        ["Главное табло", "Приход и расход", "Добавление запаса", "Уведомления", "Отчетность", "Журнал операций"],
        label_visibility="collapsed"
    )
    st.divider()
    if st.button("Выйти из системы"):
        st.session_state['role'] = None
        st.rerun()

# ==========================================
# 6. ГЛАВНОЕ ТАБЛО
# ==========================================
if menu == "Главное табло":
    df = get_stocks()
    st.subheader("Сводка по запасам")
    
    if not df.empty:
        df['expiry_date'] = pd.to_datetime(df['expiry_date'], errors='coerce')
        today = pd.Timestamp(datetime.now().date())
        expiring_soon = df[(df['expiry_date'] - today).dt.days <= 30].shape[0]
        
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Всего наименований", len(df))
        col2.metric("Общее количество", int(df['current_qty'].sum())) 
        col3.metric("Требуют пополнения", len(df[df['current_qty'] <= df['min_level']]))
        col4.metric("Истекает срок (30 дн)", expiring_soon)

        st.divider()
        st.subheader("Текущие остатки")
        
        col_search, col_filter = st.columns(2)
        with col_search:
            search_query = st.text_input("Поиск по наименованию", "")
        with col_filter:
            categories = ["Все"] + df['category'].unique().tolist()
            selected_cat = st.selectbox("Фильтр по категории", categories)
            
        df_display = df.copy()
        if search_query:
            df_display = df_display[df_display['name'].str.contains(search_query, case=False, na=False)]
        if selected_cat != "Все":
            df_display = df_display[df_display['category'] == selected_cat]
            
        df_display['expiry_date'] = pd.to_datetime(df_display['expiry_date']).dt.strftime('%d.%m.%Y')
        df_display = df_display[['name', 'category', 'current_qty', 'min_level', 'expiry_date']].copy()
        df_display['current_qty'] = df_display['current_qty'].astype(int)
        df_display['min_level'] = df_display['min_level'].astype(int)
        df_display.columns = ["Наименование", "Категория", "Остаток", "Мин. порог", "Срок годности"]
        
        def highlight_status(s):
            styles = [''] * len(s)
            if s['Остаток'] <= s['Мин. порог']:
                styles = ['background-color: #ff4b4b; color: white; font-weight: bold'] * len(s)
            else:
                exp_date = pd.to_datetime(s['Срок годности'], format='%d.%m.%Y')
                days_left = (exp_date - today).days
                if days_left <= 30 and days_left >= 0:
                    styles = ['background-color: #ffcc00; color: black; font-weight: bold'] * len(s)
                elif days_left < 0:
                    styles = ['background-color: #ff8c00; color: white; font-weight: bold'] * len(s)
            return styles
        
        st.dataframe(df_display.style.apply(highlight_status, axis=1), use_container_width=True, hide_index=True)
        
        warnings = df[df['current_qty'] <= df['min_level']]
        if not warnings.empty:
            st.divider()
            st.error("ВНИМАНИЕ! Следующие препараты достигли минимального уровня:")
            for index, row in warnings.iterrows():
                clean_name = row['name'].replace('*', '').strip()
                st.markdown(f"<b>{clean_name}</b> — осталось {int(row['current_qty'])} (минимальный порог: {int(row['min_level'])})", unsafe_allow_html=True)
        else:
            st.success("Все запасы в норме. Пополнение не требуется.")

        if st.session_state['role'] == 'admin':
            with st.expander("Удалить препарат со склада"):
                stock_to_delete = st.selectbox(
                    "Выберите препарат для удаления", 
                    df['id'].tolist(), 
                    format_func=lambda x: f"{df[df['id']==x]['name'].values[0]}",
                    key="del_stock_select"
                )
                if st.button("Удалить выбранный препарат", type="primary"):
                    med_name = df[df['id'] == stock_to_delete]['name'].values[0]
                    c.execute("DELETE FROM stocks WHERE id = ?", (stock_to_delete,))
                    now = datetime.now().strftime("%Y-%m-%d %H:%M")
                    c.execute("INSERT INTO history (date, action, med_name, qty) VALUES (?, 'Удаление', ?, 0)", (now, med_name))
                    conn.commit()
                    st.success(f"Препарат '{med_name}' удален.")
                    st.rerun()
    else:
        st.info("Склад пуст.")

# ==========================================
# 7. ПРИХОД И РАСХОД
# ==========================================
elif menu == "Приход и расход":
    df = get_stocks()
    if not df.empty:
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("Списать (Расход)")
            selected_out = st.selectbox("Выберите препарат", df['id'].tolist(), format_func=lambda x: f"{df[df['id']==x]['name'].values[0]} (остаток: {int(df[df['id']==x]['current_qty'].values[0])})")
            qty_out = st.number_input("Сколько израсходовано?", min_value=1.0, step=1.0)
            if st.button("Списать", type="primary"):
                curr_qty = df[df['id'] == selected_out]['current_qty'].values[0]
                med_name = df[df['id'] == selected_out]['name'].values[0]
                
                if qty_out > curr_qty:
                    st.error("Недостаточно запаса!")
                else:
                    c.execute("UPDATE stocks SET current_qty = current_qty - ? WHERE id = ?", (qty_out, selected_out))
                    now = datetime.now().strftime("%Y-%m-%d %H:%M")
                    c.execute("INSERT INTO history (date, action, med_name, qty) VALUES (?, 'Расход', ?, ?)", (now, med_name, qty_out))
                    
                    new_qty = curr_qty - qty_out
                    min_lvl = df[df['id'] == selected_out]['min_level'].values[0]
                    if new_qty <= min_lvl:
                        c.execute("INSERT INTO notifications (date, med_name, current_qty, min_level) VALUES (?, ?, ?, ?)", 
                                  (now, med_name, new_qty, min_lvl))
                    
                    conn.commit()
                    st.success("Списание выполнено.")
                    st.rerun()

        with col2:
            st.subheader("Пополнить (Приход)")
            selected_in = st.selectbox("Выберите препарат", df['id'].tolist(), format_func=lambda x: f"{df[df['id']==x]['name'].values[0]} (остаток: {int(df[df['id']==x]['current_qty'].values[0])})", key="in")
            
            curr_q = df[df['id'] == selected_in]['current_qty'].values[0]
            min_l = df[df['id'] == selected_in]['min_level'].values[0]
            recommended_qty = max(1, int(min_l * 2 - curr_q))
            
            st.write(f"Рекомендуется закупить: {recommended_qty} шт. (до уровня 2x минимума)")
            
            qty_in = st.number_input("Сколько добавить?", min_value=1.0, step=1.0, value=float(recommended_qty))
            
            if st.button("Пополнить", type="primary"):
                med_name = df[df['id'] == selected_in]['name'].values[0]
                c.execute("UPDATE stocks SET current_qty = current_qty + ? WHERE id = ?", (qty_in, selected_in))
                now = datetime.now().strftime("%Y-%m-%d %H:%M")
                c.execute("INSERT INTO history (date, action, med_name, qty) VALUES (?, 'Приход', ?, ?)", (now, med_name, qty_in))
                conn.commit()
                st.success("Пополнение выполнено.")
                st.rerun()

        st.divider()
        warnings_now = df[df['current_qty'] <= df['min_level']]
        if not warnings_now.empty:
            st.error("ВНИМАНИЕ! Следующие препараты достигли минимального уровня:")
            for index, row in warnings_now.iterrows():
                clean_name = row['name'].replace('*', '').strip()
                st.markdown(f"<b>{clean_name}</b> — осталось {int(row['current_qty'])} (минимальный порог: {int(row['min_level'])})", unsafe_allow_html=True)

# ==========================================
# 8. ДОБАВЛЕНИЕ ЗАПАСА
# ==========================================
elif menu == "Добавление запаса":
    if st.session_state['role'] != 'admin':
        st.warning("Доступ запрещен. Только заведующий складом (admin) может добавлять препараты.")
    else:
        st.subheader("Добавление нового запаса")
        with st.form("add_form"):
            name = st.text_input("Наименование препарата")
            category = st.selectbox("Категория", ["Антибиотики", "Обезболивающие", "Витамины", "Перевязочные", "Прочее"])
            current_qty = st.number_input("Начальное количество", min_value=0.0, step=1.0)
            min_level = st.number_input("Минимальный уровень", min_value=0.0, step=1.0)
            expiry_date = st.date_input("Срок годности")
            
            if st.form_submit_button("Добавить на склад"):
                if name:
                    clean_name = name.replace('*', '').strip()
                    c.execute("INSERT INTO stocks (name, category, current_qty, min_level, expiry_date) VALUES (?, ?, ?, ?, ?)", 
                              (clean_name, category, current_qty, min_level, expiry_date.strftime('%Y-%m-%d')))
                    now = datetime.now().strftime("%Y-%m-%d %H:%M")
                    c.execute("INSERT INTO history (date, action, med_name, qty) VALUES (?, 'Создание', ?, ?)", (now, clean_name, current_qty))
                    conn.commit()
                    st.success("Препарат добавлен.")
                    st.rerun()

# ==========================================
# 9. УВЕДОМЛЕНИЯ
# ==========================================
elif menu == "Уведомления":
    st.subheader("Журнал уведомлений")
    notes = get_notifications()
    if notes.empty:
        st.success("Уведомлений не было.")
    else:
        notes_display = notes[['date', 'med_name', 'current_qty', 'min_level']].copy()
        notes_display['current_qty'] = notes_display['current_qty'].astype(int)
        notes_display['min_level'] = notes_display['min_level'].astype(int)
        notes_display.columns = ["Дата события", "Наименование", "Остаток", "Минимум"]
        st.dataframe(notes_display, use_container_width=True, hide_index=True)

# ==========================================
# 10. ОТЧЕТНОСТЬ (Excel и PDF)
# ==========================================
elif menu == "Отчетность":
    st.subheader("Формирование отчетов")
    df = get_stocks()
    
    if not df.empty:
        col1, col2 = st.columns(2)
        
        # --- ЭКСПОРТ В EXCEL ---
        with col1:
            st.markdown("### Экспорт в Excel")
            st.write("Полная выгрузка всех таблиц базы данных (Остатки, Уведомления, История).")
            
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                df.to_excel(writer, sheet_name='Остатки', index=False)
                if not get_notifications().empty:
                    get_notifications().to_excel(writer, sheet_name='Уведомления', index=False)
                if not get_history().empty:
                    get_history().to_excel(writer, sheet_name='История', index=False)
            
            processed_data = output.getvalue()
            st.download_button(
                label="Скачать отчет в Excel",
                data=processed_data,
                file_name=f"report_{datetime.now().strftime('%Y-%m-%d')}.xlsx",
                mime="application/vnd.ms-excel",
                use_container_width=True
            )

                # --- ЭКСПОРТ В PDF ---
        with col2:
            st.markdown("### Экспорт в PDF")
            st.write("Официальный бланк отчета о состоянии склада (для печати).")
            
            if st.button("Сформировать PDF", type="primary", use_container_width=True):
                try:
                    pdf = FPDF()
                    pdf.add_page()
                    
                    # Подключаем шрифт
                    pdf.add_font('Roboto', '', 'Roboto-Regular.ttf', uni=True)
                    
                    # --- ШАПКА ДОКУМЕНТА ---
                    pdf.set_font("Roboto", size=10)
                    pdf.cell(100, 6, "ООО «Медицинский Центр»", ln=0)
                    pdf.cell(90, 6, "Форма № 42-МЕД", ln=1, align='R')
                    pdf.cell(100, 6, "Складской отдел", ln=0)
                    pdf.cell(90, 6, f"Дата: {datetime.now().strftime('%d.%m.%Y')}", ln=1, align='R')
                    
                    pdf.ln(5)
                    pdf.set_line_width(0.5)
                    pdf.line(10, pdf.get_y(), 200, pdf.get_y()) # Горизонтальная линия
                    pdf.ln(10)

                    # --- ЗАГОЛОВОК ---
                    pdf.set_font("Roboto", size=16)
                    pdf.cell(0, 10, "ОТЧЕТ О СОСТОЯНИИ ЗАПАСОВ", ln=1, align='C')
                    pdf.set_font("Roboto", size=12)
                    pdf.cell(0, 8, "медикаментов и расходных материалов", ln=1, align='C')
                    pdf.ln(10)

                    # --- ОБЩАЯ СТАТИСТИКА ---
                    pdf.set_font("Roboto", size=10)
                    pdf.cell(0, 6, f"Всего номенклатурных единиц: {len(df)}", ln=1)
                    pdf.cell(0, 6, f"Общее количество на складе: {int(df['current_qty'].sum())} шт.", ln=1)
                    
                    warnings = df[df['current_qty'] <= df['min_level']]
                    pdf.cell(0, 6, f"Позиций, требующих пополнения: {len(warnings)}", ln=1)
                    pdf.ln(5)

                    # --- ТАБЛИЦА ---
                    pdf.set_font("Roboto", size=9)
                    pdf.set_fill_color(200, 220, 255)
                    
                    # Шапка таблицы
                    pdf.cell(60, 8, "Наименование", border=1, fill=True, align='C')
                    pdf.cell(30, 8, "Категория", border=1, fill=True, align='C')
                    pdf.cell(20, 8, "Остаток", border=1, fill=True, align='C')
                    pdf.cell(20, 8, "Мин.", border=1, fill=True, align='C')
                    pdf.cell(30, 8, "Срок годности", border=1, fill=True, align='C', ln=True)
                    
                    # Строки таблицы
                    pdf.set_font("Roboto", size=8)
                    for index, row in df.iterrows():
                        name = str(row['name'])[:35]
                        pdf.cell(60, 8, name, border=1)
                        pdf.cell(30, 8, str(row['category']), border=1)
                        pdf.cell(20, 8, str(int(row['current_qty'])), border=1, align='C')
                        pdf.cell(20, 8, str(int(row['min_level'])), border=1, align='C')
                        
                        exp_date = pd.to_datetime(row['expiry_date']).strftime('%d.%m.%Y')
                        pdf.cell(30, 8, exp_date, border=1, align='C', ln=True)
                    
                    # --- БЛОК ПРОБЛЕМНЫХ ПОЗИЦИЙ ---
                    if not warnings.empty:
                        pdf.ln(10)
                        pdf.set_font("Roboto", size=11)
                        pdf.cell(0, 8, "ПЕРЕЧЕНЬ ПОЗИЦИЙ, ТРЕБУЮЩИХ ПОПОЛНЕНИЯ:", ln=1)
                        pdf.set_font("Roboto", size=9)
                        
                        # Делаем красивую рамку для этого блока
                        pdf.set_fill_color(255, 230, 230) # Светло-красный фон
                        for index, row in warnings.iterrows():
                            text = f"- {row['name']}: остаток {int(row['current_qty'])} (норматив {int(row['min_level'])})"
                            pdf.cell(0, 6, text, ln=1, fill=True)
                    
                    # --- ПОДПИСЬ ---
                    pdf.ln(15)
                    pdf.set_font("Roboto", size=10)
                    pdf.cell(100, 6, "Заведующий складом: _________________", ln=0)
                    pdf.cell(90, 6, f"Дата печати: {datetime.now().strftime('%d.%m.%Y %H:%M')}", ln=1, align='R')

                    # Сохраняем
                    pdf_output = bytes(pdf.output())
                    
                    st.download_button(
                        label="Скачать PDF",
                        data=pdf_output,
                        file_name=f"report_{datetime.now().strftime('%Y-%m-%d')}.pdf",
                        mime="application/pdf",
                        use_container_width=True
                    )
                    st.success("PDF успешно сформирован!")
                except Exception as e:
                    st.error(f"Ошибка при создании PDF: {e}")

# ==========================================
# 11. ЖУРНАЛ ОПЕРАЦИЙ
# ==========================================
elif menu == "Журнал операций":
    st.subheader("История операций")
    hist = get_history()
    if not hist.empty:
        hist_display = hist[['date', 'action', 'med_name', 'qty']].copy()
        hist_display['qty'] = hist_display['qty'].astype(int)
        hist_display.columns = ["Дата", "Действие", "Наименование", "Количество"]
        st.dataframe(hist_display, use_container_width=True, hide_index=True)
    else:
        st.info("Операций пока не было.")

conn.close()
