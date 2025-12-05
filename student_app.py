import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import time
import json
import os
import socket
import atexit


# --- Налаштування теми ---
ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")

# --- Налаштування ---
TEACHER_HOST = 'localhost'
TEACHER_PORT = 65432
TESTS_DIR = "tests"
STUDENT_DATA_DIR = "student_data"

# --- Константи для Досягнень ---
# Формат: "ID_BADGE": {"name": "Назва", "points": Бали, "description": "Опис"}
ALL_BADGES_INFO = {
    "PERFECT_TEST": {"name": "Ідеальний результат", "points": 15, "description": "Отримати 100% за будь-який тест."},
    "TIMED_TEST_PASSED": {"name": "Тест у відведений час", "points": 10, "description": "Успішно завершити тест з обмеженням часу, вклавшись у термін."},
    
    "LEVEL_NOVICE": {"name": "Новачок", "points": 5, "description": "Досягти 2-го рівня."},
    "LEVEL_INTERMEDIATE": {"name": "Середній рівень", "points": 10, "description": "Досягти 3-го рівня."},
    "LEVEL_EXPERT": {"name": "Експерт", "points": 15, "description": "Досягти 4-го рівня."}, 
    "LEVEL_PRO": {"name": "Профі", "points": 20, "description": "Досягти 5-го рівня."},    

    "FIRST_TEST_COMPLETED": {"name": "Перший Тест Пройдено", "points": 10, "description": "Вітаємо з проходженням вашого першого тесту!"},
    "FLAWLESS_VICTORY": {"name": "Бездоганна Перемога", "points": 25, "description": "Отримати 100% за тест з першої спроби."},
    "KNOWLEDGE_MARATHON": {"name": "Марафон Знань", "points": 30, "description": "Пройти 3 різних тести з позитивним результатом."},
    "SPRINT_MASTER": {"name": "Майстер Спринту", "points": 20, "description": "Завершити тест з часовим обмеженням, використавши менше половини часу та набравши >80%."},
    "TOP_ACHIEVER": {"name": "Видатний Учень", "points": 35, "description": "Отримати найкращий результат >90% на 2 різних тестах."},
    "BADGE_COLLECTOR": {"name": "Колекціонер Досягнень", "points": 20, "description": "Зібрати 3 будь-які інші досягнення."}
}


# --- Глобальні змінні учня ---
student_name = None
level = 1
points = 0
badges = [] # Список ID отриманих досягнень
tests = []
student_attempts = {}
client_socket = None

root = ctk.CTk()
root.title("Кабінет Учня")
root.geometry("900x700")


# --- Функції для роботи з даними учня ---
def ensure_dirs():
    os.makedirs(TESTS_DIR, exist_ok=True)
    os.makedirs(STUDENT_DATA_DIR, exist_ok=True)

def get_student_data_filename():
    if student_name:
        safe_filename = "".join(c if c.isalnum() else "_" for c in student_name)
        return os.path.join(STUDENT_DATA_DIR, f"{safe_filename}.json")
    return None

def load_student_data():
    global level, points, badges, student_attempts
    filename = get_student_data_filename()
    if filename and os.path.exists(filename):
        try:
            with open(filename, "r", encoding="utf-8") as f:
                data = json.load(f)
                level = data.get("level", 1)
                badges = data.get("badges", []) # Очікуємо список ID
                student_attempts = data.get("attempts", {})
                recalculate_total_points() # Перерахувати бали на основі завантажених даних
        except (json.JSONDecodeError, KeyError, Exception) as e:
            print(f"Помилка завантаження даних учня {student_name}: {e}. Використовуються значення за замовчуванням.")
            reset_student_data() # Це також викличе recalculate і save
    else:
        print(f"Файл даних для {student_name} не знайдено. Створюється новий профіль.")
        reset_student_data() # Це також викличе recalculate і save

def save_student_data():
    filename = get_student_data_filename()
    if filename:
        ensure_dirs()
        data = {
            "name": student_name,
            "level": level,
            "badges": badges, # Список ID
            "attempts": student_attempts
        }
        try:
            with open(filename, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=4)
        except Exception as e:
            print(f"Помилка збереження даних учня {student_name}: {e}")

