TOKEN=os.getenv("9098327635:AAHY08ACPzKpzeTawYjTHUxxnjTLg9M9VoE","9098327635:AAHY08ACPzKpzeTawYjTHUxxnjTLg9M9VoE").strip()
from pathlib import Path
from datetime import datetime, timedelta, timezone
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters

TOKEN=os.getenv("9098327635:AAHY08ACPzKpzeTawYjTHUxxnjTLg9M9VoE","9098327635:AAHY08ACPzKpzeTawYjTHUxxnjTLg9M9VoE")
ADMINS={int(x) for x in os.getenv("ADMIN_IDS","7233128595").split(",") if x.strip().isdigit()}
DATA=Path(os.getenv("DATA_DIR","/data")); UP=DATA/"uploads"; DB=DATA/"nexhost.sqlite3"
UP.mkdir(parents=True,exist_ok=True)
logging.basicConfig(level=logging.INFO)
PLANS={"free":("Free",20,100,1,3),"30":("Starter",70,250,1,30),"100":("Pro",250,1024,5,30)}
MENU=ReplyKeyboardMarkup([
 [KeyboardButton("📤 Upload File",style="success"),KeyboardButton("📁 Check Files",style="success")],
 [KeyboardButton("💎 Buy Premium",style="primary"),KeyboardButton("👤 My Account",style="primary")],
 [KeyboardButton("🖥 Server Status",style="success"),KeyboardButton("🎁 Refer & Earn",style="success")],
 [KeyboardButton("📦 Install Packages",style="primary"),KeyboardButton("☎️ Contact Support",style="danger")]
],resize_keyboard=True)
def conn():
 c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c
def now(): return datetime.now(timezone.utc)
def init():
 with conn() as c:
  c.executescript("""CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT,plan TEXT,expires TEXT,created TEXT);
  CREATE TABLE IF NOT EXISTS files(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,name TEXT,path TEXT,size INTEGER,created TEXT,status TEXT DEFAULT 'stored');
  CREATE TABLE IF NOT EXISTS payments(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,plan TEXT,trx TEXT,status TEXT DEFAULT 'pending',created TEXT);
  CREATE TABLE IF NOT EXISTS referrals(referrer INTEGER,referred INTEGER UNIQUE,created TEXT);
  CREATE TABLE IF NOT EXISTS packages(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,name TEXT,status TEXT DEFAULT 'pending',created TEXT);""")
def admin(uid): return uid in ADMINS
def getuser(uid):
 with conn() as c: return c.execute("SELECT * FROM users WHERE id=?",(uid,)).fetchone()
def ensure(u,ref=None):
 with conn() as c:
  if not c.execute("SELECT id FROM users WHERE id=?",(u.id,)).fetchone():
   c.execute("INSERT INTO users VALUES(?,?,?,?,?)",(u.id,u.username or "","free",(now()+timedelta(days=3)).isoformat(),now().isoformat()))
   if ref and ref!=u.id and c.execute("SELECT id FROM users WHERE id=?",(ref,)).fetchone():
    cur=c.execute("INSERT OR IGNORE INTO referrals VALUES(?,?,?)",(ref,u.id,now().isoformat()))
    if cur.rowcount:
     r=c.execute("SELECT expires FROM users WHERE id=?",(ref,)).fetchone()
     exp=datetime.fromisoformat(r["expires"]); c.execute("UPDATE users SET expires=? WHERE id=?",(max(now(),exp)+timedelta(days=3),ref))
async def start(u,ctx):
 ref=None
 if ctx.args:
  try: ref=int(ctx.args[0])
  except: pass
 ensure(u.effective_user,ref)
 await u.message.reply_text("👋 Welcome to NEX HOST!\nUpload file অথবা menu থেকে service বেছে নিন।",reply_markup=MENU)
