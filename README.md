<div align="center">
<img src="static/lightnet.svg" width="72" alt="Lightnet">

# Lightnet Panel

**مدیریت سرورها، تونل‌ها و DNS از یک پنل شخصی**

English · فارسی | Docker Compose | HTTPS | Linux x86_64
</div>

[نصب تک‌خطی](#quick-start) · [نگهداری](#operations) · [تست](#verification)

## امکانات

- داشبورد زنده، مانیتورینگ SSH و نقشهٔ ارتباط سرورها با نمایش پینگ
- مدیریت سرورهای دستی و حساب‌های Hetzner، DigitalOcean، Linode، ManageIt و Doprax
- مدیریت رکوردهای Cloudflare و ابر آروان با تأیید تغییرات
- یادداشت‌ها، پشتیبان‌گیری رمزنگاری‌شده و بازیابی

<a id="quick-start"></a>
## نصب تک‌خطی روی سرور جدید

روی سرور تازهٔ **Ubuntu یا Debian با معماری x86_64 و systemd** در ترمینال تعاملی با کاربر **root** اجرا کنید. مخزن خصوصی است. برای نصب به مرورگر و حساب GitHub دارای دسترسی به این مخزن نیاز دارید. نیازی به کلید SSH گیت‌هاب نیست.

```bash
bash -ec '[[ $EUID == 0 && $(uname -m) == x86_64 && ! -e /srv/lightnet-panel ]] || { echo "Requires root, amd64 and a fresh /srv/lightnet-panel"; exit 1; }; apt-get update; DEBIAN_FRONTEND=noninteractive apt-get install -y --no-remove ca-certificates git gh; mkdir -p /srv; (set -e; d=$(mktemp -d /run/lightnet-auth.XXXXXXXX); trap "rm -rf -- $d" EXIT; trap "exit 1" HUP INT TERM; export HOME=$d GH_CONFIG_DIR=$d/gh XDG_CONFIG_HOME=$d/config GIT_CONFIG_GLOBAL=$d/gitconfig DBUS_SESSION_BUS_ADDRESS=unix:path=$d/no-bus GH_BROWSER=true; unset GH_TOKEN GITHUB_TOKEN; opts=(); if gh auth login --help | grep -q -- --insecure-storage; then opts+=(--insecure-storage); fi; gh auth login -h github.com -p https -w "${opts[@]}"; git -c credential.helper= -c "credential.helper=!gh auth git-credential" clone --depth 1 https://github.com/sasantech/lightnet-panel.git /srv/lightnet-panel); cd /srv/lightnet-panel; sh prerequisites.sh; sh install.sh'
```

**ورود موقت به GitHub** — اگر دربارهٔ تنظیم Git پرسید، N بزنید. کد نمایش‌داده‌شده را در [صفحهٔ فعال‌سازی دستگاه](https://github.com/login/device) وارد کنید، مجوزها را بررسی کنید و در صورت موافقت تأیید کنید. اگر ترمینال منتظر Enter است، آن را بزنید.

**پاک‌سازی** — اطلاعات ورود این مرحله در پوشهٔ موقت خصوصی زیر /run قرار می‌گیرد. بعد از دریافت پروژه یا خروج معمول با خطا، پوشه حذف می‌شود. نصب‌کننده به تنظیمات قبلی GitHub دست نمی‌زند. این کار مجوز برنامه را در حساب GitHub لغو نمی‌کند. اگر فرایند با SIGKILL متوقف شد، پوشهٔ باقی‌ماندهٔ /run/lightnet-auth.* را بررسی کنید.

**پیش‌نیازها** — دستور ابتدا Git و GitHub CLI را نصب می‌کند. پس از دانلود، [اسکریپت پیش‌نیازها](prerequisites.sh) پایتون، curl، iproute2 و در صورت نیاز Docker و Compose را نصب می‌کند. در صورت تداخل بسته‌ها، نصب متوقف می‌شود. [راهنمای Docker برای Ubuntu](https://docs.docker.com/engine/install/ubuntu/) و [Debian](https://docs.docker.com/engine/install/debian/) را ببینید.

اگر پوشهٔ /srv/lightnet-panel از قبل وجود داشته باشد دستور متوقف می‌شود. اگر دانلود کامل شده ولی نصب پیش‌نیازها ناموفق بود، پس از رفع خطا ادامه دهید.

```bash
cd /srv/lightnet-panel && sh prerequisites.sh && sh install.sh
```

### راه‌اندازی پنل

۱. IPv4 عمومی متصل به کارت شبکه را وارد کنید. پورت‌های TCP 8443 برای پنل و 80 برای صدور و تمدید گواهی باید آزاد و قابل دسترس باشند. نصب‌کننده فایروال یا DNS را تغییر نمی‌دهد.

۲. پس از بررسی شرایط Let's Encrypt با YES تأیید کنید. آدرس IP در گزارش عمومی گواهی‌ها ثبت می‌شود.

۳. رمز مستقل مدیر را با حداقل ۱۴ نویسه دو بار در ترمینال وارد کنید. با نام کاربری admin وارد آدرس چاپ‌شده شوید. در صورت هشدار گواهی ادامه ندهید.

نصب با دیتابیس خالی شروع می‌شود. کلیدها، حساب‌ها و سرورهای نصب قبلی منتقل نمی‌شوند. برای استفاده از Backpack فایل سازگار را جداگانه در engines/backpack قرار دهید. موتور Lightnet و سورس آن همراه پروژه است.

<a id="operations"></a>
## نگهداری

از پوشهٔ پروژه اجرا کنید. دستور توقف داده‌ها را نگه می‌دارد.

```bash
sh personal/compose.sh ps
sh personal/compose.sh stop
sh personal/compose.sh start
```

اگر نصب بعد از ساخت فایل .env متوقف شد، ابتدا وضعیت را بررسی کنید. اگر حساب مدیر ساخته نشده، دستور setup را اجرا کنید. پس از رفع مشکل صدور گواهی، activate را تکرار کنید.

```bash
sh personal/compose.sh up -d --wait app
sh personal/compose.sh exec app flask --app personal_app setup
sh personal/activate.sh
```

## Verification

Run `sh tests/personal.sh` for a disposable Docker Compose test with isolated networking, a temporary local certificate and an empty database. This checks authentication and guest restrictions. Public certificate issuance requires the target server.

Keep the repository private. Never commit credentials, production data, certificates or backups.