def reset_student_data():
    global level, points, badges, student_attempts
    level = 1
    badges = []
    student_attempts = {}
    recalculate_total_points() # Оновити points до 0
    save_student_data() # Зберегти порожній профіль

def load_available_tests():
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
                             print(f"Попередження: файл тесту {filename} має некоректну структуру.")
                except json.JSONDecodeError:
                    print(f"Попередження: файл тесту {filename} не є валідним JSON.")
                except Exception as e:
                    print(f"Помилка завантаження файлу тесту {filename}: {e}")
    except FileNotFoundError:
         print(f"Папку {TESTS_DIR} не знайдено.")
    except Exception as e:
        print(f"Помилка завантаження списку тестів: {e}")


# --- Мережева частина (Клієнт) ---
def send_message_to_teacher(message):
    global client_socket
    try:
        if client_socket is None or client_socket._closed:
            client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            client_socket.settimeout(2)
            client_socket.connect((TEACHER_HOST, TEACHER_PORT))
            client_socket.settimeout(None)
        client_socket.sendall(message.encode('utf-8'))
        print(f"Надіслано: {message}")
    except socket.timeout:
        print(f"Помилка: Не вдалося підключитися до вчителя ({TEACHER_HOST}:{TEACHER_PORT}) - таймаут.")
        if client_socket: client_socket.close(); client_socket = None
    except ConnectionRefusedError:
        print(f"Помилка: З'єднання з вчителем ({TEACHER_HOST}:{TEACHER_PORT}) відхилено.")
        if client_socket: client_socket.close(); client_socket = None
    except Exception as e:
        print(f"Помилка надсилання повідомлення '{message}': {e}")
        if client_socket: client_socket.close(); client_socket = None

def notify_login():
    if student_name:
        send_message_to_teacher(f"LOGIN:{student_name}")

def notify_logout():
    global client_socket
    if student_name:
        print("Надсилається повідомлення про вихід...")
        send_message_to_teacher(f"LOGOUT:{student_name}")
    if client_socket:
        client_socket.close()
        print("Сокет клієнта закрито.")

atexit.register(notify_logout)

# --- GUI Функції ---
def clear_window():
    for widget in root.winfo_children():
        widget.destroy()


def show_login_screen():
    clear_window()

    # Центрування контенту
    main_frame = ctk.CTkFrame(root, corner_radius=10)
    main_frame.place(relx=0.5, rely=0.5, anchor="center")

    ctk.CTkLabel(main_frame, text="Вхід в систему", font=("Roboto", 24, "bold")).pack(pady=(20, 10), padx=40)
    ctk.CTkLabel(main_frame, text="Введіть ваше ім'я:", font=("Roboto", 14)).pack(pady=(0, 5))

    entry_name = ctk.CTkEntry(main_frame, width=250, placeholder_text="Ім'я учня")
    entry_name.pack(pady=10)
    entry_name.focus_set()

    def login_action(event=None):
        global student_name
        entered_name = entry_name.get().strip()
        if not entered_name:
            messagebox.showwarning("Вхід", "Ім'я не може бути порожнім!")
            return
        student_name = entered_name
        load_student_data()
        load_available_tests()
        notify_login()
        show_student_profile()

    btn_login = ctk.CTkButton(main_frame, text="Увійти", command=login_action, width=200)
    btn_login.pack(pady=20)

    # Прив'язка Enter
    root.bind('<Return>', login_action)


def show_badge_info(badge_id):
    if badge_id in ALL_BADGES_INFO:
        badge = ALL_BADGES_INFO[badge_id]
        messagebox.showinfo(
            f"Інформація про досягнення",
            f"🏆 {badge['name']} 🏆\n\n"
            f"Опис: {badge['description']}\n\n"
            f"Бали за це досягнення: {badge['points']}"
        )


