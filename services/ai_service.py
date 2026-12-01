from __future__ import annotations

import json
import logging
import random
import re
import threading
from typing import Protocol

from config import settings
from services import text_utils

logger = logging.getLogger("mindstudy")

TASK_SUMMARY = "summary"
TASK_QA = "qa"
TASK_QUIZ = "quiz"
TASK_FLASHCARDS = "flashcards"

class AIError(Exception):
    pass

OUTPUT_TOKENS = {TASK_QUIZ: 4096, TASK_FLASHCARDS: 4096}
DEFAULT_OUTPUT_TOKENS = 2048

def _budget(task: str) -> int:
    return OUTPUT_TOKENS.get(task, DEFAULT_OUTPUT_TOKENS)

def _explain_status(status: int, body: str) -> str:
    if status in (401, 403):
        return "کلید API پذیرفته نشد. مقدار AI_API_KEY را از AI Studio دوباره کپی کنید."
    if status == 429:
        return (
            "سهمیهٔ رایگان این مدل در این دقیقه یا امروز پر شده است. "
            "یک دقیقه صبر کنید؛ اگر تکرار شد AI_MODEL را به gemini-3.5-flash-lite تغییر دهید."
        )
    if status == 404:
        return (
            f"مدل «{settings.ai_model}» پیدا نشد. نام مدل را در AI_MODEL بررسی کنید "
            "(مثلا gemini-3.8-flash)."
        )
    return f"سرویس هوش مصنوعی خطا داد ({status}): {body[:200]}"


def build_http_client(timeout: int):
    import httpx

    proxy = (settings.ai_proxy or "").strip()
    if not proxy:
        return httpx.Client(timeout=timeout)
    try:
        return httpx.Client(timeout=timeout, proxy=proxy)
    except TypeError:
        return httpx.Client(timeout=timeout, proxies=proxy)

NETWORK_HINT = (
    "اتصال به سرور مدل برقرار نشد (شبکه، فیلترینگ یا قطع اینترنت).\n"
    "اگر در ایران هستید یکی از این‌ها را انجام دهید:\n"
    "۱) AI_PROXY را در .env بگذارید: AI_PROXY=http://127.0.0.1:10808 (پورت HTTP پروکسی خودتان)\n"
    "۲) یا یک سرویس سازگار با OpenAI که در دسترس است معرفی کنید: AI_PROVIDER=openai_compat\n"
    "   نمونهٔ ایرانی: AI_BASE_URL=https://api.avalai.ir/v1\n"
    "۳) یا مدل محلی: AI_BASE_URL=http://127.0.0.1:11434/v1 (Ollama)\n"
    "راهنمای کامل: AI-SETUP.md بخش ۱۰"
)

def network_error(exc: Exception) -> AIError:
    logger.warning("ai network error: %s", exc)
    return AIError(NETWORK_HINT)

def is_network_error(exc: Exception) -> bool:
    import httpx

    return isinstance(
        exc, (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout, httpx.ProxyError)
    )

class AIProvider(Protocol):
    name: str

    def complete(self, task: str, system: str, user: str) -> str: ...

