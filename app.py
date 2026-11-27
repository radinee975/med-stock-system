import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime

# Настройка страницы
st.set_page_config(page_title="Склад медикаментов", layout="wide")
st.title("Автоматизированная система учёта медикаментов")

# Подключение к БД
conn = sqlite3.connect('med_stocks.db', check_same_thread=False)
c = conn.cursor()

# Создание таблиц
c.execute('''CREATE TABLE IF NOT EXISTS stocks 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, current_qty REAL, min_level REAL)''')
c.execute('''CREATE TABLE IF NOT EXISTS history 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, action TEXT, med_name TEXT, qty REAL)''')
conn.commit()

def get_stocks():
    return pd.read_sql("SELECT * FROM stocks", conn)

def get_history():
    return pd.read_sql("SELECT * FROM history ORDER BY id DESC", conn)

# --- ОФОРМЛЕНИЕ БОКОВОЙ ПАНЕЛИ (Пункт 1) ---
with st.sidebar:
    st.markdown("### МЕДИЦИНСКИЙ СКЛАД")
    st.caption("Версия 1.0")
    st.divider()
    
    menu = st.radio(
        "Навигация",
        ["Главное табло", "Оформление расхода", "Добавление препарата", "Журнал операций"],
        label_visibility="collapsed"
    )
    
    st.divider()
    st.caption("Система учета медикаментов\nдля нужд больницы.")

# --- СТРАНИЦА 1: ГЛАВНОЕ ТАБЛО (Дашборд + Таблица + Удаление) ---
if menu == "Главное табло":
    df = get_stocks()
    st.subheader("Сводка по складу")
    
    if not df.empty:
        total_items = len(df)
        total_qty = df['current_qty'].sum()
        warnings = df[df['current_qty'] <= df['min_level']]
        total_warnings = len(warnings)

        # Плашки со статистикой
        col1, col2, col3 = st.columns(3)
        col1.metric("Всего наименований", total_items)
        col2.metric("Общее количество единиц", int(total_qty))
        col3.metric("Требуют пополнения", total_warnings)

        st.divider()
        
        # ТАБЛИЦА ОСТАТКОВ
        st.subheader("Текущие остатки на складе")
        
        df_display = df[['name', 'current_qty', 'min_level']].copy()
        df_display.columns = ["Препарат", "Текущий остаток", "Минимальный порог"]
        
        st.dataframe(df_display, use_container_width=True, hide_index=True)
        
        # БЛОК УДАЛЕНИЯ ИЗ ТАБЛИЦЫ (Пункт 3)
        with st.expander("Удалить препарат со склада"):
            stock_to_delete = st.selectbox(
                "Выберите препарат для удаления", 
                df['id'].tolist(), 
                format_func=lambda x: df[df['id']==x]['name'].values[0],
                key="del_stock"
            )
            if st.button("Удалить выбранный препарат", type="primary", key="btn_del_stock"):
                # Удаляем из остатков
                c.execute("DELETE FROM stocks WHERE id = ?", (stock_to_delete,))
                conn.commit()
                st.success("Препарат удален со склада.")
                st.rerun()

        st.divider()

        if total_warnings > 0:
            st.error("ВНИМАНИЕ! Есть препараты, требующие пополнения.")
        else:
            st.success("Все запасы в норме.")

    else:
        st.info("Склад пуст. Перейдите в раздел 'Добавление препарата'.")

