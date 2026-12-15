import os, re, io, json, time, sqlite3, zipfile, shutil, logging, threading, subprocess
from pathlib import Path, PurePosixPath
from datetime import datetime, timedelta, timezone
import telebot
from telebot import types
import docker
from docker.errors import DockerException, NotFound, APIError

TOKEN=os.getenv("BOT_TOKEN","").strip()
ADMINS={int(x) for x in os.getenv("ADMIN_IDS","7233128595").split(",") if x.strip().isdigit()}
DATA=Path(os.getenv("DATA_DIR","/data")); WORK=DATA/"workspaces"; HOST_WORK=Path(os.getenv("HOST_WORK_DIR","/opt/nex-host/data/workspaces")); DB=DATA/"nexhost.sqlite3"
WORK.mkdir(parents=True,exist_ok=True)
logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
log=logging.getLogger("nexhost")
bot=telebot.TeleBot(TOKEN,parse_mode="HTML") if TOKEN else None
PLANS={"free":("Free",20,100,1,3),"30":("Starter",70,250,1,30),"100":("Pro",250,1024,5,30)}
IMAGE=os.getenv("SANDBOX_IMAGE","nexhost-sandbox:latest")
SUPPORT="@Naeem_mobs"
db_lock=threading.RLock()
def now(): return datetime.now(timezone.utc)
def stamp(): return now().isoformat()
def db():
 c=sqlite3.connect(DB,timeout=30); c.row_factory=sqlite3.Row; return c
def init():
 with db_lock,db() as c:
  c.executescript("""
  CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT,plan TEXT DEFAULT 'free',expires TEXT,created TEXT);
  CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,name TEXT,path TEXT,size INTEGER,created TEXT,status TEXT DEFAULT 'stored');
  CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,plan TEXT,trx TEXT,status TEXT DEFAULT 'pending',created TEXT);
  CREATE TABLE IF NOT EXISTS referrals(referrer INTEGER,referred INTEGER UNIQUE,created TEXT);
  CREATE TABLE IF NOT EXISTS packages(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,name TEXT,status TEXT DEFAULT 'installed',created TEXT);
  """)
def is_admin(uid): return uid in ADMINS
def ensure(u,ref=None):
 with db_lock,db() as c:
  if c.execute("SELECT id FROM users WHERE id=?",(u.id,)).fetchone(): return
  c.execute("INSERT INTO users(id,username,plan,expires,created) VALUES(?,?,?,?,?)",(u.id,u.username or "","free",(now()+timedelta(days=3)).isoformat(),stamp()))
  if ref and ref!=u.id and c.execute("SELECT id FROM users WHERE id=?",(ref,)).fetchone():
   cur=c.execute("INSERT OR IGNORE INTO referrals VALUES(?,?,?)",(ref,u.id,stamp()))
   if cur.rowcount:
    row=c.execute("SELECT expires FROM users WHERE id=?",(ref,)).fetchone()
    exp=datetime.fromisoformat(row["expires"])
    c.execute("UPDATE users SET expires=? WHERE id=?",(max(now(),exp)+timedelta(days=3),ref))
def user(uid):
 with db() as c: return c.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
def plan_for(uid):
 r=user(uid)
 if not r: return PLANS["free"]
 try:
  if datetime.fromisoformat(r["expires"])<now(): return PLANS["free"]
 except Exception: pass
 return PLANS.get(r["plan"],PLANS["free"])
def menu(uid):
 k=types.ReplyKeyboardMarkup(resize_keyboard=True)
 k.row(types.KeyboardButton("📤 Upload File"),types.KeyboardButton("📁 Check Files"))
 k.row(types.KeyboardButton("💎 Buy Premium"),types.KeyboardButton("👤 My Account"))
 k.row(types.KeyboardButton("🖥 Server Status"),types.KeyboardButton("🎁 Refer & Earn"))
 k.row(types.KeyboardButton("📦 Install Packages"),types.KeyboardButton("☎️ Contact Support"))
 if is_admin(uid): k.row(types.KeyboardButton("🛠 Admin Panel"))
 return k
def client():
 return docker.from_env(timeout=15)
