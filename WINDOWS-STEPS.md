# دستورالعمل ویندوز — از همین CMD تا اپ آنلاین

> نوشته‌شده مخصوص وضعیت تو در اسکرین‌شات: ویندوز، CMD در `C:\Users\moham`، فقط `user.email` ست شده.
> هر گام یک **چک‌پوینت** دارد: تا آن را نبینی، گام بعد نرو.

---

## گام ۰ — سه نکته‌ی کوچک قبل از شروع

1. **پروژه باید در مسیر ساده باشد، نه در OneDrive.** پوشهٔ خانهٔ تو OneDrive دارد و همگام‌سازی OneDrive با گیت دردسر می‌سازد. مسیر پیشنهادی: `C:\Projects\MindStudy`
2. **اسم فایل‌ها فارسی نگیر** و مسیر را با فاصله نساز.
3. دستورها را **خط به خط** بزن (هر خط = Enter).

---

## گام ۱ — کامل کردن تنظیمات گیت (۲ دقیقه)

در همین CMD که باز داری:

```bat
git --version
```
چک‌پوینت: چیزی مثل `git version 2.4x.x.windows.1` چاپ شود. اگر «not recognized» گفت: Git نصب نیست یا CMD را بعد از نصب بسته و باز نکرده‌ای → <https://git-scm.com/download/win> و دوباره CMD را باز کن.

حالا نامت را هم ست کن (فقط email را ست کرده بودی) و شاخهٔ پیش‌فرض را `main` کن:

```bat
git config --global user.name "Mohammad Bayyaat"
git config --global user.email "mohammad.bayyaat@gmail.com"
git config --global init.defaultBranch main
git config --global --list
```
چک‌پوینت: در خروجی این سه خط را ببینی:
```
user.name=Mohammad Bayyaat
user.email=mohammad.bayyaat@gmail.com
init.defaultbranch=main
```

---

## گام ۲ — آوردن پروژه به `C:\Projects\MindStudy` (۳ دقیقه)

**۲.۱.** از پنل ورک‌اسپیس، فایل **`MindStudy-GitHub-ready.zip`** را دانلود کن (۳۳۰ کیلوبایت، ۸۷ فایل، بدون `.env` و بدون دیتابیس).

**۲.۲.** در CMD:

```bat
mkdir C:\Projects
```

**۲.۳.** فایل zip را از `Downloads` به `C:\Projects` منتقل و آنجا استخراج کن (راست‌کلیک → Extract All → مسیر `C:\Projects`).
بعد از استخراج باید پوشهٔ `C:\Projects\MindStudy` را داشته باشی که مستقیم داخلش `main.py` است (نه یک پوشهٔ تودرتو).

**۲.۴.** برو داخل پروژه و بررسی کن:

```bat
cd /d C:\Projects\MindStudy
dir
```
چک‌پوینت: در خروجی این‌ها را ببینی: `main.py`، `requirements.txt`، `render.yaml`، `start-windows.bat`، `check_db.py`

> اگر پروژه را از قبل جای دیگری داری و نمی‌خواهی دانلود کنی، با این دستور پیدایش کن:
> ```bat
> where /r C:\Users\moham main.py
> ```
> بعد با `cd /d <مسیری که نشان داد>` برو داخلش. (اگر چند مسیر نشان داد، آن که کنارش `requirements.txt` هم دارد را انتخاب کن.)

---

## گام ۳ — اولین «عکس» از پروژه (۲ دقیقه)

```bat
git init
git add -A
git status --short
```
چک‌پوینت: فهرست بلندی از فایل‌ها با `A` (یعنی Added) می‌بینی. **در این فهرست نباید `mindstudy.db` یا `.env` باشد.**

اگر خواستی مطمئن شوی `.env` مسدود است (باید هیچ خطی چاپ نکند):
```bat
git check-ignore .env
```
چک‌پوینت: `.env` چاپ می‌شود = مسدود ✅

