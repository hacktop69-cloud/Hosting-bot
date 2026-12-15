# NEX HOST — VPS setup

এই branch-এ NEX HOST bot + per-user Docker sandbox implementation রয়েছে।

## Ubuntu VPS setup
1. Ubuntu VPS-এ Docker Engine এবং Docker Compose plugin ইনস্টল করুন।
2. এই repository-এর `nex-hosting-mvp` branch download/clone করুন।
3. `.env.example` কপি করে `.env` বানান এবং আপনার BOT_TOKEN বসান। Admin ID default `7233128595`; setup script host data path-ও সেট করবে।
4. চালান: `chmod +x setup.sh && ./setup.sh`

## Sandbox design
- প্রতিটি Telegram user-এর জন্য আলাদা Docker container ও workspace।
- ইউজার `/exec COMMAND` দিয়ে নিজের container-এ shell command চালায়; container-এর ভেতরে root, apt/pip/npm install অনুমোদিত।
- User container-এ host root, Docker socket বা অন্য ইউজারের workspace mount করা হয় না।
- Docker memory limit: Free 20 MB, Starter 70 MB, Pro 250 MB; CPU quota 0.5 core, PID limit 128, Linux capabilities dropped, no-new-privileges enabled।
- Package installation-এর জন্য sandbox-এর network access চালু।
- Upload করা file admin-এর Telegram chat-এ backup পাঠানো হয়। User file delete করলে server copy এবং ZIP-এর extracted files-ও মুছে যায়; Admin Telegram backup থাকবে।

## Bot features
- .py/.js/.zip upload; zip path traversal check
- per-user shell command, file listing, run uploaded script, stop/restart controls
- plan অনুযায়ী file/bot slot check এবং workspace-এর actual disk usage monitor
- RAM OOM ও storage limit event শনাক্ত করে user-কে Premium/cleanup notice
- সাধারণ Telegram Bot library (যেমন python-telegram-bot/aiogram/pyTelegramBotAPI) ব্লক করা হয় না
- পরিচিত hosting panel, tunnel/proxy, Docker-control ও file-hosting service tools এবং adult/porn project signature ব্লক করার policy checks
- plan display, referral, manual payment approval, admin summary and file inventory

## Security and production notes
- Docker socket bot container-এ mount করা হয়; এটি host-level privileged access-এর সমতুল্য। BOT_TOKEN ও bot source কেবল বিশ্বস্ত Admin-এর নিয়ন্ত্রণে রাখুন। User sandbox-এ Docker socket কখনো mount করবেন না।
- এটি single-host starter architecture; hardened public multi-tenant service নয়। Production-এর আগে firewall/egress restrictions, disk quotas, audit logs, monitoring এবং independent security review প্রয়োজন।
- Shell command message-based; interactive TTY applications সমর্থিত নয়।
- 20/70/250 MB RAM খুব কম হতে পারে; Python/Node workloads OOM হতে পারে। Actual resource usage VPS ও workload-এর ওপর নির্ভর করে।
- SQLite ও user workspaces `./data`-তে থাকে; persistent disk ও backup policy নিশ্চিত করুন।
- Payments manual review; নিজের verified bKash/Nagad payment instructions যুক্ত করুন।
