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

روی لینوکس x86_64 با Git، Docker Engine و Compose v2، Python 3، curl و iproute2 اجرا کنید. دسترسی Docker و مجوز نوشتن در /srv لازم است.
برای مخزن خصوصی، کلید عمومی سرور را به‌عنوان [Deploy Key فقط‌خواندنی](https://github.com/sasantech/lightnet-panel/settings/keys) به مخزن اضافه کنید.

```bash
git clone git@github.com:sasantech/lightnet-panel.git /srv/lightnet-panel && sh /srv/lightnet-panel/install.sh
```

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