حالا ثبت کن:
```bat
git commit -m "اولین نسخه: MindStudy"
git log --oneline
```
چک‌پوینت: یک خط مثل `a1b2c3d اولین نسخه: MindStudy` + جمله‌ای که می‌گوید `86 files changed`.

> اگر `git commit` گفت `nothing to commit` یا از تو نام/ایمیل خواست، برگرد به گام ۱ (امضا ست نشده).

---

## گام ۴ — ساخت مخزن در گیت‌هاب و آپلود (۵ دقیقه)

**۴.۱.** در مرورگر: <https://github.com> → ثبت‌نام/ورود. نام کاربری‌ات را یادداشت کن (بالا-راست، عکس پروفایل).

**۴.۲.** دکمهٔ **+** (بالا-راست) → **New repository**

**۴.۳.** در فرم:
- **Repository name:** `mindstudy`
- **Public** یا **Private** — هر کدام خواستی (Render با هر دو کار می‌کند)
- ⚠️ **هیچ‌کدام از سه تیک `Add a README file` / `Add .gitignore` / `Choose a license` را نزن**

→ **Create repository**

**۴.۴.** در صفحه‌ای که باز می‌شود، بخش «…or push an existing repository from the command line» را می‌بینی. در CMD (با **نام کاربری خودت**):

```bat
git remote add origin https://github.com/USERNAME/mindstudy.git
git branch -M main
git push -u origin main
```

**۴.۵.** بار اول یک پنجره باز می‌شود («Git Credential Manager»):
- **Sign in with your browser** → در مرورگر **Authorize** → تمام.

اگر به‌جای پنجره، در CMD از تو **Username/Password** خواست: پسورد گیت‌هاب کار نمی‌کند. توکن بساز:
GitHub → عکس پروفایل → **Settings** → پایین منوی چپ **Developer settings** → **Personal access tokens** → **Tokens (classic)** → **Generate new token (classic)** → Note: `mindstudy` → Expiration: ۹۰ روز → تیک **repo** → **Generate token** → رشتهٔ `ghp_...` را کپی کن و **به‌جای رمز** بچسبان.

چک‌پوینت: در CMD پیام‌هایی مثل `Writing objects ... 100%` و `branch 'main' set up to track 'origin/main'` می‌بینی، و در مرورگر صفحهٔ `github.com/USERNAME/mindstudy` **۸۶ فایل** نشان می‌دهد و **هیچ `.env` یا `.db`** ندارد.

---

## گام ۵ — Render: اپ آنلاین شود (۵ دقیقه)

**۵.۱.** <https://render.com> → **Get Started** → **GitHub** (اجازه بده مخزن‌ها را ببیند؛ برای مخزن Private هم همین کافی است). کارت بانکی نمی‌خواهد.

**۵.۲.** در داشبورد: **New +** → **Blueprint**

**۵.۳.** مخزن `mindstudy` را انتخاب کن → **Connect** / **Apply**.
Render فایل `render.yaml` را می‌خواند و خودش پایتون، پورت، متغیرها و health check را ست می‌کند — کاری لازم نیست.

**۵.۴.** ۳ تا ۵ دقیقه صبر کن. در لاگ باید `pip install -r requirements-prod.txt` و بعد `Uvicorn running on http://0.0.0.0:...` ببینی.

چک‌پوینت: بالای صفحه یک آدرس مثل `https://mindstudy.onrender.com` می‌بینی. بازش کن → صفحهٔ ورود MindStudy باید بیاید. `https://<آدرس>/health` هم باید `"database":"ok"` بدهد.

> اگر نام `mindstudy` قبلاً گرفته شده باشد، Render پسوند تصادفی می‌دهد (مثل `mindstudy-ab12.onrender.com`). از **Settings → Name** می‌توانی عوضش کنی.

> در این مرحله داده‌ها ماندگار **نیستند** (دیسک پلن رایگان موقت است). گام بعد این را حل می‌کند.

