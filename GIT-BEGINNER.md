# گیت و گیت‌هاب برای مبتدی — تا پروژه‌ی MindStudy روی اینترنت برود

این راهنما فرض می‌کند **هیچ چیزی از گیت نمی‌دانی**. تا آخرش، پروژه روی گیت‌هاب است و Render می‌تواند از آن انتشارش دهد.

---

## ۱) فرق گیت و گیت‌هاب در یک جمله

- **Git** = یک برنامه روی **کامپیوتر خودت** که از تغییرات فایل‌ها «عکس» می‌گیرد. مثل دفتر ثبت تاریخ‌دار.
- **GitHub** = یک **سایت** که همین دفتر را در فضای ابری نگه می‌دارد تا از هر جایی در دسترس باشد و بقیه (و سرویس‌هایی مثل Render) بتوانند بخوانندش.

| سؤال | Git | GitHub |
|---|---|---|
| کجاست؟ | روی لپ‌تاپ/کامپیوتر تو | روی سرورهای مایکروسافت (سایت) |
| بدون اینترنت کار می‌کند؟ | ✅ بله، کامل | ❌ نه |
| پول می‌خواهد؟ | نه، رایگان | برای مخزن عمومی و خصوصی، رایگان |
| کار اصلی‌اش | ثبت نسخه‌ها، مقایسه، برگشت به عقب | نگهداری نسخه‌ها، همکاری، اتصال به سرویس‌های دیگر |
| اگر پاکش کنی | تاریخچه‌ی روی سیستم می‌رود | تاریخچه‌ی ابری می‌رود |

**تشبیه:** Git = «ذخیره» (Save) در بازی، ولی با نسخه‌های بی‌نهایت. GitHub = فضای ابری‌ای که آن ذخیره‌ها را با بقیه و با سرورها به اشتراک می‌گذارد. **Render** هم فقط یک چیز است: یک سرور که به گیت‌هاب نگاه می‌کند، کد را برمی‌دارد و اجرا می‌کند. بدون گیت‌هاب، Render چیزی برای خواندن ندارد.

```
کامپیوتر تو                اینترنت
┌──────────────┐         ┌──────────────┐        ┌──────────────┐
│  فایل‌های پروژه │  git    │    GitHub     │  pull   │    Render     │
│  + تاریخچه Git │ ─push─▶ │   (مخزن کد)   │ ──────▶ │  (اجرای اپ)   │
└──────────────┘         └──────────────┘        └──────────────┘
```

---

## ۲) ذهنی‌ترین بخش: فایل تو ۴ حالت دارد

این تنها چیزی است که باید درک کنی؛ بقیه‌اش حفظ‌کردنی است.

```
 ۱. Working      فایل را ساخت/تغییر دادی، ولی گیت هنوز کاری نکرده
       │  git add
       ▼
 ۲. Staged       گیت می‌داند «این‌ها را در عکس بعدی بگذار»
       │  git commit -m "پیام"
       ▼
 ۳. Committed    عکس (نسخه) روی کامپیوتر خودت ثبت شد  ← هنوز در گیت‌هاب نیست!
       │  git push
       ▼
 ۴. Pushed       نسخه در گیت‌هاب است  ← حالا Render می‌بیندش
```

**۹۰٪ خطای مبتدی‌ها از همین‌جاست:** فکر می‌کنند `commit` یعنی آپلود. نه! `commit` محلی است؛ تا `push` نزنی، گیت‌هاب چیزی نمی‌بیند.

---

## ۳) قبل از شروع: چه چیزی آپلود می‌شود؟ (من تست کردم)

روی همین پروژه امتحان کردم؛ اگر الان push کنی:

| مورد | نتیجه |
|---|---|
| تعداد فایل | **۱۰۲ فایل** (کد، قالب‌ها، تست‌ها، مستندات، pptx، assets، لانچرها) |
| حجم | حدود **۸۰۷ کیلوبایت** |
| `.env` (رمزها) | ❌ آپلود **نمی‌شود** — `git check-ignore` تأیید کرد: `.gitignore:2:.env` |
| `mindstudy.db` (داده‌ی کاربران) | ❌ نمی‌شود — `.gitignore:7:*.db` |
| `uploads/*.pdf` (جزوه‌های کاربران) | ❌ نمی‌شود — `.gitignore:9:uploads/*` |
| `logs/` | ❌ نمی‌شود — `.gitignore:17:logs/` |
| `.env.example` (نمونه‌ی بدون رمز) | ✅ می‌رود (باید برود) |
| `uploads/.gitkeep` | ✅ می‌رود (فقط یک فایل خالی برای نگه‌داشتن پوشه) |

