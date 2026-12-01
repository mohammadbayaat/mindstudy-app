from fastapi.templating import Jinja2Templates

from config import BASE_DIR, ENV_FILE, settings
from services import ai_service, jalali, text_utils

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
templates.env.globals["app_name"] = "MindStudy"
templates.env.globals["ai_provider"] = settings.ai_provider
templates.env.globals["ai_engine"] = ai_service.describe_engine()
templates.env.globals["max_upload_mb"] = settings.max_upload_mb

templates.env.filters["jdate"] = lambda value: jalali.format_jalali(value)
templates.env.filters["jdate_long"] = lambda value: jalali.format_jalali(value, "long")
templates.env.filters["jdate_weekday"] = lambda value: jalali.format_jalali(value, "with_weekday")
templates.env.filters["jdate_short"] = lambda value: jalali.format_jalali(value, "short")
templates.env.filters["jdatetime"] = lambda value: jalali.format_jalali_datetime(value)
templates.env.filters["fa_digits"] = jalali.to_fa_digits
templates.env.filters["hl"] = text_utils.highlight_parts
templates.env.globals["env_present"] = ENV_FILE.exists()
