from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError


async def validation_errors(request, exception):
    errors = [dict(error) for error in exception.errors()]
    for error in errors:
        path = error.get("loc", ())
        if len(path) < 2 or path[1] != "pronunciations":
            continue
        if error.get("msg") != "Value error, Write the pronunciation in the same language as the original word":
            continue
        entry = error.get("input")
        word = entry.get("word", "") if isinstance(entry, dict) else ""
        if isinstance(word, str) and any("\u0c00" <= char <= "\u0c7f" and char.isalpha() for char in word):
            error["msg"] = (
                "Use Telugu spelling or a matching Latin phonetic hint for a Telugu word. "
                "For mixed Telugu and English, use separate word rules so English stays in English."
            )
        else:
            error["msg"] = "Use English spelling for an English word's pronunciation, for example UPI = U P I"
    return await request_validation_exception_handler(request, RequestValidationError(errors))