def limits(uid):
 p=plan_for(uid); return p[1],p[3]
def box_name(uid): return "nexhost-u"+str(uid)
def workspace(uid):
 p=WORK/str(uid); p.mkdir(parents=True,exist_ok=True); return p
def get_box(uid,create=True):
 d=client()
 try:
  existing=d.containers.get(box_name(uid))
  if create and existing.status!="running": existing.start()
  return existing
 except NotFound:
  if not create: return None
  ram,slots=limits(uid); mem=max(20,ram)*1024*1024
  return d.containers.run(IMAGE,["sh","-lc","while :; do sleep 3600; done"],name=box_name(uid),detach=True,
   working_dir="/home/user",volumes={str(HOST_WORK/str(uid)):{"bind":"/home/user","mode":"rw"}},
   mem_limit=mem,memswap_limit=mem, nano_cpus=500000000, pids_limit=128,
   network_mode="bridge",cap_drop=["ALL"],security_opt=["no-new-privileges:true"],
   read_only=False,tmpfs={"/tmp":"rw,noexec,nosuid,size=64m"},restart_policy={"Name":"unless-stopped"})
BLOCKED_TERMS=("nginx","caddy","traefik","cloudflared","frp","localtunnel","ngrok","filebrowser","nextcloud","owncloud","minio","s3fs","docker","podman","kubernetes","hosting-bot","bot-manager","file-hosting","adult-bot","porn-bot","xxx-bot","pornhub","xvideos")
BLOCKED_COMMANDS=(r"\b(docker|podman|kubectl|systemctl|service|mount|umount|iptables|ufw)\b",)

def policy_check(command):
 low=command.lower()
 if any(re.search(p,low) for p in BLOCKED_COMMANDS): return "❌ এই system/hosting-control command অনুমোদিত নয়।"
 if any(term in low for term in BLOCKED_TERMS): return "❌ এই package/service NEX HOST-এর নিরাপত্তা ও ব্যবসায়িক নীতিতে নিষিদ্ধ। সাধারণ বৈধ Bot-এর জন্য অনুমোদিত package ব্যবহার করুন।"
 if re.search(r"(curl|wget).{0,100}(\|\s*sh|\|\s*bash)",low): return "❌ Remote script download করে execute করা নিষিদ্ধ।"
 return None

def disk_used(uid):
 p=WORK/str(uid)
 if not p.exists(): return 0
 total=0
 for x in p.rglob("*"):
  try:
   if x.is_file(): total+=x.stat().st_size
  except OSError: pass
 return total

def run_cmd(uid,command,timeout=35):
 if len(command)>1500: return "❌ Command 1500 characters-এর বেশি হতে পারবে না।"
 denied=policy_check(command)
 if denied: return denied
 c=get_box(uid)
 res=c.exec_run(["sh","-lc",command],workdir="/home/user",demux=True,stdout=True,stderr=True)
 out=(res.output or (b"",b""))
 if isinstance(out,tuple): text=(out[0] or b"").decode(errors="replace")+(out[1] or b"").decode(errors="replace")
 else: text=out.decode(errors="replace")
 return (text or "(কোনো output নেই)")[-3500:]
def inspect_upload(name,data):
 low=name.lower()
 if any(x in low for x in ("hosting","filehost","file_host","botmanager","bot_manager","adult","porn","xxx")):
  raise ValueError("এই ধরনের Hosting/Adult project NEX HOST-এ নিষিদ্ধ।")
 sample=data[:2_000_000].decode("utf-8",errors="ignore").lower()
 forbidden=("cloudflared","ngrok","filebrowser","nextcloud","owncloud","minio","hosting panel","file hosting","bot manager","adult bot","porn bot","xxx bot","pornhub","xvideos")
 if any(x in sample for x in forbidden):
  raise ValueError("এই ফাইলে নিষিদ্ধ Hosting/Panel/Adult service package বা pattern পাওয়া গেছে।")

