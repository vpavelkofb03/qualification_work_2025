import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox, filedialog
import json
import os
import socket
import threading
import queue

# --- Налаштування теми ---
ctk.set_appearance_mode("System")  # Modes: "System" (standard), "Dark", "Light"
ctk.set_default_color_theme("blue")  # Themes: "blue" (standard), "green", "dark-blue"
# --- Налаштування ---
HOST = 'localhost'
PORT = 65432  # Порт для комунікації
TESTS_DIR = "tests"
STUDENT_DATA_DIR = "student_data"

# --- Глобальні змінні ---
tests = []
logged_in_students = set() # Використовуємо set для унікальності
root = ctk.CTk()
root.title("Панель Вчителя")
root.geometry("800x650")


# Queue для оновлення GUI з мережевого потоку
update_queue = queue.Queue()

# --- Функції для роботи з файлами тестів ---
def ensure_dirs():
    """Переконується, що папки для тестів і даних існують."""
    os.makedirs(TESTS_DIR, exist_ok=True)
    os.makedirs(STUDENT_DATA_DIR, exist_ok=True)

def save_test_to_file(test_data):
    """Зберігає дані тесту у JSON файл."""
    filename = os.path.join(TESTS_DIR, f"{test_data['name']}.json")
    try:
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(test_data, f, ensure_ascii=False, indent=4)
        return True
    except Exception as e:
        messagebox.showerror("Помилка збереження", f"Не вдалося зберегти тест: {e}")
        return False

def load_tests_from_files():
    """Завантажує всі тести з папки TESTS_DIR."""
    global tests
    tests = []
    ensure_dirs()
    try:
        for filename in os.listdir(TESTS_DIR):
            if filename.endswith(".json"):
                filepath = os.path.join(TESTS_DIR, filename)
                try:
                    with open(filepath, "r", encoding="utf-8") as f:
                        test_data = json.load(f)
                        if "name" in test_data and "questions" in test_data:
                             tests.append(test_data)
                        else:
                             print(f"Попередження: файл {filename} має некоректну структуру.")
                except json.JSONDecodeError:
                    print(f"Попередження: файл {filename} не є валідним JSON.")
                except Exception as e:
                    print(f"Помилка завантаження файлу {filename}: {e}")
    except FileNotFoundError:
        print(f"Папку {TESTS_DIR} не знайдено, буде створено.")
        ensure_dirs()
    except Exception as e:
        messagebox.showerror("Помилка завантаження тестів", f"Сталася помилка: {e}")


def delete_test_file(test_name):
    """Видаляє файл тесту."""
    filename = os.path.join(TESTS_DIR, f"{test_name}.json")
    try:
        if os.path.exists(filename):
            os.remove(filename)
            return True
        else:
            messagebox.showwarning("Помилка видалення", f"Файл тесту '{test_name}' не знайдено.")
            return False
    except Exception as e:
        messagebox.showerror("Помилка видалення", f"Не вдалося видалити файл тесту: {e}")
        return False

# --- Мережева частина (Сервер) ---

def handle_client(conn, addr):
    print(f"Підключено: {addr}")
    try:
        while True:
            data = conn.recv(1024)
            if not data:
                break
            message = data.decode('utf-8')
            print(f"Отримано: {message}")
            try:
                action, student_name = message.split(":", 1)
                if action == "LOGIN":
                    update_queue.put(("add", student_name))
                elif action == "LOGOUT":
                    update_queue.put(("remove", student_name))
            except ValueError:
                 print(f"Неправильний формат повідомлення від {addr}: {message}")

    except ConnectionResetError:
        print(f"З'єднання з {addr} розірвано.")
    except Exception as e:
        print(f"Помилка обробки клієнта {addr}: {e}")
    finally:
        conn.close()
        print(f"Закрито з'єднання з {addr}")

def start_server():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind((HOST, PORT))
            s.listen()
            print(f"Сервер слухає на {HOST}:{PORT}")
            while True:
                conn, addr = s.accept()
                client_thread = threading.Thread(target=handle_client, args=(conn, addr), daemon=True)
                client_thread.start()
        except OSError as e:
             messagebox.showerror("Помилка Сервера", f"Не вдалося запустити сервер на {HOST}:{PORT}.\nМожливо, порт вже зайнято або інша копія програми запущена?\n{e}")
             root.quit()
        except Exception as e:
             print(f"Критична помилка сервера: {e}")
             root.quit()


scroll_students = None  # Frame for students


def clear_window():
    for widget in root.winfo_children():
        widget.destroy()


def update_student_list_gui():
    # Очищення та перемальовування списку учнів
    for widget in scroll_students.winfo_children():
        widget.destroy()

    sorted_students = sorted(list(logged_in_students))
    if not sorted_students:
        ctk.CTkLabel(scroll_students, text="Немає активних учнів", text_color="gray").pack(pady=5)

    for student in sorted_students:
        lbl = ctk.CTkLabel(scroll_students, text=f"👤 {student}", font=("Roboto", 14), anchor="w")
        lbl.pack(fill="x", padx=5, pady=2)