# --- СТРАНИЦА 2: ОФОРМЛЕНИЕ РАСХОДА ---
elif menu == "Оформление расхода":
    df = get_stocks()
    
    if df.empty:
        st.info("На складе пока пусто.")
    else:
        st.subheader("Списать препарат (Расход)")
        selected_stock = st.selectbox(
            "Выберите препарат", 
            df['id'].tolist(), 
            format_func=lambda x: f"{df[df['id']==x]['name'].values[0]} (остаток: {df[df['id']==x]['current_qty'].values[0]})"
        )
        
        col1, col2 = st.columns([3, 1])
        with col1:
            write_off_qty = st.number_input("Сколько израсходовано?", min_value=1.0, step=1.0)
        with col2:
            st.write("") 
            st.write("")
            if st.button("Списать", type="primary", use_container_width=True):
                current_qty = df[df['id'] == selected_stock]['current_qty'].values[0]
                med_name = df[df['id'] == selected_stock]['name'].values[0]
                
                if write_off_qty > current_qty:
                    st.error(f"Ошибка: на складе только {current_qty} ед.")
                else:
                    c.execute("UPDATE stocks SET current_qty = current_qty - ? WHERE id = ?", (write_off_qty, selected_stock))
                    now = datetime.now().strftime("%Y-%m-%d %H:%M")
                    c.execute("INSERT INTO history (date, action, med_name, qty) VALUES (?, 'Расход', ?, ?)", (now, med_name, write_off_qty))
                    conn.commit()
                    st.success("Списание выполнено.")
                    st.rerun()

        st.divider()
        st.subheader("Требуется пополнение")
        warnings = df[df['current_qty'] <= df['min_level']]
        
        if warnings.empty:
            st.success("Все запасы в норме.")
        else:
            for index, row in warnings.iterrows():
                st.error(f"**{row['name']}**: остаток {row['current_qty']} (минимум {row['min_level']})")
                with st.expander("Пополнить запас"):
                    add_qty = st.number_input("Сколько добавить?", min_value=1.0, value=row['min_level'], key=f"in_{row['id']}")
                    if st.button("Пополнить", key=f"btn_{row['id']}", type="primary"):
                        c.execute("UPDATE stocks SET current_qty = current_qty + ? WHERE id = ?", (add_qty, row['id']))
                        now = datetime.now().strftime("%Y-%m-%d %H:%M")
                        c.execute("INSERT INTO history (date, action, med_name, qty) VALUES (?, 'Приход', ?, ?)", (now, row['name'], add_qty))
                        conn.commit()
                        st.success("Пополнение выполнено.")
                        st.rerun()

# --- СТРАНИЦА 3: ДОБАВИТЬ ПРЕПАРАТ ---
elif menu == "Добавление препарата":
    st.subheader("Добавление нового препарата")
    
    with st.form("add_form"):
        name = st.text_input("Наименование препарата", placeholder="Например: Анальгин (ампулы)")
        current_qty = st.number_input("Начальное количество", min_value=0.0, step=1.0)
        min_level = st.number_input("Минимальный уровень", min_value=0.0, step=1.0)
        
        if st.form_submit_button("Добавить на склад", type="primary"):
            if name:
                c.execute("INSERT INTO stocks (name, current_qty, min_level) VALUES (?, ?, ?)", (name, current_qty, min_level))
                now = datetime.now().strftime("%Y-%m-%d %H:%M")
                c.execute("INSERT INTO history (date, action, med_name, qty) VALUES (?, 'Первичный приход', ?, ?)", (now, name, current_qty))
                conn.commit()
                st.success(f"Препарат '{name}' добавлен.")
            else:
                st.error("Введите наименование.")

# --- СТРАНИЦА 4: ИСТОРИЯ (Редактирование даты и удаление) ---
elif menu == "Журнал операций":
    st.subheader("Журнал операций")
    hist = get_history()
    
    if hist.empty:
        st.info("Операций пока не было.")
    else:
        # Отображаем таблицу
        hist_display = hist[['date', 'action', 'med_name', 'qty']].copy()
        hist_display.columns = ["Дата и время", "Действие", "Препарат", "Количество"]
        st.dataframe(hist_display, use_container_width=True, hide_index=True)
        
        st.divider()
        
        # БЛОК РЕДАКТИРОВАНИЯ (Пункт 2)
        st.subheader("Редактирование записи")
        with st.expander("Изменить дату или удалить запись"):
            op_id = st.selectbox(
                "Выберите ID операции", 
                hist['id'].tolist(),
                format_func=lambda x: f"ID {x}: {hist[hist['id']==x]['med_name'].values[0]} ({hist[hist['id']==x]['action'].values[0]})"
            )
            
            # Получаем текущие данные выбранной записи
            current_date_str = hist[hist['id']==op_id]['date'].values[0]
            try:
                current_date = datetime.strptime(current_date_str, "%Y-%m-%d %H:%M")
            except:
                current_date = datetime.now()
            
            # Виджет выбора новой даты
            new_date = st.date_input("Новая дата", value=current_date.date())
            new_time = st.time_input("Новое время", value=current_date.time())
            
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Сохранить новую дату", type="primary"):
                    new_datetime_str = f"{new_date} {new_time.strftime('%H:%M')}"
                    c.execute("UPDATE history SET date = ? WHERE id = ?", (new_datetime_str, op_id))
                    conn.commit()
                    st.success("Дата обновлена.")
                    st.rerun()
            with col2:
                if st.button("Удалить запись из журнала", type="primary"):
                    c.execute("DELETE FROM history WHERE id = ?", (op_id,))
                    conn.commit()
                    st.success("Запись удалена.")
                    st.rerun()

conn.close()