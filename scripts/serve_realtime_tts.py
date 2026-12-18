"""Use one process; model-level fairness is owned by its single inference lane."""
import os

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("services.realtime_tts.main:app", host=os.environ.get("HOST", "0.0.0.0"),
                port=int(os.environ.get("PORT", "8002")), workers=1, access_log=False)