def show_student_profile():
    clear_window()
    root.unbind('<Return>')

    # --- Header ---
    header_frame = ctk.CTkFrame(root, height=60, corner_radius=0)
    header_frame.pack(fill="x", side="top")

    ctk.CTkLabel(header_frame, text=f"Профіль: {student_name}", font=("Roboto", 20, "bold")).pack(side="left", padx=20,
                                                                                                  pady=10)
    ctk.CTkButton(header_frame, text="🚪 Вийти", command=lambda: [notify_logout(), root.quit()],
                  fg_color="#D32F2F", hover_color="#B71C1C", width=80).pack(side="right", padx=20)

    # --- Stats Bar ---
    stats_frame = ctk.CTkFrame(root, height=50)
    stats_frame.pack(fill="x", padx=10, pady=10)

    ctk.CTkLabel(stats_frame, text=f"Рівень: {level}", font=("Roboto", 16)).pack(side="left", padx=20, pady=10)
    ctk.CTkLabel(stats_frame, text=f"Загальні бали: {points}", font=("Roboto", 16, "bold"), text_color="#1E88E5").pack(
        side="left", padx=20)

    # --- Content Area (Grid) ---
    content_frame = ctk.CTkFrame(root, fg_color="transparent")
    content_frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
    content_frame.columnconfigure(0, weight=1)  # Tests
    content_frame.columnconfigure(1, weight=1)  # Badges

    # --- Badges Section (Right) ---
    badges_container = ctk.CTkFrame(content_frame)
    badges_container.grid(row=0, column=1, sticky="nsew", padx=(5, 0))

    ctk.CTkLabel(badges_container, text="Ваші Досягнення", font=("Roboto", 16, "bold")).pack(pady=10)

    badges_scroll = ctk.CTkScrollableFrame(badges_container, label_text="Колекція")
    badges_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    if not badges:
        ctk.CTkLabel(badges_scroll, text="У вас поки немає досягнень.", text_color="gray").pack(pady=20)
    else:
        # Сортування
        sorted_badge_ids = sorted(badges, key=lambda bid: ALL_BADGES_INFO.get(bid, {}).get("name", bid))
        for badge_id in sorted_badge_ids:
            if badge_id in ALL_BADGES_INFO:
                b_info = ALL_BADGES_INFO[badge_id]
                btn = ctk.CTkButton(
                    badges_scroll,
                    text=f"🏆 {b_info['name']}",
                    command=lambda b=badge_id: show_badge_info(b),
                    fg_color="#FFB300",
                    text_color="black",
                    hover_color="#FFCA28"
                )
                btn.pack(fill="x", pady=5)

    # --- Tests Section (Left) ---
    tests_container = ctk.CTkFrame(content_frame)
    tests_container.grid(row=0, column=0, sticky="nsew", padx=(0, 5))

    header_tests = ctk.CTkFrame(tests_container, fg_color="transparent")
    header_tests.pack(fill="x", pady=10, padx=10)
    ctk.CTkLabel(header_tests, text="Доступні тести", font=("Roboto", 16, "bold")).pack(side="left")
    ctk.CTkButton(header_tests, text="🔄 Оновити", command=show_student_profile, width=80, height=25).pack(side="right")

    tests_scroll = ctk.CTkScrollableFrame(tests_container)
    tests_scroll.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    load_available_tests()

    if not tests:
        ctk.CTkLabel(tests_scroll, text="Тестів поки немає.", text_color="gray").pack(pady=20)
    else:
        for test_data in tests:
            test_name = test_data["name"]
            attempt_info = student_attempts.get(test_name, {"attempts": [], "best_score": 0})
            attempts_list = attempt_info.get("attempts", [])
            num_attempts = len(attempts_list)
            best_score = attempt_info.get("best_score", 0)

            # Картка тесту
            card = ctk.CTkFrame(tests_scroll, border_width=1, border_color="gray")
            card.pack(fill="x", pady=5)

            # Інформація
            info_frame = ctk.CTkFrame(card, fg_color="transparent")
            info_frame.pack(side="left", fill="both", expand=True, padx=10, pady=5)

            ctk.CTkLabel(info_frame, text=test_name, font=("Roboto", 14, "bold")).pack(anchor="w")

            details_text = f"Спроб: {num_attempts}/2"
            if num_attempts > 0:
                details_text += f" | Найкращий: {best_score}%"
            ctk.CTkLabel(info_frame, text=details_text, font=("Roboto", 12), text_color="gray").pack(anchor="w")

            # Кнопка дії
            btn_frame = ctk.CTkFrame(card, fg_color="transparent")
            btn_frame.pack(side="right", padx=10)

            if num_attempts >= 2:
                ctk.CTkLabel(btn_frame, text="Завершено", text_color="#EF5350").pack()
            else:
                ctk.CTkButton(btn_frame, text="Пройти", width=80,
                              command=lambda t=test_data: start_test_gui(t)).pack()


