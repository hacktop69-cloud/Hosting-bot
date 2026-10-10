#!/usr/bin/env python3
import os
import sys
import time
import signal
import shutil
import subprocess
import zipfile
import html
from pathlib import Path

# --- CONFIG - এখন থেকে ENV থেকে নিবে ---
# -- CONFIG - ভিতরে বসানো --
BOT_TOKEN = "7896898321:AAGBTny5mMyVB0QeqbBQlemX95u-0ZFjpig"
ADMIN_ID = 7233128595

try:
    import telebot
    from telebot import types
except ImportError:
    subprocess.run([sys.executable, "-m", "pip", "install", "pyTelegramBotAPI"], check=False)
    import telebot
    from telebot import types

BASE = Path.home() / "python_bots"
LOG_DIR = BASE / ".logs"
BASE.mkdir(parents=True, exist_ok=True)
LOG_DIR.mkdir(parents=True, exist_ok=True)

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
processes = {}
ALLOWED_RUN = {".py", ".js"}
ALLOWED_UPLOAD = {".py", ".js", ".zip"}

def is_admin(message):
    return message.from_user and message.from_user.id == ADMIN_ID

def safe_name(name):
    return Path(name).name

def log_file(name):
    return LOG_DIR / (safe_name(name) + ".log")

def get_command(name):
    path = (BASE / safe_name(name)).resolve()
    if BASE.resolve() not in path.parents and BASE.resolve()!= path.parent:
        if BASE.resolve() not in path.parents:
            pass
    if not path.is_file():
        return None
    if path.suffix.lower() == ".py":
        return [sys.executable, "-u", str(path)]
    if path.suffix.lower() == ".js":
        node = shutil.which("node") or shutil.which("nodejs")
        if not node:
            return None
        return [node, str(path)]
    return None

def auto_install_deps(file_path: Path):
    # যদি.py ফাইল হয়, ভিতরে import দেখে pip install করবে
    try:
        text = file_path.read_text(encoding="utf-8", errors="ignore")
        # common libs auto install
        if "import requests" in text or "from requests" in text:
            subprocess.run([sys.executable, "-m", "pip", "install", "requests"], check=False)
        if "import aiohttp" in text:
            subprocess.run([sys.executable, "-m", "pip", "install", "aiohttp"], check=False)
    except:
        pass

def start_bot_file(name):
    name = safe_name(name)
    old = processes.get(name)
    if old and old.poll() is None:
        return f"⚠️ <b>{name}</b> ইতিমধ্যে চলছে।"
    command = get_command(name)
    if not command:
        return "❌ ফাইল পাওয়া যায়নি অথবা Node.js ইন্সটল নেই।"

    auto_install_deps(BASE / name)
    logfile = log_file(name)
    try:
        with logfile.open("a", encoding="utf-8") as f:
            f.write(f"\n===== START {time.ctime()} =====\n")
            process = subprocess.Popen(command, cwd=str(BASE), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
        processes[name] = process
        return f"🟢 <b>{name}</b> চালু হয়েছে। PID: <code>{process.pid}</code>"
    except Exception as e:
        return f"❌ Start error: <code>{html.escape(str(e))}</code>"

def stop_bot_file(name):
    name = safe_name(name)
    process = processes.get(name)
    if not process or process.poll() is not None:
        return f"⚪ <b>{name}</b> চলছে না।"
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
    except Exception:
        try: process.terminate()
        except: pass
    return f"🛑 <b>{name}</b> বন্ধ করা হয়েছে।"

def restart_bot_file(name):
    stop_bot_file(name)
    time.sleep(1)
    return start_bot_file(name)

def read_logs(name):
    path = log_file(name)
    if not path.exists(): return "📭 কোনো Log পাওয়া যায়নি।"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return "\n".join(lines[-80:])[-3800:] or "📭 Log খালি।"

def running_status():
    result = []
    for name, process in list(processes.items()):
        if process.poll() is None:
            result.append(f"🟢 {name} — PID <code>{process.pid}</code>")
        else:
            result.append(f"⚪ {name} — STOPPED")
    return "\n".join(result) if result else "📭 কোনো প্রসেস চলছে না।"

def file_list():
    result = []
    for path in sorted(BASE.iterdir()):
        if path.name.startswith("."): continue
        if path.is_file(): result.append(f"📄 {path.name}")
        elif path.is_dir(): result.append(f"📁 {path.name}/")
    return "\n".join(result) if result else "📭 কোনো ফাইল নেই।"

def main_keyboard():
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True)
    keyboard.row("📂 Files", "🟢 Running")
    keyboard.row("📤 Upload", "▶️ Run")
    keyboard.row("🔄 Restart", "🛑 Stop")
    keyboard.row("📋 Logs", "🛑 Stop All")
    keyboard.row("💻 Shell Command", "ℹ️ Status")
    return keyboard

def file_keyboard(action):
    keyboard = types.InlineKeyboardMarkup()
    for path in sorted(BASE.iterdir()):
        if path.is_file() and path.suffix.lower() in ALLOWED_RUN:
            keyboard.add(types.InlineKeyboardButton(path.name, callback_data=f"{action}:{path.name}"[:64]))
    return keyboard

