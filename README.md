<div align="center">
<img src="static/lightnet.svg" width="72" alt="Lightnet">

# Lightnet Panel

**مدیریت سرورها، تونل‌ها و DNS از یک پنل شخصی**

English · فارسی | Docker Compose | HTTPS | Linux x86_64
</div>

[نصب تک‌خطی](#quick-start) · [نگهداری](#operations) · [تست](#verification)

## امکانات

- **Saved SSH Logins** — از بخش Servers هنگام افزودن یا ویرایش سرور، دسترسی جدید بسازید یا نام کاربری و رمز ذخیره‌شده را انتخاب کنید. رمزها در پنل رمزنگاری می‌شوند. تغییر یا حذف دسترسی مشترک روی سرورهای قبلی اثر ندارد. این دسترسی‌ها در خروجی Backup & Restore ذخیره نمی‌شوند.
- داشبورد زنده، مانیتورینگ SSH و نقشهٔ ارتباط سرورها با نمایش پینگ
- مدیریت سرورهای دستی و حساب‌های Hetzner، DigitalOcean، Linode، ManageIt و Doprax
- مدیریت رکوردهای Cloudflare و ابر آروان با تأیید تغییرات
- یادداشت‌ها، پشتیبان‌گیری رمزنگاری‌شده و بازیابی

<a id="quick-start"></a>
## نصب تک‌خطی روی سرور جدید

روی سرور تازهٔ **Ubuntu یا Debian با معماری x86_64 و systemd** در ترمینال تعاملی با کاربر **root** اجرا کنید. برای دریافت [نصب‌کننده](setup) به Bash و curl نیاز دارید. ورود به GitHub، توکن و کلید SSH لازم نیست.

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/sasantech/lightnet-panel/main/setup)
```

**قبل از اجرا** — این دستور کد شاخهٔ اصلی را با دسترسی مدیر اجرا می‌کند. ابتدا [نصب‌کننده](setup)، [پیش‌نیازها](prerequisites.sh) و [راه‌اندازی پنل](install.sh) را بررسی کنید.

اگر curl نصب نیست، ابتدا `apt-get update && apt-get install -y ca-certificates curl` را اجرا کنید. نصب‌کننده Git، پایتون، iproute2 و در صورت نیاز Docker و Compose را نصب می‌کند. در نصب تازهٔ اوبونتو، اگر بسته‌های docker.io و docker-compose-v2 و docker-buildx موجود باشند، نصب از مخازن خود اوبونتو انجام می‌شود. در صورت تداخل بسته‌ها، نصب متوقف می‌شود.

### دریافت تصاویر فقط از GitHub

نصب اولیه، آپدیت و نصب مجدد مستقیماً [بستهٔ تصاویر Linux amd64](https://github.com/sasantech/lightnet-panel/releases/tag/v1.0.2) را از GitHub Releases می‌گیرند. حجم دانلود حدود ۱۸۰ مگابایت است. تصویر آمادهٔ پنل شامل Python و وابستگی‌هاست و برای سرویس‌های SSH و ارائه‌دهنده‌ها هم استفاده می‌شود. Nginx و Certbot نیز در همین بسته‌اند.

- [اسکریپت دریافت](personal/runtime.sh) قبل از بارگذاری، SHA-256 فایل را بررسی می‌کند. در صورت شکست دانلود یا مغایرت فایل، نصب متوقف می‌شود.
- [تنظیمات Compose](personal/runtime.yaml) ساخت تصویر و دریافت از رجیستری را غیرفعال می‌کند. نصب‌کننده به Docker Hub مراجعه نمی‌کند و نیازی به ورود به Docker ندارد.
- برای دریافت کد و تصاویر، دسترسی به GitHub و میزبان‌های دانلود GitHub Releases لازم است. بسته‌های سیستم از طریق APT نصب می‌شوند. صدور گواهی به دسترسی به Let’s Encrypt نیاز دارد.

**ادامه پس از خطای ۴۰۳ نسخهٔ قبلی** — همان دستور تک‌خطی بالا را اجرا و گزینهٔ ۱ را انتخاب کنید. اگر فقط سورس دانلود شده باشد، نصب اولیه در همان مسیر ادامه پیدا می‌کند.

### به‌روزرسانی از داخل پنل

از نسخهٔ 1.0.2 وقتی پنل باز و قابل مشاهده است، هر پنج دقیقه نسخهٔ GitHub بررسی می‌شود. در صورت وجود نسخهٔ جدید نشان نارنجی کنار **Update** ظاهر می‌شود. توضیحات انتشار را قبل از تأیید نصب می‌توانید بخوانید. اگر در نسخه‌های 1.0.0 یا 1.0.1 سرویس با خطای `Run as root in an interactive Linux amd64 terminal` متوقف شد، یک بار دستور نصب ابتدای راهنما را با کاربر root در ترمینال همان سرور اجرا کنید و گزینهٔ ۱ (Update) را بزنید.

از نسخهٔ 1.0.0، بخش **Update** نسخهٔ نصب‌شده و آخرین نسخهٔ شاخهٔ اصلی GitHub را نمایش می‌دهد. برای نصب‌های قدیمی یک بار دستور ابتدای راهنما را در ترمینال سرور اجرا و گزینهٔ ۱ را انتخاب کنید. اگر در نسخهٔ قبلی با خطای No such image مواجه شدید نیز همین کار را انجام دهید. بکاپ اکنون مستقیماً از دیتابیس محلی گرفته می‌شود.

برای نسخه‌های بعدی از پنل **Update → Update now** را بزنید و تأیید کنید. پنل برای چند لحظه هنگام راه‌اندازی دوباره قطع می‌شود. حساب مدیر، اطلاعات و کلید رمزنگاری در همان فضای ذخیره‌سازی Docker می‌مانند. اگر اتصال قطع شد، پس از شروع مجدد پنل، نسخهٔ فعلی را بررسی کنید.

سرویس محلی `lightnet-updater.service` با دسترسی مدیر میزبان، نسخهٔ تأییدشدهٔ مخزن ثابت را دریافت می‌کند. پنل از طریق سوکت محلی درخواست می‌فرستد و به سوکت Docker دسترسی ندارد. این قابلیت نیازمند اعتماد به نگهدارندگان مخزن، systemd، Docker محلی و دسترسی سرور به GitHub است. هیچ پورت عمومی اضافه نمی‌شود. گزارش خطا با `journalctl -u lightnet-updater.service -n 50` قابل مشاهده است.

### مدیریت نصب قبلی

همان دستور بالا را دوباره اجرا کنید. نصب‌کننده ابتدا مسیر اصلی `/srv/lightnet-panel` و مسیر قدیمی `/srv/lightnet-panel-new` را بررسی می‌کند. پوشهٔ دوم جدیدی نمی‌سازد. اگر فقط کد را قبلاً دانلود کرده‌اید، گزینهٔ ۱ نصب اولیه را در همان مسیر ادامه می‌دهد.

| گزینه | عملکرد | اطلاعات و حساب مدیر |
| --- | --- | --- |
| ۱ · Update | دریافت آخرین نسخه از شاخهٔ main و راه‌اندازی سرویس‌های تغییرکرده | حفظ می‌شود |
| ۲ · Reinstall | دریافت دوبارهٔ تصاویر از GitHub و ایجاد مجدد کانتینرها با تأیید `REINSTALL` | حفظ می‌شود |
| ۳ · Uninstall | توقف و حذف کانتینرهای پنل با تأیید `REMOVE` | با Enter حفظ می‌شود |
| ۰ · Exit | خروج | بدون تغییر |

در گزینهٔ ۳ فقط با تایپ جداگانهٔ `DELETE-DATA`، داده‌ها، گواهی‌ها و فایل تنظیمات نصب حذف می‌شوند. کد، نسخه‌های پشتیبان و Docker باقی می‌مانند. برای بازگرداندن پنل بعد از حذف بدون پاک‌سازی داده‌ها، گزینهٔ ۲ را انتخاب کنید.

قبل از تغییر نصب موجود، یک فایل tar شامل نسخهٔ سازگار SQLite و در صورت وجود کلید رمزگشایی در `/var/backups/lightnet-panel` با دسترسی محدود به root ذخیره می‌شود. **این فایل رمزنگاری نشده است.** آن را منتشر نکنید و فضای دیسک را بررسی کنید. تغییرات محلی روی فایل‌های تحت کنترل Git باعث توقف عملیات می‌شوند.

### راه‌اندازی پنل

۱. IPv4 عمومی متصل به کارت شبکه را وارد کنید. پورت‌های TCP 8443 برای پنل و 80 برای صدور و تمدید گواهی باید آزاد و قابل دسترس باشند. نصب‌کننده فایروال یا DNS را تغییر نمی‌دهد.

۲. پس از بررسی شرایط Let's Encrypt با `yes` یا `YES` تأیید کنید. آدرس IP در گزارش عمومی گواهی‌ها ثبت می‌شود.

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

Run `bash tests/github-images.sh` for a disposable Docker Compose test with isolated networking, a temporary local certificate and an empty database. This checks authentication and guest restrictions. Public certificate issuance requires the target server.

Never commit credentials, production data, certificates or backups.


### Publishing a new application version

The installer uses prebuilt images. For application changes, increment the numeric major.minor.patch in version.py before building and publish a new Linux amd64 archive to a versioned GitHub Release, update the image tags in `personal/runtime.yaml` and the URL, checksum and image names in `personal/runtime.sh` together, then run `bash tests/github-images.sh`. A source-only change does not update the packaged application.
