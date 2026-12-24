<div align="center">
<img src="static/lightnet.svg" width="72" alt="Lightnet">

# Lightnet Panel

**مدیریت سرورها، تونل‌ها و DNS از یک پنل شخصی**

English · فارسی | Docker Compose | HTTPS | Linux x86_64
</div>

## امکانات

- داشبورد زنده، مانیتورینگ سرورها و نقشهٔ تونل‌ها
- ترمینال SSH و ذخیرهٔ اطلاعات ورود
- مدیریت سرورهای Hetzner، DigitalOcean، Linode، ManageIt و Doprax
- مدیریت DNS در Cloudflare و ابر آروان
- یادداشت‌ها، پشتیبان‌گیری رمزنگاری‌شده و بازیابی

<a id="quick-start"></a>
## نصب تک‌خطی

روی سرور **Ubuntu یا Debian** با معماری **x86_64** و systemd، ابتدا [نصب‌کننده](setup) را بررسی و سپس با کاربر **root** اجرا کنید.

```bash
bash <(curl -fsSL https://raw.githubusercontent.com/sasantech/lightnet-panel/main/setup)
```

پورت **8443** برای پنل و **80** برای صدور و تمدید گواهی HTTPS باید در دسترس باشند. پس از تعیین رمز مدیر، با نام کاربری `admin` وارد آدرس نمایش‌داده‌شده شوید.

[راهنمای کامل](GUIDE.md)
