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
def run_startup_seed():
    try:
        import runpy
        print("Starting knowledge base & vector database seeding...")
        runpy.run_module("scripts.seed_data", run_name="__main__")
        print("Knowledge base and FAISS vector index seeded successfully.")
    except Exception as e:
        print(f"Startup seed error: {e}")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860)