def recalculate_total_points():
    """Перераховує загальну кількість балів на основі найкращих спроб з тестів ТА балів за досягнення."""
    global points
    test_scores_total = 0
    for test_name_key, attempt_info in student_attempts.items(): # Уникаємо конфлікту імен
        test_scores_total += attempt_info.get("best_score", 0)

    badge_points_total = 0
    for badge_id in badges:
        if badge_id in ALL_BADGES_INFO:
            badge_points_total += ALL_BADGES_INFO[badge_id]["points"]
        else:
            print(f"Увага: не знайдено інформацію для badge_id '{badge_id}' в ALL_BADGES_INFO.")


    points = test_scores_total + badge_points_total


def check_and_award_badge(badge_id_to_award):
    global badges
    if badge_id_to_award not in badges and badge_id_to_award in ALL_BADGES_INFO:
        badges.append(badge_id_to_award)
        return True
    return False


def check_level_up(show_message_on_level_up=True):
    global level
    initial_level = level
    newly_earned_level_badges_ids = []

    required_points_for_level = {1: 0, 2: 100, 3: 300, 4: 600, 5: 1000}

    level_changed_in_loop = False
    while True:
        next_level_candidate = level + 1
        if next_level_candidate in required_points_for_level and points >= required_points_for_level[
            next_level_candidate]:
            level = next_level_candidate
            level_changed_in_loop = True

            level_badge_id_candidate = None
            if level == 2:
                level_badge_id_candidate = "LEVEL_NOVICE"
            elif level == 3:
                level_badge_id_candidate = "LEVEL_INTERMEDIATE"
            elif level == 4:
                level_badge_id_candidate = "LEVEL_EXPERT"
            elif level == 5:
                level_badge_id_candidate = "LEVEL_PRO"

            if level_badge_id_candidate:
                if check_and_award_badge(level_badge_id_candidate):
                    newly_earned_level_badges_ids.append(level_badge_id_candidate)
        else:
            break

    level_up_achieved = (level > initial_level)

    if level_changed_in_loop or newly_earned_level_badges_ids:
        recalculate_total_points()
        save_student_data()

    if level_up_achieved and show_message_on_level_up:
        msg = f"🎉 Вітаємо! Ви досягли Рівня {level}!"
        for badge_id in newly_earned_level_badges_ids:
            if badge_id in ALL_BADGES_INFO:
                b_info = ALL_BADGES_INFO[badge_id]
                msg += f"\n   Досягнення: {b_info['name']} (+{b_info['points']} балів)!"
        msg += f"\n   Загальні бали: {points}"
        messagebox.showinfo("Підвищення рівня!", msg)

    return {"achieved": level_up_achieved, "new_badges_ids": newly_earned_level_badges_ids}