---

## گام ۶ — Neon: ماندگار کردن داده‌ها (۵ دقیقه)

**۶.۱.** <https://neon.tech> → **Sign up** → **Continue with GitHub**

**۶.۲.** **New Project** → نام: `mindstudy` → Region: **Europe (Frankfurt)** → **Create**

**۶.۳.** دکمهٔ **Connect** (بالای صفحهٔ پروژه) → شاخهٔ **Connection string** → اگر رمز پنهان است **Show password**.
چیزی شبیه این می‌بینی:
```
postgresql://neondb_owner:npg_AbC123xyz@ep-cool-name-123456.eu-central-1.aws.neon.tech/neondb?sslmode=require
```

**۶.۴.** فقط یک تغییر در آن بده: `postgresql://` را به **`postgresql+psycopg://`** تبدیل کن. نتیجه:
```
postgresql+psycopg://neondb_owner:npg_AbC123xyz@ep-cool-name-123456.eu-central-1.aws.neon.tech/neondb?sslmode=require
```
(اگر رمزت `@` یا `#` یا `/` داشت، آن را URL-encode کن: `@` → `%40`.)

**۶.۵.** قبل از استفاده، تستش کن. در CMD داخل پوشهٔ پروژه:

```bat
cd /d C:\Projects\MindStudy
python -m pip install psycopg[binary]
python check_db.py "postgresql+psycopg://رشتهٔ-خودت"
```
چک‌پوینت: `✅ اتصال برقرار شد.` + `نسخه‌ی سرور: PostgreSQL 1x.x` + هشدار «جدول‌ها موجود نیستند» (طبیعی است، دیتابیس تازه است).
(خروجی، رمز را `neondb_owner:***@...` نشان می‌دهد، پس امن است.)

**۶.۶.** در Render → سرویس `mindstudy` → تب **Environment** → متغیر `DATABASE_URL` → **Edit** → رشته را بچسبان → **Save changes** → (اگر خودکار نشد) **Manual Deploy → Deploy latest commit**

**۶.۷.** تأیید:
- `https://<آدرس>/health` → `"database":"ok"`
- در پنل Neon → **Tables** → **۱۲ جدول**: `users, documents, document_chunks, chunk_embeddings, chat_messages, summaries, quizzes, quiz_questions, quiz_results, flashcards, study_plans, study_sessions`
- در سایت یک حساب بساز → در Render یک بار **Manual Deploy** بزن → برگرد و همان حساب را ببین. **اگر ماند، کار تمام است.**

---

## گام ۷ — چرخهٔ روزمره (از این به بعد)

هر بار کد را عوض کردی:

```bat
cd /d C:\Projects\MindStudy
git status
git add -A
git commit -m "توضیح کوتاه تغییر"
git push
```
و Render خودش (به‌خاطر `autoDeploy: true`) در چند دقیقه سایت را به‌روز می‌کند.

---

## اگر جایی گیر کردی، این‌ها را برایم بفرست

| موقعیت | چه بفرستی |
|---|---|
| خطای CMD | **متن کامل خطا** (کپی/اسکرین‌شات) — نه رشتهٔ کامل حاوی رمز |
| Render بیلد خطا داد | ۲۰ خط آخر لاگ بیلد |
| Neon وصل نشد | خروجی `python check_db.py "..."` با رمز پوشانده‌شده |
| اپ باز می‌شود ولی داده نمی‌ماند | بگو `DATABASE_URL` را در Environment ست کرده‌ای یا نه |

---

## شکل نهایی (چیزی که می‌سازیم)

```
C:\Projects\MindStudy  ──push──▶  github.com/USERNAME/mindstudy
                                            │
                                            │ (auto deploy)
                                            ▼
                              https://mindstudy.onrender.com
                                            │
                                            ▼
                              Neon (PostgreSQL) ─── داده‌ها اینجا می‌مانند
```