async def account(u,ctx):
 r=getuser(u.effective_user.id); p=PLANS[r["plan"]]
 with conn() as c: n=c.execute("SELECT COUNT(*) n FROM files WHERE user_id=?",(r["id"],)).fetchone()["n"]
 await u.message.reply_text(f"👤 My Account\nPlan: {p[0]}\nRAM: {p[1]} MB\nStorage: {p[2]} MB\nSlots: {p[3]}\nFiles: {n}\nExpiry: {r['expires']}")
async def buy(u,ctx):
 await u.message.reply_text("💎 Premium packages:",reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("৳30 / 30 days",callback_data="buy:30")],[InlineKeyboardButton("৳100 / 30 days",callback_data="buy:100")]]))
async def cb(u,ctx):
 q=u.callback_query; await q.answer(); d=q.data
 if d.startswith("buy:"):
  ctx.user_data["plan"]=d.split(":")[1]; await q.message.reply_text("bKash/Nagad payment করে পাঠান: TRX YOUR_TRANSACTION_ID")
 elif d.startswith("approve:") and admin(q.from_user.id):
  _,pid,plan=d.split(":")
  with conn() as c:
   pay=c.execute("SELECT * FROM payments WHERE id=? AND status='pending'",(int(pid),)).fetchone()
   if not pay: return await q.message.reply_text("Already processed.")
   p=PLANS[plan]; c.execute("UPDATE users SET plan=?,expires=? WHERE id=?",(plan,(now()+timedelta(days=p[4])).isoformat(),pay["user_id"])); c.execute("UPDATE payments SET status='approved' WHERE id=?",(int(pid),))
  await ctx.bot.send_message(pay["user_id"],f"✅ {PLANS[plan][0]} hosting activated for 30 days."); await q.edit_message_text("Activated.")
 elif d.startswith("reject:") and admin(q.from_user.id):
  with conn() as c: c.execute("UPDATE payments SET status='rejected' WHERE id=?",(int(d.split(":")[1]),))
  await q.edit_message_text("Rejected.")
async def text(u,ctx):
 m=(u.message.text or "").strip(); uid=u.effective_user.id; ensure(u.effective_user)
 if m=="👤 My Account": return await account(u,ctx)
 if m=="💎 Buy Premium": return await buy(u,ctx)
 if m=="📤 Upload File":
  ctx.user_data["upload"]=True; return await u.message.reply_text("একটি .py / .js / .zip ফাইল পাঠান।")
 if m=="📁 Check Files":
  with conn() as c: rows=c.execute("SELECT id,name,size,status FROM files WHERE user_id=? ORDER BY id DESC",(uid,)).fetchall()
  return await u.message.reply_text("\n".join(f"#{r['id']} {r['name']} — {r['size']//1024} KB ({r['status']})" for r in rows) or "কোনো ফাইল নেই।")
 if m=="🖥 Server Status": return await u.message.reply_text("🟢 NEX HOST bot online. Runner setup pending.")
 if m=="🎁 Refer & Earn":
  me=await ctx.bot.get_me(); return await u.message.reply_text(f"আপনার লিংক: https://t.me/{me.username}?start={uid}\nSuccessful referral = Free plan-এ +৩ দিন।")
 if m=="📦 Install Packages":
  ctx.user_data["pkg"]=True; return await u.message.reply_text("Package name লিখুন (যেমন requests / express)।")
 if m=="☎️ Contact Support": return await u.message.reply_text("Support: Admin-এর সাথে যোগাযোগ করুন।")
 if ctx.user_data.pop("pkg",False):
  if len(m)>100 or not all(ch.isalnum() or ch in "-_.@" for ch in m): return await u.message.reply_text("Invalid package name.")
  with conn() as c: c.execute("INSERT INTO packages(user_id,name,created) VALUES(?,?,?)",(uid,m,now().isoformat()))
  return await u.message.reply_text("✅ Package request saved. Admin review করবে।")
 if m.startswith("TRX ") and ctx.user_data.get("plan"):
  plan=ctx.user_data.pop("plan"); trx=m[4:].strip()
  with conn() as c: pid=c.execute("INSERT INTO payments(user_id,plan,trx,created) VALUES(?,?,?,?)",(uid,plan,trx,now().isoformat())).lastrowid
  for aid in ADMINS:
   kb=InlineKeyboardMarkup([[InlineKeyboardButton("Approve",callback_data=f"approve:{pid}:{plan}"),InlineKeyboardButton("Reject",callback_data=f"reject:{pid}")]])
   await ctx.bot.send_message(aid,f"Payment #{pid} | User {uid} | ৳{plan} | TRX {trx}",reply_markup=kb)
  return await u.message.reply_text("✅ Payment verification pending.")
 await u.message.reply_text("Menu থেকে option বেছে নিন।",reply_markup=MENU)