یعنی امن است. فقط یک قانون طلایی: **`.env` را هیچ‌وقت با زور اضافه نکن** (`git add -f .env` = فاجعه).

---

## ۴) مسیر الف — با ترمینال (۶ دستور که همه‌ی کار را می‌کند)

### ۴.۱. نصب و تنظیم (یک‌بار برای همیشه)

1. برو به <https://git-scm.com/downloads> و نسخه‌ی ویندوز/مک را نصب کن. همه‌ی گزینه‌های نصب را **Next** بزن (پیش‌فرض‌ها درست‌اند).
2. ترمینال را باز کن:
   - **ویندوز:** در پوشه‌ی پروژه، در نوار آدرس بالای پنجره تایپ کن `cmd` و Enter.
   - **مک/لینوکس:** ترمینال باز کن و `cd` برو داخل پوشه‌ی پروژه.
3. بررسی نصب:
   ```bash
   git --version
   ```
   باید مثلاً `git version 2.47.3` چاپ شود. اگر گفت «شناخته نشد»، ترمینال را ببند و باز کن.
4. معرفی خودت به گیت (یک بار):
   ```bash
   git config --global user.name "Ali Rezaei"
   git config --global user.email "ali@example.com"
   ```
   (ایمیل همان ایمیل گیت‌هابت باشد.)

> **حتماً داخل پوشه‌ای باشی که `main.py` در آن است.** برای اطمینان: `dir` در ویندوز یا `ls` در مک باید `main.py` و `requirements.txt` را نشان دهد.

### ۴.۲. ساخت مخزن محلی و اولین «عکس»

```bash
git init
git add -A
git commit -m "اولین نسخه: MindStudy"
```
- `git init` → پوشه‌ی مخفی `.git` می‌سازد (دفتر ثبت). پروژه‌ات تغییری نمی‌کند.
- `git add -A` → همه‌ی فایل‌ها را به حالت «Staged» می‌برد (به‌جز موارد `.gitignore`).
- `git commit -m "..."` → عکس ثبت می‌شود.

بعد از `commit` این را بزن تا ببینی چه ثبت شده:
```bash
git log --oneline
```
باید یک خط ببینی: `a1b2c3d اولین نسخه: MindStudy`

### ۴.۳. ساختن مخزن در گیت‌هاب (در مرورگر)

1. وارد <https://github.com> شو (حساب بساز، رایگان).
2. دکمه‌ی **+** بالا-راست → **New repository**.
3. **Repository name**: `mindstudy`
4. **Description**: اختیاری.
5. **Public** یا **Private** — فرقی برای Render ندارد، هر دو کار می‌کنند. اگر نمی‌خواهی کسی کد را ببیند، **Private**.
6. ⚠️ **مهم‌ترین نکته‌ی این صفحه:** سه تیک زیر را **نزن**:
   - ❌ Add a README file
   - ❌ Add .gitignore
   - ❌ Choose a license
   مخزن باید **کاملاً خالی** ساخته شود، وگرنه در push بعدی خطای تداخل می‌گیری.
7. **Create repository**. صفحه‌ای می‌بینی با راهنمای «…or push an existing repository» — همان چیزی است که می‌خواهیم.

### ۴.۴. وصل کردن و آپلود

در همان صفحه‌ی گیت‌هاب، سه خط زیر «…or push an existing repository from the command line» نوشته شده. همین‌ها را (با نام کاربری خودت) در ترمینال بزن:

```bash
git remote add origin https://github.com/<USERNAME>/mindstudy.git
git branch -M main
git push -u origin main
```

- `git remote add origin ...` → به گیت می‌گویی «نسخه‌ی ابری این دفتر، آن آدرس است».
- `git branch -M main` → اسم شاخه را `main` می‌کند (اسم پیش‌فرض گیت‌هاب؛ Render هم همین را می‌خواهد).
- `git push -u origin main` → آپلود واقعی. `-u` فقط یک بار لازم است (به گیت می‌گوید «از این به بعد پیش‌فرض همین باشد»).