def safe_extract(zf,dest,max_total=100*1024*1024):
 root=dest.resolve(); total=0
 for item in zf.infolist():
  total+=item.file_size
  if total>max_total: raise ValueError("ZIP expanded size exceeds your storage plan")
  p=PurePosixPath(item.filename)
  if p.is_absolute() or ".." in p.parts: raise ValueError("Unsafe ZIP path")
  target=(dest/str(p)).resolve()
  if root not in target.parents and target!=root: raise ValueError("Unsafe ZIP path")
  if item.file_size>50*1024*1024: raise ValueError("ZIP entry too large")
 zf.extractall(dest)
def file_rows(uid):
 with db() as c: return c.execute("SELECT * FROM files WHERE user_id=? ORDER BY id DESC",(uid,)).fetchall()
def storage_used(uid):
 with db() as c: return c.execute("SELECT COALESCE(SUM(size),0) n FROM files WHERE user_id=?",(uid,)).fetchone()["n"]
def send_long(chat,text):
 for i in range(0,len(text),3900): bot.send_message(chat,text[i:i+3900])
@bot.message_handler(commands=["start"])
def start(m):
 ref=None
 if len(m.text.split())>1:
  try: ref=int(m.text.split()[1])
  except: pass
 ensure(m.from_user,ref)
 bot.send_message(m.chat.id,"👋 <b>Welcome to NEX HOST</b>\nআপনার আলাদা Sandbox প্রস্তুত করুন। Menu থেকে শুরু করুন।",reply_markup=menu(m.from_user.id))
@bot.message_handler(commands=["admin"])
def admin_cmd(m):
 if is_admin(m.from_user.id): admin_panel(m)
@bot.message_handler(commands=["grant"])
def grant(m):
 if not is_admin(m.from_user.id): return
 a=m.text.split()
 if len(a)!=3 or a[2] not in PLANS: return bot.reply_to(m,"ব্যবহার: /grant USER_ID free|30|100")
 with db() as c: c.execute("UPDATE users SET plan=?,expires=? WHERE id=?",(a[2],(now()+timedelta(days=PLANS[a[2]][4])).isoformat(),int(a[1])))
 bot.reply_to(m,"✅ Plan update করা হয়েছে।")
@bot.message_handler(commands=["stop"])
def stop_command(m):
 try:
  c=get_box(m.from_user.id,create=False)
  if not c: return bot.reply_to(m,"Sandbox চালু নেই।")
  c.stop(timeout=5); bot.reply_to(m,"⏹ Sandbox stopped.")
 except Exception as e: bot.reply_to(m,"❌ "+str(e)[:300])
@bot.message_handler(commands=["restart"])
def restart_command(m):
 try:
  c=get_box(m.from_user.id)
  c.restart(timeout=5); bot.reply_to(m,"🔄 Sandbox restarted.")
 except Exception as e: bot.reply_to(m,"❌ "+str(e)[:300])
@bot.message_handler(commands=["logs"])
def logs_command(m):
 try:
  c=get_box(m.from_user.id,create=False)
  if not c: return bot.reply_to(m,"Sandbox চালু নেই।")
  result=c.exec_run(["sh","-lc","tail -n 80 /home/user/app.log 2>/dev/null || echo 'No app.log yet'"],workdir="/home/user")
  bot.reply_to(m,(result.output or b"No logs").decode(errors="replace")[-3500:])
 except Exception as e: bot.reply_to(m,"❌ "+str(e)[:300])
@bot.message_handler(commands=["exec"])
def exec_command(m):
 ensure(m.from_user)
 cmd=m.text.partition(" ")[2].strip()
 if not cmd: return bot.reply_to(m,"ব্যবহার: /exec ls -la\nযেকোনো shell command আপনার নিজের Sandbox-এ চলবে।")
 try: send_long(m.chat.id,run_cmd(m.from_user.id,cmd))
 except Exception as e: bot.reply_to(m,"❌ Sandbox error: "+str(e)[:500])