# ---------------------------------------------------------------- Mock
class MockProvider:

    name = "mock"
    PAGE_MARKER = re.compile(r"\[صفحه[^\]]*\]")
    BANNER = "> حالت دمو (بدون مدل زبانی): این خروجی با روش استخراجی از خود متن ساخته شده است.\n\n"

    def complete(self, task: str, system: str, user: str) -> str:
        if task == TASK_SUMMARY:
            return self._summary(user)
        if task == TASK_QA:
            return self._answer(user)
        if task == TASK_QUIZ:
            return self._quiz(user)
        if task == TASK_FLASHCARDS:
            return self._flashcards(user)
        return self.BANNER + "این بخش در حالت دمو تولید شده است."

    HEADING = re.compile(r"^(فصل|بخش|ضمیمه|پیوست|Chapter|Unit)\b[^\n]{0,60}$")

    def _context_of(self, user: str) -> str:
        text = user.split("[CONTEXT]", 1)[-1] if "[CONTEXT]" in user else user
        text = self.PAGE_MARKER.sub("\n", text)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        kept = [ln for ln in lines if not self.HEADING.match(ln)]
        return re.sub(r"\s+", " ", " ".join(kept)).strip()

    def _keywords(self, sentences: list[str]) -> dict[str, int]:
        df: dict[str, int] = {}
        for sentence in sentences:
            for token in text_utils.token_set(sentence):
                df[token] = df.get(token, 0) + 1
        return df

    def _topic_term(
        self, sentence: str, df: dict[str, int], exclude: set[str] | None = None
    ) -> str | None:
        exclude = exclude or set()
        tokens = sorted(text_utils.token_set(sentence), key=lambda t: (df.get(t, 0), len(t)), reverse=True)
        for token in tokens:
            if token not in exclude:
                return token
        return tokens[0] if tokens else None

    DEF_PATTERNS = (
        re.compile(r"^(?P<term>[^.،؛:]{2,45}?)\s+(?:عبارت\s+است\s+از|عبارتند\s+از|تعریف\s+می\s*شود\s+به)\s+(?P<definition>.{10,400})$"),
        re.compile(r"^(?P<term>[^.،؛:]{2,45}?)\s+به\s+(?P<definition>.{6,120}?)\s+گفته\s+می\s*شود$"),
        re.compile(r"^(?P<term>[^.،؛:]{2,45}?)\s+یعنی\s+(?P<definition>.{8,400})$"),
        re.compile(r"^(?P<term>[^.،؛:]{2,45}?)\s*:\s+(?P<definition>.{8,400})$"),
        re.compile(r"^(?P<term>[^.،؛:]{2,45}?)\s+را\s+(?P<definition>.{8,200}?)\s+می\s*نامند$"),
    )
    TERM_BAD_START = ("این", "آن", "که", "در", "با", "از", "به", "برای", "هر", "وقتی", "زمانی")

    def _clean_term(self, raw: str) -> str | None:
        term = raw.strip(" -–—•\t«»\"'()[]")
        term = re.sub(r"\s+", " ", term)
        words = term.split(" ")
        if not (1 <= len(words) <= 4):
            return None
        if len(term) < 3 or len(term) > 45:
            return None
        if term.startswith(self.TERM_BAD_START):
            return None
        if not any(text_utils.is_content_word(w) or w.lower() in ("lifo", "fifo") for w in text_utils.tokenize(term)):
            return None
        return term

    def _definitions(self, sentences: list[str]) -> list[tuple[str, str, str]]:
        pairs: list[tuple[str, str, str]] = []
        seen: set[str] = set()
        for sentence in sentences:
            for pattern in self.DEF_PATTERNS:
                match = pattern.match(sentence.strip())
                if not match:
                    continue
                term = self._clean_term(match.group("term"))
                definition = match.group("definition").strip(" .،؛")
                if not term or len(definition) < 8:
                    continue
                key = text_utils.normalize(term).lower()
                if key in seen:
                    continue
                seen.add(key)
                pairs.append((term, definition, sentence))
                break
        for term, definition, sentence in self._copula_definitions(sentences):
            key = text_utils.normalize(term).lower()
            if key in seen:
                continue
            seen.add(key)
            pairs.append((term, definition, sentence))
        return pairs

    COPULA = re.compile(r"\b(?:است|هستند|هست|می\s*باشد|نام\s+دارد|گفته\s+می\s*شود)\b")

    def _copula_definitions(self, sentences: list[str]) -> list[tuple[str, str, str]]:
        """جمله‌های تعریفی فارسی مثل «صف ساختمان داده‌ای است که ...»"""
        ranked_terms = self._terms(sentences, limit=200)
        weight = {term: index for index, term in enumerate(ranked_terms)}
        pairs: list[tuple[str, str, str]] = []
        for sentence in sentences:
            if not self.COPULA.search(sentence):
                continue
            words = text_utils.content_words(sentence)
            if len(words) < 4 or len(sentence) < 40:
                continue
            position = {word: sentence.find(word) for word in set(words)}
            candidates = sorted(
                set(words),
                key=lambda w: (position.get(w, 10**6), weight.get(w, 10**3)),
            )
            term = candidates[0] if candidates else None
            if not term or len(term) < 2:
                continue
            pairs.append((term, sentence.strip(" .،؛"), sentence))
        return pairs

    def _terms(self, sentences: list[str], limit: int = 60) -> list[str]:
        df: dict[str, int] = {}
        for sentence in sentences:
            for word in set(text_utils.content_words(sentence)):
                df[word] = df.get(word, 0) + 1
        ranked = sorted(df.items(), key=lambda kv: (kv[1], len(kv[0])), reverse=True)
        return [word for word, _ in ranked[:limit]]

    def _score_sentences(self, sentences: list[str]) -> list[str]:
        total = len(sentences)
        df: dict[str, int] = {}
        for sentence in sentences:
            for word in set(text_utils.content_words(sentence)):
                df[word] = df.get(word, 0) + 1
        idf = {word: (total / (1 + count)) for word, count in df.items()}
        scored: list[tuple[float, int, str]] = []
        for index, sentence in enumerate(sentences):
            words = text_utils.content_words(sentence)
            if not words:
                continue
            weight = sum(idf.get(word, 0.5) for word in words) / (len(words) ** 0.55)
            position_bonus = 0.22 if index < max(1, total // 5) else 0.0
            length_penalty = 0.75 if len(sentence) > 320 else 1.0
            keyword_bonus = 0.15 if re.search(r"(است|هستند|نام دارد|گفته می‌شود)", sentence) else 0.0
            scored.append(((weight + position_bonus + keyword_bonus) * length_penalty, index, sentence))
        scored.sort(reverse=True)
        return [sentence for _, _, sentence in scored]

    def _select(self, sentences: list[str], count: int) -> list[str]:
        ranked = self._score_sentences(sentences)
        chosen: list[str] = []
        segments = max(1, min(count, len(sentences)))
        size = len(sentences) / segments
        for segment in range(segments):
            low, high = int(segment * size), int((segment + 1) * size)
            bucket = sentences[low:high]
            for candidate in ranked:
                if candidate in bucket and all(text_utils.jaccard(candidate, other) < 0.62 for other in chosen):
                    chosen.append(candidate)
                    break
        for candidate in ranked:
            if len(chosen) >= count:
                break
            if candidate not in chosen and all(text_utils.jaccard(candidate, other) < 0.62 for other in chosen):
                chosen.append(candidate)
        order = {sentence: index for index, sentence in enumerate(sentences)}
        return sorted(chosen[:count], key=lambda s: order.get(s, 0))

    def _summary(self, user: str) -> str:
        raw = self._context_of(user)
        sentences = text_utils.clean_sentences(raw)
        if not sentences:
            return "\n\n## خلاصه\nمتنی برای خلاصه‌سازی پیدا نشد. مطمئن شوید PDF متن قابل انتخاب دارد."

        detail = "medium"
        if "[LEVEL]" in user:
            candidate = user.split("[LEVEL]", 1)[1].split("[", 1)[0].strip()
            if candidate in ("short", "medium", "detailed"):
                detail = candidate
        count = {"short": 3, "medium": 5, "detailed": 8}[detail]

        main = self._select(sentences, count)
        definitions = self._definitions(sentences)

        covered = " ".join(main)
        for term, _, source in definitions:
            if term in covered or source in main:
                continue
            if len(main) < count:
                main.append(source)
            else:
                main[-1] = source
            covered = " ".join(main)
        order = {sentence: index for index, sentence in enumerate(sentences)}
        main = sorted(set(main), key=lambda s: order.get(s, 0))[:count]
        terms = self._terms(sentences, limit=8)

        lines = [self.BANNER, "## خلاصه"]
        lines += [f"- {text_utils.truncate(s, 260)}" for s in main]
        if definitions:
            lines += ["", "## مفاهیم کلیدی"]
            for term, definition, _ in definitions[: max(4, count)]:
                lines.append(f"- **{term}**: {text_utils.truncate(definition, 150)}")
        else:
            lines += ["", "## مفاهیم پرتکرار"]
            lines += [f"- {term}" for term in terms[:6]] or ["- مفهومی پیدا نشد."]
        return "\n".join(lines)

    def _answer(self, user: str) -> str:
        question = user
        if "[QUESTION]" in user:
            question = user.split("[QUESTION]", 1)[1].split("[", 1)[0]
        context = self._context_of(user)

        q_tokens = text_utils.token_set(question)
        if "[TERMS]" in user:
            terms_block = user.split("[TERMS]", 1)[1].split("[", 1)[0]
            q_tokens |= text_utils.token_set(terms_block)
        sentences = text_utils.clean_sentences(context) or text_utils.split_sentences(context)
        ranked = sorted(
            sentences,
            key=lambda s: len(q_tokens & text_utils.token_set(s)),
            reverse=True,
        )
        best = [s for s in ranked[:3] if q_tokens & text_utils.token_set(s)]

        if not best:
            nearest = sentences[:1] or ([context[:300]] if context else [])
            if not nearest:
                return "این مطلب در جزوه پیدا نشد."
            return (
                "نزدیک‌ترین بخش جزوه به پرسش شما این است:\n"
                + "\n".join(f"- {s}" for s in nearest)
                + "\n\n(حالت دمو: پاسخ نقل مستقیم از متن جزوه است.)"
            )

        return (
            "بر اساس متن جزوه:\n"
            + "\n".join(f"- {s}" for s in best)
            + "\n\n(حالت دمو: پاسخ نقل مستقیم از متن جزوه است.)"
        )

    def _choose_distractors(self, correct: str, pool: list[str], count: int = 3) -> list[str]:
        target_len = len(correct)
        others = [item for item in pool if item != correct and text_utils.jaccard(item, correct) < 0.5]
        others.sort(key=lambda item: abs(len(item) - target_len))
        return others[:count]

    def _quiz(self, user: str) -> str:
        context = self._context_of(user)
        count = 5
        if "[COUNT]" in user:
            try:
                count = int(user.split("[COUNT]", 1)[1].split("[DIFFICULTY]", 1)[0].strip())
            except ValueError:
                count = 5

        sentences = text_utils.clean_sentences(context)
        if len(sentences) < 4:
            return json.dumps({"questions": []}, ensure_ascii=False)

        definitions = self._definitions(sentences)
        terms = self._terms(sentences, limit=80)
        rng = random.Random(7)
        questions: list[dict] = []
        used_terms: set[str] = set()

        def build(question: str, correct: str, distractors: list[str], explanation: str) -> dict:
            options = [correct, *distractors]
            rng.shuffle(options)
            return {
                "question": question,
                "options": options,
                "correct_index": options.index(correct),
                "explanation": explanation,
            }

        if len(definitions) >= 4:
            definition_pool = [d[1] for d in definitions]
            for term, definition, source in definitions:
                if len(questions) >= count:
                    break
                distractors = self._choose_distractors(definition, definition_pool)
                if len(distractors) < 3:
                    continue
                used_terms.add(text_utils.normalize(term).lower())
                questions.append(
                    build(
                        f"بر اساس جزوه، تعریف «{term}» کدام است؟",
                        definition,
                        distractors,
                        f"این تعریف از این جملهٔ جزوه گرفته شده است: {text_utils.truncate(source, 120)}",
                    )
                )

        for sentence in sentences:
            if len(questions) >= count:
                break
            GENERIC = {"عمل", "کار", "مرتبه", "ساختار", "سیاست", "نوع", "حالت", "شکل", "مقدار", "داده"}
            candidates = [w for w in text_utils.content_words(sentence)
                          if w not in used_terms and len(w) >= 4 and w not in GENERIC]
            if len(candidates) < 1:
                continue
            df: dict[str, int] = {}
            for other in sentences:
                for word in set(text_utils.content_words(other)):
                    df[word] = df.get(word, 0) + 1
            candidates.sort(key=lambda w: (df.get(w, 0), len(w)), reverse=True)
            answer = candidates[0]
            distractors = self._choose_distractors(answer, [w for w in terms if w not in candidates[:5]], 3)
            if len(distractors) < 3:
                continue
            masked = re.sub(re.escape(answer), "_____", sentence, count=1)
            if "_____" not in masked:
                continue
            used_terms.add(answer)
            questions.append(
                build(
                    f"جای خالی را با گزینهٔ درست کامل کنید: «{text_utils.truncate(masked, 240)}»",
                    answer,
                    distractors,
                    f"متن اصلی جزوه: {text_utils.truncate(sentence, 140)}",
                )
            )

        if not questions:
            pool = [text_utils.truncate(s, 90) for s in sentences]
            for index in range(min(count, len(pool) - 3)):
                correct = pool[index]
                questions.append(
                    build(
                        "کدام گزینه با متن جزوه مطابقت دارد؟",
                        correct,
                        pool[index + 1: index + 4],
                        "این گزینه عیناً از متن جزوه است.",
                    )
                )
        return json.dumps({"questions": questions}, ensure_ascii=False)

    def _flashcards(self, user: str) -> str:
        context = self._context_of(user)
        sentences = text_utils.clean_sentences(context)
        count = 6
        if "[COUNT]" in user:
            try:
                count = int(user.split("[COUNT]", 1)[1].split("[", 1)[0].strip())
            except ValueError:
                count = 6

        cards: list[dict] = []
        seen: set[str] = set()
        for term, definition, _ in self._definitions(sentences):
            key = text_utils.normalize(term).lower()
            if key in seen:
                continue
            seen.add(key)
            cards.append({"front": f"{term} چیست؟", "back": text_utils.truncate(definition, 300)})
            if len(cards) >= count:
                return json.dumps({"flashcards": cards}, ensure_ascii=False)

        df: dict[str, int] = {}
        for sentence in sentences:
            for word in set(text_utils.content_words(sentence)):
                df[word] = df.get(word, 0) + 1
        ranked_sentences = sorted(
            sentences,
            key=lambda s: sum(df.get(w, 0) for w in text_utils.content_words(s)),
            reverse=True,
        )
        for sentence in ranked_sentences:
            if len(cards) >= count:
                break
            words = [w for w in text_utils.content_words(sentence) if w not in seen and len(w) >= 3]
            if not words:
                continue
            term = sorted(words, key=lambda w: (df.get(w, 0), len(w)), reverse=True)[0]
            seen.add(term)
            masked = re.sub(re.escape(term), "_____", sentence, count=1)
            if "_____" in masked and len(masked) <= 280:
                cards.append(
                    {"front": f"جای خالی را پر کنید: «{text_utils.truncate(masked, 240)}»",
                     "back": term}
                )
            else:
                cards.append(
                    {"front": f"{term} چیست؟", "back": text_utils.truncate(sentence, 300)}
                )
        return json.dumps({"flashcards": cards}, ensure_ascii=False)

# ---------------------------------------------------------------- Gemini
class GeminiProvider:

    name = "gemini"
    REST_URL_TEMPLATE = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self) -> None:
        if not settings.ai_api_key:
            raise AIError("کلید API تنظیم نشده است. مقدار AI_API_KEY را در فایل .env بگذارید.")
        self._sdk = None
        if (settings.ai_proxy or "").strip():
            return
        try:
            from google import genai
        except ImportError:
            self._sdk = None
        else:
            self._sdk = genai.Client(api_key=settings.ai_api_key)

    def complete(self, task: str, system: str, user: str) -> str:
        if self._sdk is not None:
            return self._complete_sdk(task, system, user)
        return self._complete_rest(task, system, user)

    def _complete_sdk(self, task: str, system: str, user: str) -> str:
        from google.genai import types

        try:
            response = self._sdk.models.generate_content(
                model=settings.ai_model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=0.3,
                    max_output_tokens=_budget(task),
                ),
            )
        except Exception as exc:
            raise AIError(f"درخواست به Gemini ناموفق بود: {exc}") from exc
        text = (response.text or "").strip()
        if not text:
            raise AIError("پاسخ خالی از مدل دریافت شد. دوباره تلاش کنید.")
        return text

    def _complete_rest(self, task: str, system: str, user: str) -> str:
        import time

        import httpx

        url = self.REST_URL_TEMPLATE.format(model=settings.ai_model)
        payload = {
            "system_instruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": _budget(task)},
        }
        headers = {"x-goog-api-key": settings.ai_api_key, "Content-Type": "application/json"}

        for attempt in range(2):
            try:
                with build_http_client(settings.ai_timeout_seconds) as client:
                    response = client.post(url, json=payload, headers=headers)
            except Exception as exc:
                if is_network_error(exc):
                    raise network_error(exc) from exc
                raise AIError(f"درخواست به Gemini ناموفق بود: {exc}") from exc
            if response.status_code == 429 and attempt == 0:
                time.sleep(1.5)
                continue
            if response.status_code >= 400:
                raise AIError(_explain_status(response.status_code, response.text))
            break

        try:
            data = response.json()
            parts = data["candidates"][0]["content"]["parts"]
        except (ValueError, KeyError, IndexError) as exc:
            raise AIError("قالب پاسخ Gemini قابل خواندن نبود.") from exc

        text = "".join(part.get("text", "") for part in parts).strip()
        if not text:
            raise AIError("پاسخ خالی از مدل دریافت شد. دوباره تلاش کنید.")
        return text