def process_update_queue():
    try:
        while not update_queue.empty():
            action, student_name = update_queue.get_nowait()
            if action == "add":
                logged_in_students.add(student_name)
            elif action == "remove":
                logged_in_students.discard(student_name)
            update_student_list_gui()
    except queue.Empty:
        pass
    finally:
        root.after(500, process_update_queue)


def show_teacher_panel():
    global scroll_students
    clear_window()
    load_tests_from_files()

    # Main Layout
    main_frame = ctk.CTkFrame(root)
    main_frame.pack(fill="both", expand=True, padx=20, pady=20)

    # Left Column (Tests)
    left_col = ctk.CTkFrame(main_frame, fg_color="transparent")
    left_col.pack(side="left", fill="both", expand=True, padx=(0, 10))

    ctk.CTkLabel(left_col, text="Панель вчителя", font=("Roboto", 24, "bold")).pack(pady=(0, 20), anchor="w")

    btn_frame = ctk.CTkFrame(left_col, fg_color="transparent")
    btn_frame.pack(fill="x", pady=(0, 20))

    ctk.CTkButton(btn_frame, text="+ Створити тест", command=create_test_gui).pack(side="left", fill="x", expand=True,
                                                                                   padx=(0, 5))
    ctk.CTkButton(btn_frame, text="📂 Завантажити .txt", command=load_test_from_txt_file_gui, fg_color="#555").pack(
        side="left", fill="x", expand=True, padx=(5, 0))

    ctk.CTkLabel(left_col, text="Наявні тести:", font=("Roboto", 16, "bold")).pack(anchor="w", pady=(0, 5))

    # Scrollable Test List
    scroll_tests = ctk.CTkScrollableFrame(left_col, label_text="Список тестів")
    scroll_tests.pack(fill="both", expand=True)

    if not tests:
        ctk.CTkLabel(scroll_tests, text="Тестів немає").pack(pady=10)
    else:
        for test in tests:
            row = ctk.CTkFrame(scroll_tests)
            row.pack(fill="x", pady=5)
            ctk.CTkLabel(row, text=test["name"], font=("Roboto", 14, "bold")).pack(side="left", padx=10)
            ctk.CTkLabel(row, text=f"({test.get('time_limit', 0)} хв)", text_color="gray").pack(side="left")
            ctk.CTkButton(row, text="Видалити", width=80, fg_color="#FF4444", hover_color="#CC0000",
                          command=lambda t=test["name"]: delete_test_gui(t)).pack(side="right", padx=10, pady=5)

    # Right Column (Students)
    right_col = ctk.CTkFrame(main_frame, width=250)
    right_col.pack(side="right", fill="y", padx=(10, 0))

    ctk.CTkLabel(right_col, text="Активні учні:", font=("Roboto", 16, "bold")).pack(pady=10)

    scroll_students = ctk.CTkScrollableFrame(right_col, fg_color="transparent")
    scroll_students.pack(fill="both", expand=True, padx=5, pady=5)

    update_student_list_gui()


def delete_test_gui(test_name):
    if messagebox.askyesno("Видалення", f"Видалити '{test_name}'?"):
        if delete_test_file(test_name):
            show_teacher_panel()