@bot.message_handler(func=lambda m: m.text=="🛠 Admin Panel")
def admin_menu(m): admin_panel(m)
def admin_panel(m):
 if not is_admin(m.from_user.id): return
 with db() as c:
  u=c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
  f=c.execute("SELECT COUNT(*) n FROM files").fetchone()["n"]
  p=c.execute("SELECT COUNT(*) n FROM payments WHERE status='pending'").fetchone()["n"]
  rows=c.execute("SELECT id,user_id,name,size,created FROM files ORDER BY id DESC LIMIT 30").fetchall()
  pays=c.execute("SELECT * FROM payments WHERE status='pending' ORDER BY id DESC LIMIT 10").fetchall()
 bot.send_message(m.chat.id,f"🛠 <b>NEX HOST ADMIN</b>\nUsers: {u}\nFiles: {f}\nPending payments: {p}\n\nRecent files:")
 for x in rows:
  bot.send_message(m.chat.id,f"#{x['id']} | UID {x['user_id']} | {x['name']} | {x['size']} bytes | {x['created']}")
 for x in pays:
  kb=types.InlineKeyboardMarkup().row(types.InlineKeyboardButton("Approve",callback_data=f"approve:{x['id']}"),types.InlineKeyboardButton("Reject",callback_data=f"reject:{x['id']}"))
  bot.send_message(m.chat.id,f"Payment #{x['id']} UID={x['user_id']} plan={x['plan']} TRX={x['trx']}",reply_markup=kb)
@bot.callback_query_handler(func=lambda q: True)
def callbacks(q):
 d=q.data or ""
 if d.startswith("buy:"):
  plan=d.split(":")[1]
  if plan not in ("30","100"): return bot.answer_callback_query(q.id,"Invalid plan")
  bot.answer_callback_query(q.id)
  bot.send_message(q.message.chat.id,"bKash/Nagad-এ পেমেন্ট করে লিখুন: <code>TRX YOUR_TRANSACTION_ID</code>\\nSupport: "+SUPPORT)
  bot.register_next_step_handler_by_chat_id(q.message.chat.id,lambda m: payment_step(m,plan))
  return
 if d.startswith("approve:") or d.startswith("reject:"):
  if not is_admin(q.from_user.id): return bot.answer_callback_query(q.id,"Admin only")
  pid=int(d.split(":")[1])
  with db() as c:
   pay=c.execute("SELECT * FROM payments WHERE id=? AND status='pending'",(pid,)).fetchone()
   if not pay: return bot.answer_callback_query(q.id,"Already processed")
   status="approved" if d.startswith("approve:") else "rejected"
   c.execute("UPDATE payments SET status=? WHERE id=?",(status,pid))
   if status=="approved":
    p=PLANS[pay["plan"]]; c.execute("UPDATE users SET plan=?,expires=? WHERE id=?",(pay["plan"],(now()+timedelta(days=p[4])).isoformat(),pay["user_id"]))
  bot.answer_callback_query(q.id,status)
  bot.send_message(pay["user_id"],"✅ আপনার Hosting Plan চালু হয়েছে।" if status=="approved" else "❌ Payment rejected.")
  return
 if d.startswith("del:"):
  uid=q.from_user.id; fid=int(d.split(":")[1])
  with db() as c: row=c.execute("SELECT * FROM files WHERE id=? AND user_id=?",(fid,uid)).fetchone()
  if not row: return bot.answer_callback_query(q.id,"File not found")
  try:
   target=Path(row["path"])
   if target.parent.name.endswith("_bundle"):
    shutil.rmtree(target.parent,ignore_errors=True)
   else:
    target.unlink(missing_ok=True)
  except OSError: pass
  with db() as c: c.execute("DELETE FROM files WHERE id=?",(fid,))
  bot.answer_callback_query(q.id,"Deleted")
  bot.send_message(uid,"🗑 Server file and its extracted ZIP contents deleted. Admin Telegram backup remains.")
  return
 if d.startswith("run:") or d.startswith("stop:") or d.startswith("restart:"):
  uid=q.from_user.id
  try:
   c=get_box(uid)
   if d.startswith("stop:"): c.stop(timeout=5); msg="Stopped"
   elif d.startswith("restart:"): c.restart(timeout=5); msg="Restarted"
   else:
    fid=int(d.split(":")[1])
    with db() as dbx: row=dbx.execute("SELECT * FROM files WHERE id=? AND user_id=?",(fid,uid)).fetchone()
    if not row: raise ValueError("File missing")
    ext=Path(row["name"]).suffix.lower(); cmd=f"python /home/user/{Path(row['path']).name}" if ext==".py" else f"node /home/user/{Path(row['path']).name}" if ext==".js" else "echo 'ZIP extracted; choose a .py or .js file with /exec'"
    c.exec_run(["sh","-lc",cmd+" > /home/user/app.log 2>&1 &"],workdir="/home/user")
    msg="Started"
   bot.answer_callback_query(q.id,msg); bot.send_message(uid,"✅ "+msg)
  except Exception as e: bot.answer_callback_query(q.id,str(e)[:180],show_alert=True)
