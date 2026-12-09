"""Start SmartNutri on loopback only; remote TLS termination is not configured."""

import uvicorn


if __name__ == "__main__":
    uvicorn.run(
        "backend.api.main:app",
        host="127.0.0.1",
        port=8000,
        ws_max_size=1_048_576,
        log_level="info",
    )
