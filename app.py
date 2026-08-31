import uvicorn
import runpy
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

# Execute the seed script synchronously on startup
try:
    print("Executing database seed...")
    runpy.run_module("scripts.seed_data", run_name="__main__")
    print("Database seed completed successfully.")
except Exception as e:
    print(f"Seed execution warning: {e}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)