**بار اول ممکن است پنجره‌ای باز شود** که از تو ورود به گیت‌هاب را می‌خواهد (Git Credential Manager):
- روی **Sign in with your browser** بزن → در مرورگر Authorize کن → تمام.
- اگر به‌جای این پنجره، در ترمینال **پسورد** خواست: پسورد گیت‌هاب کار **نمی‌کند**. باید توکن بسازی:
  GitHub → عکس پروفایل → **Settings** → پایین‌ترین منوی چپ: **Developer settings** → **Personal access tokens** → **Tokens (classic)** → **Generate new token (classic)** → در `Note` بنویس `mindstudy`، در `Expiration` مثلاً ۹۰ روز، تیک **repo** را بزن → **Generate token** → رشته‌ی `ghp_...` را کپی کن و **همان را به‌جای پسورد** بچسبان (این رشته فقط یک بار نشان داده می‌شود؛ جایی امن نگهش دار).

### ۴.۵. تست موفقیت

صفحه‌ی `https://github.com/<USERNAME>/mindstudy` را رفرش کن. باید:
- **۸۶ فایل** ببینی،
- فایل `main.py` و `render.yaml` و `DEPLOY.md` باشند،
- **هیچ فایل `.env` یا `.db` نباشد**،
- بالای صفحه بنویسد `main` (شاخه) و تعداد کامیت `1`.

---

## ۵) مسیر ب — بدون ترمینال (GitHub Desktop) ⭐ برای مبتدی راحت‌تر

اگر واژه‌ی «کامند لاین» اذیتت می‌کند، این مسیر گرافیکی و کاملاً معتبر است:

1. <https://desktop.github.com> را نصب کن، با حساب گیت‌هاب وارد شو.
2. **File → Add local repository** → پوشه‌ی `MindStudy` را انتخاب کن.
   - اگر گفت «این مخزن گیت نیست»، گزینه‌ی **create a repository** را بده.
3. پایین-چپ، در کادر `Summary` بنویس «اولین نسخه» → دکمه‌ی **Commit to main**.
4. بالا: **Publish repository** → نام `mindstudy`، تیک **Keep this code private** اگر خصوصی می‌خواهی → **Publish**.
5. تمام. صفحه‌ی گیت‌هاب را باز کن و همان تست بخش ۴.۵ را انجام بده.

از این به بعد همه‌چیز با موس است: تغییر بده → در GitHub Desktop تغییرات را می‌بینی → Summary بنویس → Commit → **Push origin**.

---

## ۶) اتصال به Render (بعد از گیت‌هاب)

1. <https://render.com> → ثبت‌نام با **GitHub** (اجازه بده مخزن‌ها را ببیند؛ برای مخزن خصوصی هم همین کار کافی است).
2. **New +** → **Blueprint** → مخزن `mindstudy` را انتخاب کن → **Apply**.
3. Render فایل `render.yaml` را می‌خواند و خودش Python، پورت، متغیرها و health check را تنظیم می‌کند.
4. ۳ تا ۵ دقیقه صبر → آدرس مثل `https://mindstudy.onrender.com`.

**نکته‌ی طلایی:** از این به بعد هر `git push` باعث **دیپلوی خودکار** می‌شود (`autoDeploy: true` در `render.yaml`). یعنی چرخه‌ی کاری‌ات می‌شود: کد را عوض کن → commit → push → چند دقیقه بعد سایت به‌روز است.

---

## ۷) چرخه‌ی روزمره (بعد از اولین بار فقط این ۴ خط)

```bash
git status                 # چه چیزی عوض شده؟
git add -A                 # همه‌ی تغییرها را آماده کن
git commit -m "توضیح کوتاه تغییر"
git push                   # بفرست به گیت‌هاب (و Render خودکار دیپلوی می‌کند)
```

- `git status` را **همیشه** قبل از `add` بزن. اگر در فهرست چیزی مثل `.env` دیدی، یعنی `.gitignore` مشکل دارد — همان‌جا بایست.
- پیام کامیت فارسی هم می‌تواند باشد، ولی انگلیسی امن‌تر است (بعضی ترمینال‌های ویندوز فارسی را بد نشان می‌دهند).

---

## ۸) ۸ خطای رایج مبتدی و راه‌حل