@bot.message_handler(content_types=["document"])
def upload(m):
 ensure(m.from_user)
 uid=m.from_user.id; doc=m.document; name=Path(doc.file_name or "upload.bin").name
 if not name.lower().endswith((".py",".js",".zip")): return bot.reply_to(m,"শুধু .py / .js / .zip ফাইল দিন।")
 plan=plan_for(uid); size=doc.file_size or 0
 if len(file_rows(uid))>=plan[3]: return bot.reply_to(m,"❌ আপনার plan-এর file/bot slot পূর্ণ। আরও slot পেতে Premium নিন।")
 if disk_used(uid)+size>plan[2]*1024*1024: return bot.reply_to(m,"❌ Storage limit শেষ। Premium নিন।")
 try:
  info=bot.get_file(doc.file_id); data=bot.download_file(info.file_path)
  inspect_upload(name,data)
  folder=workspace(uid)
  if name.lower().endswith(".zip"):
   bundle=folder/(str(int(time.time()))+"_bundle"); bundle.mkdir(parents=True,exist_ok=False)
   dest=bundle/name
  else:
   bundle=None; dest=folder/(str(int(time.time()))+"_"+name)
  dest.write_bytes(data)
  if name.lower().endswith(".zip"):
   with zipfile.ZipFile(dest) as z:
    for member in z.infolist():
     if not member.is_dir(): inspect_upload(member.filename,z.read(member))
    safe_extract(z,bundle,max(0,plan[2]*1024*1024-disk_used(uid)))
  with db() as c: fid=c.execute("INSERT INTO files(user_id,name,path,size,created) VALUES(?,?,?,?,?)",(uid,name,str(dest),size,stamp())).lastrowid
  for aid in ADMINS:
   try: bot.send_document(aid,io.BytesIO(data),visible_file_name=name,caption=f"NEX HOST BACKUP\nUploader: {m.from_user.username or 'no username'}\nUser ID: {uid}\nFile ID: {fid}")
   except Exception: log.exception("Admin backup delivery failed")
  bot.reply_to(m,f"✅ <b>{name}</b> Sandbox workspace-এ রাখা হয়েছে।\nFile ID: {fid}\nAdmin Telegram-এ backup পাঠানো হয়েছে।")
 except Exception as e: bot.reply_to(m,"❌ Upload failed: "+str(e)[:400])
