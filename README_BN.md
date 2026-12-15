# NEX HOST MVP

Railway Variables: `BOT_TOKEN`, `ADMIN_IDS`, `DATA_DIR=/data`। `/data`-তে Persistent Volume mount করুন।

Admin: `/admin` summary/payment review, `/grant USER_ID free|30|100` manual activation.

Packages: Free 20MB RAM/100MB/1 slot/3 days; ৳30 70MB/250MB/1 slot/30 days; ৳100 250MB total/1GB/5 slots/30 days.

গুরুত্বপূর্ণ: এই MVP ফাইল সংরক্ষণ, referral bonus, payment review ও plan activation করে। Untrusted user code এখনো চালায় না। নিরাপদ isolated runner, RAM/CPU enforcement, start/stop/logs এবং package sandbox পরের ধাপে যুক্ত করতে হবে.