# NEX HOST MVP

Railway Variables: `BOT_TOKEN`, `ADMIN_IDS`, `DATA_DIR=/data`। `/data`-তে Persistent Volume mount করুন।

## লোকাল রান (Python 3.10+)
`pip install -r requirements.txt` চালান। তারপর `BOT_TOKEN` এবং `ADMIN_IDS` environment variable সেট করে `python bot.py` চালান। Android/Termux-এও একই নিয়ম; স্থায়ী hosting-এর জন্য Railway Variables ও Persistent Volume ব্যবহার করুন।

## রঙিন বাটন
Telegram Bot API 9.4-এর native button style ব্যবহার করা হয়েছে: সবুজ (`success`), নীল (`primary`), লাল (`danger`)। পুরোনো Telegram client-এ রং নাও দেখা যেতে পারে; ৯ ফেব্রুয়ারি ২০২৬ বা তার পরের Telegram client প্রয়োজন।

Admin: `/admin` summary/payment review, `/grant USER_ID free|30|100` manual activation.

Packages: Free 20MB RAM/100MB/1 slot/3 days; ৳30 70MB/250MB/1 slot/30 days; ৳100 250MB total/1GB/5 slots/30 days.

গুরুত্বপূর্ণ: এই MVP ফাইল সংরক্ষণ, referral bonus, payment review ও plan activation করে। Untrusted user code এখনো চালায় না। নিরাপদ isolated runner, RAM/CPU enforcement, start/stop/logs এবং package sandbox পরের ধাপে যুক্ত করতে হবে.