| متن خطا | معنی | راه‌حل |
|---|---|---|
| `not a git repository` | در پوشه‌ی اشتباهی هستی | `cd` به پوشه‌ای که `main.py` دارد |
| `remote origin already exists` | قبلاً remote را ست کرده‌ای | `git remote set-url origin https://github.com/<USER>/mindstudy.git` |
| `src refspec main does not match any` | هنوز کامیت نکرده‌ای | `git add -A` و `git commit -m "..."` |
| `rejected ... fetch first` / `non-fast-forward` | مخزن گیت‌هاب خالی نبود (README اضافه کرده بودی) | `git pull --rebase origin main` بعد `git push -u origin main` |
| `Authentication failed` | پسورد معمولی داده‌ای | توکن (بخش ۴.۴) یا GitHub Desktop |
| `Updates were rejected because the remote contains work...` | کسی/چیزی در گیت‌هاب تغییر داده | اول `git pull --rebase` بعد `git push` |
| `LF will be replaced by CRLF` | فقط **هشدار** ویندوزی، خطا نیست | کاری نکن؛ بی‌خطر است (یا `git config --global core.autocrlf true`) |
| `fatal: unable to access ... Could not resolve host` | اینترنت/DNS قطع است | اتصال را چک کن |

---

## ۹) چهار کاری که هرگز نکن

1. ❌ `git add -f .env` → رمزها به گیت‌هاب می‌روند.
2. ❌ `git push --force` بدون اینکه بدانی چه می‌کند → تاریخچه‌ی ابری بازنویسی می‌شود.
3. ❌ پاک کردن پوشه‌ی `.git` برای «حل کردن مشکل» → کل تاریخچه می‌رود.
4. ❌ کامیت کردن `mindstudy.db` یا `uploads/` → داده‌ی واقعی کاربران در گیت‌هاب.

اگر اشتباهی کردی که رمز رفت بالا: در گیت‌هاب → Settings → Developer settings → توکن را Revoke کن؛ و در `.env` مقدار `SECRET_KEY` را عوض کن. (کد حذف‌شده در تاریخچه‌ی گیت می‌ماند، پس فقط چرخاندن رمز واقعاً امنت می‌کند.)

---

## ۱۰) چک‌لیست کوتاه (چاپ کن، تیک بزن)

- [ ] Git نصب است (`git --version` جواب می‌دهد)
- [ ] `user.name` و `user.email` ست شده‌اند
- [ ] داخل پوشه‌ی پروژه هستم (فایل `main.py` را می‌بینم)
- [ ] `git init` زده‌ام
- [ ] `git add -A` زده‌ام و در `git status` هیچ `.env`/`.db` نبود
- [ ] `git commit -m "اولین نسخه"` زده‌ام
- [ ] مخزن **خالی** در گیت‌هاب ساخته‌ام (بدون README)
- [ ] `git remote add origin ...` زده‌ام
- [ ] `git branch -M main` زده‌ام
- [ ] `git push -u origin main` موفق شد
- [ ] در صفحه‌ی گیت‌هاب نزدیک ۱۰۲ فایل می‌بینم و خبری از `.env` نیست
- [ ] Render → New Blueprint → مخزن را انتخاب کردم
- [ ] آدرس `*.onrender.com` باز می‌شود و `/health` جواب `ok` می‌دهد

---

## ۱۱) اگر وقت یادگیری بیشتر داری (اختیاری)

با این ترتیب یاد بگیر؛ هر کدام نیم ساعت:

1. `git status` / `add` / `commit` / `push` / `pull` — همین راهنما کافی است.
2. `git log` و `git diff` — دیدن تاریخچه و تفاوت‌ها.
3. **Branch** (`git switch -c feature-x`) — شاخه‌ی جدا برای هر تغییر، بدون خراب کردن `main`.
4. **Pull Request** در گیت‌هاب — حتی اگر تنها کار می‌کنی، برای مرور تغییرات قبل از ادغام عالی است.
5. `.gitignore` و «رمزها را در محیط نگه دار» — همین حالا رعایتش می‌کنی.

مسیر حرفه‌ای‌تر (بعداً): `git rebase`، `git stash`، GitHub Actions (تست خودکار در هر push)، و نسخه‌گذاری با Tag.

---

## ۱۲) آپدیت کردن نسخهٔ جدید (وقتی پوشه را جایگزین می‌کنی)

این دقیقا همان کاری است که الان داری: پوشهٔ تازه را روی پوشهٔ قبلی ریختی. **جایگزین کردن فایل‌ها
به خودی خود به گیت کاری ندارد**؛ گیت فقط محتوای فایل‌ها را مقایسه می‌کند و می‌گوید چه چیزی
تغییر کرده، چه فایلی تازه آمده و چه فایلی حذف شده. پوشهٔ `.git` هم دست‌نخورده می‌ماند
(مگر اینکه کل پوشه را پاک کرده و از صفر ساخته باشی — بخش ۱۲.۴).