@bot.message_handler(commands=["start", "menu"])
def start_command(message):
    if not is_admin(message): return
    bot.send_message(message.chat.id, "🛠 <b>Remote Bot Manager - FIXED</b>\nReady. Env mode active.", reply_markup=main_keyboard())

@bot.message_handler(content_types=["document"])
def upload_document(message):
    if not is_admin(message): return
    filename = safe_name(message.document.file_name or "")
    extension = Path(filename).suffix.lower()
    if extension not in ALLOWED_UPLOAD:
        bot.reply_to(message, "❌ শুধু.py,.js অথবা.zip")
        return
    file_info = bot.get_file(message.document.file_id)
    data = bot.download_file(file_info.file_path)
    destination = BASE / filename
    destination.write_bytes(data)
    if extension == ".zip":
        try:
            with zipfile.ZipFile(destination) as archive: archive.extractall(BASE)
            destination.unlink(missing_ok=True)
            bot.reply_to(message, "✅ ZIP এক্সট্র্যাক্ট সম্পন্ন।", reply_markup=main_keyboard())
        except Exception as error:
            bot.reply_to(message, f"❌ ZIP error: {error}")
    else:
        bot.reply_to(message, f"✅ <code>{filename}</code> আপলোড হয়েছে।", reply_markup=main_keyboard())

@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    if call.from_user.id!= ADMIN_ID: return
    try: action, name = call.data.split(":", 1)
    except ValueError: return
    if action == "run": result = start_bot_file(name)
    elif action == "stop": result = stop_bot_file(name)
    elif action == "restart": result = restart_bot_file(name)
    elif action == "logs": result = f"<pre>{html.escape(read_logs(name))}</pre>"
    else: result = "Unknown"
    bot.answer_callback_query(call.id)
    bot.send_message(call.message.chat.id, result)

@bot.message_handler(func=lambda m: is_admin(m) and m.text == "📂 Files")
def button_files(message): bot.send_message(message.chat.id, file_list())
@bot.message_handler(func=lambda m: is_admin(m) and m.text == "🟢 Running")
def button_running(message): bot.send_message(message.chat.id, running_status())
@bot.message_handler(func=lambda m: is_admin(m) and m.text == "📤 Upload")
def button_upload(message): bot.send_message(message.chat.id, "📤 এখন.py,.js অথবা.zip পাঠান।")
@bot.message_handler(func=lambda m: is_admin(m) and m.text == "▶️ Run")
def button_run(message): bot.send_message(message.chat.id, "▶️ Run করবেন?", reply_markup=file_keyboard("run"))
@bot.message_handler(func=lambda m: is_admin(m) and m.text == "🔄 Restart")
def button_restart(message): bot.send_message(message.chat.id, "🔄 Restart করবেন?", reply_markup=file_keyboard("restart"))
@bot.message_handler(func=lambda m: is_admin(m) and m.text == "🛑 Stop")
def button_stop(message): bot.send_message(message.chat.id, "🛑 Stop করবেন?", reply_markup=file_keyboard("stop"))
@bot.message_handler(func=lambda m: is_admin(m) and m.text == "📋 Logs")
def button_logs(message): bot.send_message(message.chat.id, "📋 Logs দেখবেন?", reply_markup=file_keyboard("logs"))
@bot.message_handler(func=lambda m: is_admin(m) and m.text == "🛑 Stop All")
def button_stop_all(message):
    count = 0
    for name, process in list(processes.items()):
        if process.poll() is None: stop_bot_file(name); count+=1
    bot.send_message(message.chat.id, f"🛑 {count}টি বন্ধ করা হয়েছে।")

user_state = {}
@bot.message_handler(func=lambda m: is_admin(m) and m.text == "💻 Shell Command")
def button_shell(message):
    user_state[message.chat.id] = "awaiting_shell"
    bot.send_message(message.chat.id, "💻 Shell মোড: কমান্ড লিখুন (যেমন: pip install requests)")
@bot.message_handler(func=lambda m: is_admin(m) and user_state.get(m.chat.id) == "awaiting_shell")
def handle_shell_input(message):
    user_state.pop(message.chat.id, None)
    execute_shell(message.chat.id, message.text.strip())

def execute_shell(chat_id, cmd):
    if not cmd: bot.send_message(chat_id, "❌ কমান্ড খালি"); return
    bot.send_message(chat_id, f"⏳ রান হচ্ছে: <code>{html.escape(cmd)}</code>...")
    try:
        result = subprocess.run(cmd, shell=True, cwd=str(BASE), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
        output = result.stdout[-3500:] or "⚠️ সফল"
        bot.send_message(chat_id, f"✅ <b>আউটপুট:</b>\n<pre>{html.escape(output)}</pre>")
    except Exception as e:
        bot.send_message(chat_id, f"❌ ত্রুটি: <code>{html.escape(str(e))}</code>")

@bot.message_handler(func=lambda m: is_admin(m) and m.text == "ℹ️ Status")
def button_status(message):
    bot.send_message(message.chat.id, f"🖥 <b>Status</b>\nNode: <code>{shutil.which('node') or 'NOT FOUND'}</code>\nPython: <code>{sys.executable}</code>\n\n"+running_status())

print("Remote Bot Manager FIXED started.", flush=True)
bot.infinity_polling(skip_pending=True, timeout=30, long_polling_timeout=30)