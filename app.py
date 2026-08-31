import uvicorn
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
def startup_event():
    try:
        from scripts.seed_data import run
        run()
    except Exception as e:
        print(f"Seeding notice: {e}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)