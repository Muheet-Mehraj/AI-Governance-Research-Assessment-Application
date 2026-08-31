import uvicorn
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.main import app

# ZeroGPU hook
try:
    import spaces
    @spaces.GPU
    def init_gpu():
        return True
    init_gpu()
except Exception:
    pass

# Auto-seed database during container startup
@app.on_event("startup")
def run_startup_seed():
    try:
        from scripts.seed_data import seed
        seed()
    except Exception as e:
        print(f"Startup seed notice: {e}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)