def start_test_gui(test_data):
    test_name = test_data["name"]
    questions = test_data["questions"]
    time_limit_minutes = test_data.get("time_limit", 0)

    # Перевірка спроб
    attempt_info = student_attempts.get(test_name, {"attempts": [], "best_score": 0})
    if len(attempt_info.get("attempts", [])) >= 2:
        messagebox.showinfo("Обмеження", "Ви вже вичерпали усі спроби для цього тесту.")
        return

    # Змінні тесту
    current_q_index = [0]
    user_answers = []
    start_time = time.time()
    time_limit_seconds = time_limit_minutes * 60

    # Створення вікна тесту (CTkToplevel)
    test_window = ctk.CTkToplevel(root)
    test_window.title(f"Тест: {test_name}")
    test_window.geometry("800x600")
    test_window.grab_set()  # Модальне вікно
    test_window.focus()

    # Таймер
    timer_label_var = tk.StringVar(value="00:00")
    test_finished_flag = [False]

    def update_timer():
        if test_finished_flag[0] or not test_window.winfo_exists(): return

        elapsed_time = time.time() - start_time
        if time_limit_seconds > 0:
            remaining_time = int(time_limit_seconds - elapsed_time)
            if remaining_time > 0:
                minutes, seconds = divmod(remaining_time, 60)
                timer_label_var.set(f"Залишилось: {minutes}:{seconds:02d}")
                test_window.after(1000, update_timer)
            else:
                timer_label_var.set("Час вийшов!")
                finish_test(time_expired=True)
        else:
            elapsed_int = int(elapsed_time)
            minutes, seconds = divmod(elapsed_int, 60)
            timer_label_var.set(f"Час: {minutes}:{seconds:02d}")
            test_window.after(1000, update_timer)

    def finish_test(time_expired=False):
        if test_finished_flag[0]: return
        test_finished_flag[0] = True

        # Закриваємо вікно тесту
        test_window.destroy()

        correct_count = 0
        total_questions = len(questions)

        # Доповнюємо відповіді, якщо час вийшов
        while len(user_answers) < total_questions:
            user_answers.append(-1)

        for i, user_ans_index in enumerate(user_answers):
            if i < total_questions:
                correct_ans_index = questions[i]["correct"]
                if user_ans_index == correct_ans_index:
                    correct_count += 1

        score = 0
        if total_questions > 0:
            score = round((correct_count / total_questions) * 100)
        elif not questions and not user_answers:
            score = 100

        time_taken = time.time() - start_time
        on_time = True
        time_penalty = False

        if time_limit_seconds > 0:
            if time_taken > time_limit_seconds or time_expired:
                on_time = False
                if time_expired:
                    time_penalty = True
                    score = round(score * 0.7)

        # Оновлення даних
        attempt_info = student_attempts.get(test_name, {"attempts": [], "best_score": 0})
        current_attempts = attempt_info.get("attempts", [])
        current_attempts.append(score)
        best_score = max(attempt_info.get("best_score", 0), score)
        student_attempts[test_name] = {"attempts": current_attempts[:2], "best_score": best_score}

        # --- Логіка Бейджів (Збережено з оригіналу) ---
        test_related_newly_awarded_ids = []

        if score == 100:
            if check_and_award_badge("PERFECT_TEST"): test_related_newly_awarded_ids.append("PERFECT_TEST")
        if time_limit_seconds > 0 and on_time:
            if check_and_award_badge("TIMED_TEST_PASSED"): test_related_newly_awarded_ids.append("TIMED_TEST_PASSED")

        # FIRST_TEST_COMPLETED
        prev_total_completed_attempts = 0
        for t_name_iter, att_info_iter in student_attempts.items():
            num_prev = len(att_info_iter.get("attempts", []))
            if t_name_iter == test_name:
                prev_total_completed_attempts += max(0, num_prev - 1)
            else:
                prev_total_completed_attempts += num_prev

        if prev_total_completed_attempts == 0:
            if check_and_award_badge("FIRST_TEST_COMPLETED"): test_related_newly_awarded_ids.append(
                "FIRST_TEST_COMPLETED")

        if score == 100 and len(current_attempts) == 1:
            if check_and_award_badge("FLAWLESS_VICTORY"): test_related_newly_awarded_ids.append("FLAWLESS_VICTORY")

        # KNOWLEDGE_MARATHON
        unique_tests_passed_count = 0
        for t_name_iter, att_info_iter in student_attempts.items():
            if any(s > 0 for s in att_info_iter.get("attempts", [])):
                unique_tests_passed_count += 1
        if unique_tests_passed_count >= 3:
            if check_and_award_badge("KNOWLEDGE_MARATHON"): test_related_newly_awarded_ids.append("KNOWLEDGE_MARATHON")

        # SPRINT_MASTER
        if time_limit_seconds > 0 and on_time and (time_taken < time_limit_seconds / 2) and score > 80:
            if check_and_award_badge("SPRINT_MASTER"): test_related_newly_awarded_ids.append("SPRINT_MASTER")

        # TOP_ACHIEVER
        count_high_score_tests = sum(
            1 for att_info_iter in student_attempts.values() if att_info_iter.get("best_score", 0) > 90)
        if count_high_score_tests >= 2:
            if check_and_award_badge("TOP_ACHIEVER"): test_related_newly_awarded_ids.append("TOP_ACHIEVER")

        # BADGE_COLLECTOR
        badge_collector_newly_awarded_id = None
        current_num_badges_excluding_collector = len([b_id for b_id in badges if b_id != "BADGE_COLLECTOR"])
        if current_num_badges_excluding_collector >= 3:
            if check_and_award_badge("BADGE_COLLECTOR"):
                badge_collector_newly_awarded_id = "BADGE_COLLECTOR"

        recalculate_total_points()
        save_student_data()

        level_up_data = check_level_up(show_message_on_level_up=True)

        # Формування повідомлення
        result_msg = f"Тест '{test_name}' завершено!\n\n"
        result_msg += f"Правильних відповідей: {correct_count} з {total_questions}\n"
        result_msg += f"Ваш результат за цю спробу: {score}%"
        if time_penalty:
            result_msg += " (Бал знижено на 30% через вичерпання часу)\n"
        else:
            result_msg += "\n"
        if not on_time and time_limit_seconds > 0 and not time_expired:
            result_msg += "(Пройдено після завершення відведеного часу)\n"
        result_msg += f"Ваш найкращий результат по цьому тесту: {best_score}%\n"
        result_msg += f"Кількість спроб: {len(current_attempts)}/2\n"

        if test_related_newly_awarded_ids:
            result_msg += "\n\n🎉 Нові досягнення в цьому тесті:"
            for badge_id in test_related_newly_awarded_ids:
                if badge_id in ALL_BADGES_INFO:
                    b_info = ALL_BADGES_INFO[badge_id]
                    result_msg += f"\n- {b_info['name']} (+{b_info['points']} балів)"

        result_msg += f"\n\nПоточні загальні бали: {points}"
        messagebox.showinfo("Результат тесту", result_msg)

        if badge_collector_newly_awarded_id and badge_collector_newly_awarded_id not in level_up_data["new_badges_ids"]:
            b_info = ALL_BADGES_INFO[badge_collector_newly_awarded_id]
            messagebox.showinfo("Нове досягнення!",
                                f"🏆 Ви отримали досягнення: {b_info['name']}!\n\n"
                                f"{b_info['description']}\n"
                                f"Це додало вам {b_info['points']} балів.\n"
                                f"Загальні бали: {points}")

        show_student_profile()

    def show_question_gui():
        # Очищення фрейму контенту
        for widget in test_window.winfo_children():
            widget.destroy()

        if current_q_index[0] >= len(questions):
            finish_test()
            return

        q_data = questions[current_q_index[0]]
        question_text = q_data["question"]
        options = q_data["options"]

        # Header тесту
        header = ctk.CTkFrame(test_window, fg_color="transparent")
        header.pack(fill="x", padx=20, pady=10)

        ctk.CTkLabel(header, text=f"Питання {current_q_index[0] + 1}/{len(questions)}",
                     font=("Roboto", 16, "bold")).pack(side="left")
        ctk.CTkLabel(header, textvariable=timer_label_var, font=("Roboto", 16, "bold"), text_color="#E53935").pack(
            side="right")

        # Текст питання
        q_frame = ctk.CTkFrame(test_window)
        q_frame.pack(fill="both", expand=True, padx=20, pady=10)

        q_textbox = ctk.CTkTextbox(q_frame, font=("Roboto", 18), wrap="word", height=100)
        q_textbox.pack(fill="x", padx=10, pady=10)
        q_textbox.insert("0.0", question_text)
        q_textbox.configure(state="disabled")  # Read-only

        # Варіанти відповідей
        opts_frame = ctk.CTkFrame(q_frame, fg_color="transparent")
        opts_frame.pack(fill="both", expand=True, padx=10, pady=10)

        selected_option = tk.IntVar(value=-1)

        for i, opt_text in enumerate(options):
            rb = ctk.CTkRadioButton(opts_frame, text=opt_text, variable=selected_option, value=i, font=("Roboto", 14))
            rb.pack(anchor="w", pady=5)

        def submit_answer():
            chosen_index = selected_option.get()
            if chosen_index == -1:
                messagebox.showwarning("Увага", "Будь ласка, оберіть варіант відповіді.", parent=test_window)
                return
            user_answers.append(chosen_index)
            current_q_index[0] += 1
            show_question_gui()

        ctk.CTkButton(test_window, text="Далі ➡", command=submit_answer, height=40, font=("Roboto", 16, "bold")).pack(
            fill="x", padx=40, pady=20)

    # Запуск
    update_timer()
    show_question_gui()


# --- Запуск програми Учня ---
if __name__ == "__main__":
    ensure_dirs()
    show_login_screen()
    root.mainloop()