# ---------------------------------------------------------------- OpenAI-compatible
class OpenAICompatProvider:

    name = "openai_compat"

    def __init__(self) -> None:
        if not settings.ai_api_key:
            raise AIError("کلید API تنظیم نشده است. مقدار AI_API_KEY را در فایل .env بگذارید.")
        self._url = settings.ai_base_url.rstrip("/") + "/chat/completions"

    def complete(self, task: str, system: str, user: str) -> str:
        import time

        import httpx

        payload = {
            "model": settings.ai_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.3,
            "max_tokens": _budget(task),
        }
        headers = {"Authorization": f"Bearer {settings.ai_api_key}"}

        for attempt in range(2):
            try:
                with build_http_client(settings.ai_timeout_seconds) as client:
                    resp = client.post(self._url, json=payload, headers=headers)
            except Exception as exc:
                if is_network_error(exc):
                    raise network_error(exc) from exc
                raise AIError(f"درخواست به سرویس هوش مصنوعی ناموفق بود: {exc}") from exc
            if resp.status_code == 429 and attempt == 0:
                time.sleep(1.5)
                continue
            if resp.status_code >= 400:
                raise AIError(_explain_status(resp.status_code, resp.text))
            break

        try:
            return resp.json()["choices"][0]["message"]["content"].strip()
        except (ValueError, KeyError, IndexError) as exc:
            raise AIError("قالب پاسخ سرویس هوش مصنوعی قابل خواندن نبود.") from exc

