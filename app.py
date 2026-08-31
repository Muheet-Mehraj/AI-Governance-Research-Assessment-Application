import uvicorn
import runpy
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

@app.on_event("startup")
def run_startup_seed():
    try:
        print("Executing seed_data script...")
        runpy.run_module("scripts.seed_data", run_name="__main__")
        print("Seed completed successfully.")
    except Exception as e:
        print(f"Seed startup notice: {e}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)