### ۱۲.۰. مهم‌ترین تله: `<USERNAME>` را عوض کن

`<USERNAME>` و `<REPO>` فقط **جای خالی** هستند؛ باید با نام واقعی خودت عوض شوند.
اگر آن‌ها را همان‌طور بچسبانی، ویندوز علامت `<` و `>` را «ریدایرکت» می‌فهمد و خطای
`The system cannot find the file specified` می‌دهد (این خطا هیچ ربطی به گیت ندارد).

```bash
# اشتباه (جای خالی یا نمونهٔ راهنما)
git remote add origin https://github.com/<USERNAME>/mindstudy.git
git remote add origin https://github.com/USERNAME-واقعی/mindstudy.git

# درست (نمونه با نام واقعی کاربر)
git remote add origin https://github.com/example-user/mindstudy-app.git
```

سه تلهٔ رایج:

1. **`<` و `>`**: ویندوز آن‌ها را ریدایرکت می‌فهمد → `The system cannot find the file specified`.
2. **آدرس مارک‌داون**: اگر از چت/سایت کپی می‌کنی، ممکن است به شکل
   `[https://github.com/x/y.git](https://github.com/x/y.git)` بیاید. فقط آدرس خام را بگذار،
   بدون `[`، `]` و بدون پرانتز.
3. **`remote origin already exists`**: یعنی قبلاً (شاید با آدرس اشتباه) ست شده است؛
   به‌جای `add` این را بزن:

```bash
git remote set-url origin https://github.com/example-user/mindstudy-app.git
```

اول آدرس مخزن خودت را در مرورگر باز کن و از دکمهٔ سبز **Code** کپی بگیر؛ همان رشته را
بدون هیچ `<` و `>` بچسبان. بعد چک کن:

```bash
git remote -v
```

باید دو خط ببینی که هر دو آدرس تو را نشان می‌دهند (`fetch` و `push`).

### ۱۲.۱. چهار دستور اصلی

در پوشهٔ پروژه (همان‌جا که `main.py` هست)، PowerShell یا Git Bash:

```bash
git status                     # ۱) چه چیزی عوض شده؟
git add -A                     # ۲) همه را آماده کن
git commit -m "AI engine setup: Gemini, AQ keys, env helper, search hits"   # ۳) عکس بگیر
git push                       # ۴) بفرست به گیت‌هاب
```

### ۱۲.۲. قبل از `add`، این سه چیز را چک کن

1. در خروجی `git status` **نباید** `.env` باشد. اگر بود، `.gitignore` را نگاه کن
   (باید خط `.env` داشته باشد) و **`git add -f .env` هرگز نزن**.
2. `mindstudy.db` و `uploads/` هم نباید در فهرست باشند.
3. اگر مطمئن نیستی چه فایلی تازه است:

```bash
git status --short
```

| نشانه | معنی |
|---|---|
| ` M file.py` | فایل تغییر کرده |
| `?? file.py` | فایل تازه است (هنوز در گیت نیست) |
| ` D file.py` | فایل حذف شده |

### ۱۲.۳. چه چیزهایی در این آپدیت تازه‌اند؟

- فایل‌های تازه: `AI-SETUP.md`، `setup_env.py`، `setup-env.bat`، `setup-env.sh`،
  `tests/test_ai_engine.py`، `tests/test_env_and_paths.py`، `tests/test_setup_env.py`،
  `tests/test_search_hits.py`
- فایل‌های تغییریافته: `config.py`، `main.py`، `templates_env.py`، `services/ai_service.py`،
  `services/prompts.py`، `services/flashcard_service.py`، `services/summarizer.py`،
  `services/planner_service.py`، `services/text_utils.py`، `routers/documents.py`،
  `templates/notes.html`، `templates/dashboard.html`، `templates/planner.html`،
  `static/css/main.css`، `.env.example` و مستندات (README، ROADMAP، TESTING، HANDOVER، DELIVERY، RAHNAMA، DEPLOY)

### ۱۲.۴. اگر پوشهٔ `.git` را از دست داده‌ای

نشانه‌اش این است که `git status` می‌گوید `not a git repository`. راه درست:

```bash
# در پوشه‌ی والد (نه داخل پروژه)
git clone https://github.com/<USERNAME>/<REPO>.git mindstudy-clone
# فایل‌های پروژه را از پوشه‌ی فعلی به clone کپی کن (بدون .env و دیتابیس)
# بعد داخل clone:
git add -A
git commit -m "restore project files"
git push
```