_PROVIDERS = {
    "mock": MockProvider,
    "gemini": GeminiProvider,
    "openai_compat": OpenAICompatProvider,
}

_instance: AIProvider | None = None

def get_provider() -> AIProvider:
    global _instance
    if _instance is None:
        key = settings.ai_provider.lower().strip()
        provider_cls = _PROVIDERS.get(key)
        if provider_cls is None:
            raise AIError(
                f"AI_PROVIDER نامعتبر است: {key}. گزینه‌های مجاز: {', '.join(_PROVIDERS)}"
            )
        _instance = provider_cls()
    return _instance

def current_provider_name() -> str:
    if _instance is not None:
        return _instance.name
    return settings.ai_provider

def reset_provider() -> None:
    global _instance
    _instance = None

GEMINI_HOST = "generativelanguage.googleapis.com"

def describe_engine() -> dict:
    provider = (settings.ai_provider or "mock").strip().lower()
    base = (settings.ai_base_url or "").lower()

    has_key = bool((settings.ai_api_key or "").strip())

    if provider == "gemini" or (provider == "openai_compat" and GEMINI_HOST in base):
        return {
            "key": "gemini",
            "label": "Gemini",
            "model": settings.ai_model,
            "demo": False,
            "key_configured": has_key,
            "proxy": bool((settings.ai_proxy or "").strip()),
            "fallback": settings.ai_fallback_to_mock,
        }
    if provider == "openai_compat":
        return {
            "key": "openai_compat",
            "label": "مدل زبانی سازگار با OpenAI",
            "model": settings.ai_model,
            "demo": False,
            "key_configured": has_key,
            "proxy": bool((settings.ai_proxy or "").strip()),
            "fallback": settings.ai_fallback_to_mock,
        }
    return {
        "key": "mock",
        "label": "حالت دمو (بدون مدل زبانی)",
        "model": "—",
        "demo": True,
        "key_configured": False,
        "proxy": bool((settings.ai_proxy or "").strip()),
        "fallback": settings.ai_fallback_to_mock,
    }

_fallback_state = threading.local()

def complete(task: str, system: str, user: str) -> str:
    """Call the configured engine; fall back to the local demo engine on failure."""
    provider = get_provider()
    _fallback_state.info = None
    try:
        return provider.complete(task, system, user)
    except AIError as exc:
        if provider.name == "mock" or not settings.ai_fallback_to_mock:
            raise
        logger.warning("ai fallback to demo engine: %s", exc)
        _fallback_state.info = {
            "task": task,
            "reason": str(exc).splitlines()[0],
        }
        return MockProvider().complete(task, system, user)

def last_fallback() -> dict | None:
    return getattr(_fallback_state, "info", None)

def take_fallback() -> dict | None:
    info = getattr(_fallback_state, "info", None)
    _fallback_state.info = None
    return info
