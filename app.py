import uvicorn
from app.main import app

# ZeroGPU initialization hook
try:
    import spaces
    @spaces.GPU
    def init_gpu():
        return True
    init_gpu()
except Exception:
    pass

if __name__ == "__main__":
    try:
        from scripts import seed_data
        seed_data.seed()
    except Exception as e:
        print(f"Seed note: {e}")

    uvicorn.run(app, host="0.0.0.0", port=7860)