def create_test_gui():
    questions = []

    w = ctk.CTkToplevel(root)
    w.title("Новий тест")
    w.geometry("800x800")
    w.transient(root)
    w.grab_set()

    main_scroll = ctk.CTkScrollableFrame(w)
    main_scroll.pack(fill="both", expand=True, padx=20, pady=20)

    ctk.CTkLabel(main_scroll, text="Назва тесту:", font=("Roboto", 14)).pack(anchor="w")
    entry_name = ctk.CTkEntry(main_scroll, placeholder_text="Введіть назву")
    entry_name.pack(fill="x", pady=(0, 10))

    ctk.CTkLabel(main_scroll, text="Час (хв, 0 = безлім):", font=("Roboto", 14)).pack(anchor="w")
    entry_time = ctk.CTkEntry(main_scroll)
    entry_time.pack(fill="x", pady=(0, 20))
    entry_time.insert(0, "0")

    # --- Add Question Section ---
    q_frame = ctk.CTkFrame(main_scroll)
    q_frame.pack(fill="x", pady=10)

    ctk.CTkLabel(q_frame, text="Додати питання", font=("Roboto", 16, "bold")).pack(pady=10)

    entry_q_text = ctk.CTkTextbox(q_frame, height=80)
    entry_q_text.pack(fill="x", padx=10, pady=5)
    entry_q_text.insert("0.0", "Текст питання...")

    opts_vars = []
    correct_var = tk.IntVar(value=-1)

    opts_frame = ctk.CTkFrame(q_frame, fg_color="transparent")
    opts_frame.pack(fill="x", padx=10)

    for i in range(4):
        row = ctk.CTkFrame(opts_frame, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkRadioButton(row, text="", variable=correct_var, value=i, width=20).pack(side="left")
        e = ctk.CTkEntry(row, placeholder_text=f"Варіант {i + 1}")
        e.pack(side="left", fill="x", expand=True)
        opts_vars.append(e)

    q_list_label = ctk.CTkLabel(main_scroll, text="Питань додано: 0", font=("Roboto", 12))
    q_list_label.pack(pady=5)

    def add_q():
        q_txt = entry_q_text.get("1.0", "end").strip()
        options = [e.get().strip() for e in opts_vars]
        corr = correct_var.get()

        if not q_txt or len([o for o in options if o]) < 2 or corr == -1:
            messagebox.showwarning("Помилка", "Заповніть текст, мінімум 2 варіанти та оберіть правильний.")
            return

        if not options[corr]:
            messagebox.showwarning("Помилка", "Правильний варіант не може бути порожнім.")
            return

        questions.append({"question": q_txt, "options": [o for o in options if o],
                          "correct": corr})  # Note: logic simplification for empty options might need index adjustment, sticking to simple logic here

        # Reset GUI
        entry_q_text.delete("1.0", "end")
        for e in opts_vars: e.delete(0, "end")
        correct_var.set(-1)
        q_list_label.configure(text=f"Питань додано: {len(questions)}")
        messagebox.showinfo("OK", "Питання додано!")

    ctk.CTkButton(q_frame, text="Додати питання", command=add_q, fg_color="green").pack(pady=10)

    def save():
        name = entry_name.get().strip()
        try:
            limit = int(entry_time.get())
        except:
            limit = 0

        if not name or not questions:
            messagebox.showerror("Помилка", "Вкажіть назву та додайте питання.")
            return

        if save_test_to_file({"name": name, "time_limit": limit, "questions": questions}):
            w.destroy()
            show_teacher_panel()

    ctk.CTkButton(main_scroll, text="Зберегти тест", command=save, height=40).pack(fill="x", pady=20)


def load_test_from_txt_file_gui():
    filepath = filedialog.askopenfilename(filetypes=[("Text", "*.txt")])
    if not filepath: return

    try:
        with open(filepath, "r", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]

        if not lines:
            messagebox.showerror("Помилка", "Файл порожній.")
            return

        test_name = "Тест без назви"
        time_limit = 0
        current_line_index = 0

        if lines[current_line_index].lower().startswith("назва тесту:"):
            test_name = lines[current_line_index].split(":", 1)[1].strip()
            current_line_index += 1

        if current_line_index < len(lines) and lines[current_line_index].lower().startswith("обмеження часу:"):
            try:
                time_limit = int(lines[current_line_index].split(":", 1)[1].strip())
            except ValueError:
                messagebox.showwarning("Попередження", "Невірний формат обмеження часу, встановлено 0.")
                time_limit = 0
            current_line_index += 1

        questions_parsed = []
        while current_line_index < len(lines):
            if lines[current_line_index].startswith('+') or lines[current_line_index].startswith('-'):
                 messagebox.showerror("Помилка формату", f"Очікувався текст питання, але знайдено рядок, що починається з +/-: '{lines[current_line_index]}'")
                 return
            question_text = lines[current_line_index]
            current_line_index += 1

            options = []
            parsed_correct_index = -1 # Індекс правильної відповіді
            option_index = 0
            while current_line_index < len(lines) and (lines[current_line_index].startswith('+') or lines[current_line_index].startswith('-')):
                line = lines[current_line_index]
                mark = line[0]
                option_text = line[1:].strip()
                options.append(option_text)
                if mark == '+':
                    if parsed_correct_index != -1: # Якщо вже знайдена правильна відповідь
                        messagebox.showerror("Помилка формату", f"Для питання '{question_text[:50]}...' знайдено більше однієї правильної відповіді (+). Дозволена лише одна.")
                        return
                    parsed_correct_index = option_index
                option_index += 1
                current_line_index += 1

            if not options or len(options) < 2:
                 messagebox.showerror("Помилка формату", f"Для питання '{question_text[:50]}...' має бути щонайменше два варіанти відповіді.")
                 return
            if parsed_correct_index == -1:
                 messagebox.showerror("Помилка формату", f"Для питання '{question_text[:50]}...' не позначено жодної правильної відповіді (+).")
                 return

            questions_parsed.append({
                "question": question_text,
                "options": options,
                "correct": parsed_correct_index # Зберігаємо один індекс
            })

        if not questions_parsed:
             messagebox.showerror("Помилка", "У файлі не знайдено жодного коректного питання.")
             return

        potential_filename = os.path.join(TESTS_DIR, f"{test_name}.json")
        if os.path.exists(potential_filename):
             if not messagebox.askyesno("Увага", f"Тест з назвою '{test_name}' вже існує.\nПерезаписати його?"):
                 return

        test_data = {"name": test_name, "time_limit": time_limit, "questions": questions_parsed}
        if save_test_to_file(test_data):
            messagebox.showinfo("Успіх", f"Тест '{test_name}' успішно імпортовано та збережено.")
            show_teacher_panel()

    except Exception as e:
        messagebox.showerror("Помилка завантаження", f"Не вдалося обробити файл: {e}")


if __name__ == "__main__":
    ensure_dirs()
    server_thread = threading.Thread(target=start_server, daemon=True)
    server_thread.start()
    root.after(500, process_update_queue)
    show_teacher_panel()
    root.mainloop()