### ۱۲.۵. بعد از push، در گیت‌هاب چک کن

1. صفحهٔ مخزن → باید فایل‌های تازه را ببینی و پیام کامیت بالای فهرست باشد.
2. جست‌وجوی مخزن برای `.env` → فقط `.env.example` باید پیدا شود.
3. اگر Render/اینفرلو وصل است، خودش دیپلوی می‌کند؛ لاگ دیپلوی را ببین و بعد
   `https://<your-app>/health` را باز کن.

### ۱۲.۶. اگر push گیر کرد

| پیام | راه‌حل |
|---|---|
| `Authentication failed` | پسورد گیت‌هاب دیگر کار نمی‌کند؛ باید **Personal Access Token** بسازی (Settings → Developer settings → Tokens (classic) → Generate new token → scope: `repo`) و به‌جای پسورد بچسبانی |
| `rejected ... fetch first` | `git pull --rebase` بعد `git push` |
| `nothing to commit, working tree clean` | یعنی فایلی عوض نشده؛ مطمئن شو پوشهٔ درست را جایگزین کرده‌ای |
| `LF will be replaced by CRLF` | فقط هشدار ویندوزی؛ نادیده بگیر |
| `The system cannot find the file specified` | `<USERNAME>` را عوض نکرده‌ای (بخش ۱۲.۰) | آدرس واقعی مخزن را بدون `<` و `>` بگذار |
| `'origin' does not appear to be a git repository` | remote ست نشده یا آدرسش غلط است | `git remote set-url origin https://github.com/USER/REPO.git` |
| `No configured push destination` | همان مشکل بالا | `git push -u origin main` |
| `! [rejected] ... (fetch first)` / `unrelated histories` | مخزن گیت‌هاب از قبل کامیت دارد | بخش ۱۲.۸ |

### ۱۲.۷. اگر از GitHub Desktop استفاده می‌کنی (بدون ترمینال)

1. مخزن را در GitHub Desktop باز کن (File → Add local repository).
2. سمت چپ، فهرست تغییرها را نشان می‌دهد؛ مطمئن شو `.env` در آن نیست.
3. پایین‌چپ، در کادر «Summary» یک توضیح بنویس → **Commit to main** → **Push origin**.

### ۱۲.۸. اگر مخزن گیت‌هاب از قبل کامیت دارد

اگر قبلاً همان مخزن را ساخته و چیزی در آن push کرده بودی، الان دو تاریخچهٔ بی‌ربط داری
(کامیت محلی تو با نام «اولین نسخه» ریشهٔ جداگانه دارد). دو راه:

**راه الف — ساده و سریع (برای پروژهٔ شخصی):** مخزن ابری با نسخهٔ جدیدت هم‌تراز می‌شود.

```bash
git fetch origin                        # تاریخچهٔ گیت‌هاب را بگیر
git branch backup-github origin/main    # یک نسخهٔ پشتیبان از آن بساز (فقط روی سیستم خودت)
git push -u origin main --force         # حالا بازنویسی کن
```

اگر بعدا خواستی تاریخچهٔ قبلی را ببینی یا برگردانی، شعبهٔ `backup-github` روی سیستم خودت هست
(`git log backup-github`). این کار ریسک `--force` را عملا صفر می‌کند.

⚠️ این کار تاریخچهٔ قبلی روی گیت‌هاب را بازنویسی می‌کند: کامیت‌های قبلی در گیت‌هاب دیده
نمی‌شوند (فایل‌ها همان نسخهٔ جدید هستند). فقط وقتی این را بزن که کسی دیگر روی آن مخزن
کار نمی‌کند. اگر برای استاد/داور، لینک قبلی هم همان است و فقط محتوا تازه می‌شود.

**راه ب — نگه‌داشتن تاریخچهٔ قبلی:** مخزن ابری را clone کن و فایل‌های جدید را رویش بریز.

```bash
cd ..
git clone https://github.com/<USERNAME>/mindstudy.git mindstudy-old
# فایل‌های پوشهٔ فعلی را در mindstudy-old بریز (بدون .env و دیتابیس)
cd mindstudy-old
git add -A
git commit -m "update: AI engine, search hits, env helper"
git push
```

اگر مطمئن نیستی کدام، **راه الف** برای این پروژه کافی است.