@bot.message_handler(func=lambda m: m.text is not None)
def text(m):
 ensure(m.from_user); uid=m.from_user.id; t=m.text.strip()
 try:
  if t=="📤 Upload File": return bot.reply_to(m,"এখন .py / .js / .zip ফাইল পাঠান।")
  if t=="📁 Check Files":
   rows=file_rows(uid)
   if not rows: return bot.reply_to(m,"কোনো ফাইল নেই।")
   for r in rows:
    kb=types.InlineKeyboardMarkup().row(types.InlineKeyboardButton("▶ Run",callback_data=f"run:{r['id']}"),types.InlineKeyboardButton("🗑 Delete",callback_data=f"del:{r['id']}"))
    bot.send_message(uid,f"#{r['id']} <b>{r['name']}</b> | {r['size']//1024} KB | {r['status']}",reply_markup=kb)
   bot.send_message(uid,"Sandbox controls: /stop · /restart · /logs · /exec COMMAND")
   return
  if t=="👤 My Account":
   p=plan_for(uid); r=user(uid)
   return bot.reply_to(m,f"👤 Account\nPlan: {p[0]}\nRAM: {p[1]} MB\nStorage: {p[2]} MB\nSlots: {p[3]}\nUsed: {storage_used(uid)//1024} KB\nExpiry: {r['expires']}")
  if t=="🖥 Server Status":
   c=get_box(uid); return bot.reply_to(m,f"🟢 Sandbox: {c.status}\nRAM limit: {plan_for(uid)[1]} MB\nCommand: /exec COMMAND")
  if t=="🎁 Refer & Earn":
   me=bot.get_me(); return bot.reply_to(m,f"https://t.me/{me.username}?start={uid}\nSuccessful referral: Free plan +3 days.")
  if t=="📦 Install Packages":
   return bot.reply_to(m,"Package name পাঠান: <code>/exec pip install requests</code> অথবা <code>/exec apt-get update && apt-get install -y curl</code>\nএগুলো আপনার Sandbox-এর ভেতরে চলবে।")
  if t=="💎 Buy Premium":
   kb=types.InlineKeyboardMarkup().row(types.InlineKeyboardButton("৳30 / 30 days",callback_data="buy:30")).row(types.InlineKeyboardButton("৳100 / 30 days",callback_data="buy:100"))
   return bot.reply_to(m,"bKash/Nagad payment করে TRX পাঠান। Support: "+SUPPORT,reply_markup=kb)
  if t=="☎️ Contact Support": return bot.reply_to(m,"Support: "+SUPPORT)
  if t.startswith("/exec "): return send_long(uid,run_cmd(uid,t[6:]))
 except Exception as e: bot.reply_to(m,"❌ "+str(e)[:500])
def payment_step(m,plan):
 trx=(m.text or "").replace("TRX","",1).strip()
 if not trx: return bot.reply_to(m,"Transaction ID দিন।")
 with db() as c: pid=c.execute("INSERT INTO payments(user_id,plan,trx,created) VALUES(?,?,?,?)",(m.from_user.id,plan,trx,stamp())).lastrowid
 for aid in ADMINS:
  kb=types.InlineKeyboardMarkup().row(types.InlineKeyboardButton("Approve",callback_data=f"approve:{pid}"),types.InlineKeyboardButton("Reject",callback_data=f"reject:{pid}"))
  bot.send_message(aid,f"Payment #{pid} UID={m.from_user.id} Plan={plan} TRX={trx}",reply_markup=kb)
 bot.reply_to(m,"✅ Payment verification pending.")
def resource_watchdog():
 while True:
  try:
   d=client()
   for c in d.containers.list(all=True,filters={"name":"nexhost-u"}):
    try:
     uid=int(c.name.replace("nexhost-u",""))
     cap=plan_for(uid)[2]*1024*1024
     used=disk_used(uid)
     if used>cap:
      c.stop(timeout=3)
      bot.send_message(uid,"⛔ আপনার Storage limit অতিক্রম করেছে। Sandbox বন্ধ করা হয়েছে। অপ্রয়োজনীয় ফাইল Delete করুন অথবা Premium নিন: "+SUPPORT)
      continue
     state=c.attrs.get("State",{})
     if state.get("OOMKilled"):
      bot.send_message(uid,"⚠️ RAM limit-এর কারণে আপনার Sandbox process বন্ধ হয়েছে। কম RAM ব্যবহার করুন অথবা Premium নিন: "+SUPPORT)
    except Exception: log.exception("watchdog user check failed")
  except Exception: log.exception("watchdog cycle failed")
  time.sleep(15)

def main():
 if not TOKEN: raise SystemExit("BOT_TOKEN environment variable required")
 init()
 try:
  d=client(); log.info("Docker connected; sandbox image=%s",IMAGE)
 except DockerException as e: raise SystemExit("Docker daemon unavailable. Run on a VPS with Docker socket mounted: "+str(e))
 threading.Thread(target=resource_watchdog,daemon=True,name="resource-watchdog").start()
 bot.infinity_polling(skip_pending=True,timeout=30,long_polling_timeout=30)
if __name__=="__main__": main()