async def upload(u,ctx):
 ensure(u.effective_user); doc=u.message.document; name=Path(doc.file_name or "file").name
 if not name.lower().endswith((".py",".js",".zip")): return await u.message.reply_text("শুধু .py/.js/.zip")
 r=getuser(u.effective_user.id); p=PLANS[r["plan"]]
 with conn() as c: used=c.execute("SELECT COALESCE(SUM(size),0) n FROM files WHERE user_id=?",(r["id"],)).fetchone()["n"]
 if used+doc.file_size>p[2]*1024*1024: return await u.message.reply_text("❌ Storage limit exceeded.")
 folder=UP/str(r["id"]); folder.mkdir(exist_ok=True); dest=folder/(str(int(now().timestamp()))+"_"+name)
 f=await ctx.bot.get_file(doc.file_id); await f.download_to_drive(dest)
 with conn() as c: c.execute("INSERT INTO files(user_id,name,path,size,created) VALUES(?,?,?,?,?)",(r["id"],name,str(dest),doc.file_size,now().isoformat()))
 await u.message.reply_text("✅ File stored. User-code auto-run এখনো চালু নয়; isolated runner ছাড়া চালানো নিরাপদ নয়।")
async def adminpanel(u,ctx):
 if not admin(u.effective_user.id): return
 with conn() as c:
  users=c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]; files=c.execute("SELECT COUNT(*) n FROM files").fetchone()["n"]; pays=c.execute("SELECT * FROM payments WHERE status='pending' ORDER BY id DESC LIMIT 10").fetchall()
 await u.message.reply_text(f"🛠 ADMIN\nUsers: {users}\nFiles: {files}\nPending payments: {len(pays)}")
 for x in pays:
  kb=InlineKeyboardMarkup([[InlineKeyboardButton("Approve",callback_data=f"approve:{x['id']}:{x['plan']}"),InlineKeyboardButton("Reject",callback_data=f"reject:{x['id']}")]])
  await u.message.reply_text(f"#{x['id']} user={x['user_id']} plan={x['plan']} trx={x['trx']}",reply_markup=kb)
async def grant(u,ctx):
 if not admin(u.effective_user.id): return
 if len(ctx.args)!=2 or ctx.args[1] not in PLANS: return await u.message.reply_text("Usage: /grant USER_ID free|30|100")
 uid=int(ctx.args[0]); plan=ctx.args[1]; p=PLANS[plan]
 with conn() as c: c.execute("UPDATE users SET plan=?,expires=? WHERE id=?",(plan,(now()+timedelta(days=p[4])).isoformat(),uid))
 await ctx.bot.send_message(uid,f"🎉 Admin activated {p[0]} hosting."); await u.message.reply_text("✅ Activated.")
def main():
 if not TOKEN: raise SystemExit("BOT_TOKEN environment variable required")
 init(); app=Application.builder().token(TOKEN).build()
 app.add_handler(CommandHandler("start",start)); app.add_handler(CommandHandler("admin",adminpanel)); app.add_handler(CommandHandler("grant",grant))
 app.add_handler(CallbackQueryHandler(cb)); app.add_handler(MessageHandler(filters.Document.ALL,upload)); app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND,text))
 app.run_polling(drop_pending_updates=True)
if __name__=="__main__": main()
