import uvicorn
from app.main import app
from scripts.seed_data import seed

# ZeroGPU hook
try:
    import spaces
    @spaces.GPU
    def init_gpu():
        return True
    init_gpu()
except Exception:
    pass

# Run seed immediately on import / startup
try:
    seed()
except Exception as e:
    print(f"Immediate seed error: {e}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)