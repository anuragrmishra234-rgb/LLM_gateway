# ── Base image ──────────────────────────────────────────────────────────────
# python:3.12-slim is ~50 MB vs ~1 GB for the full image.
# "slim" has no compiler, which is fine because all our deps are pure Python.
FROM python:3.12-slim

# Set working directory inside the container
WORKDIR /app

# ── Install dependencies ─────────────────────────────────────────────────────
# Copy ONLY requirements first so Docker can cache this layer.
# If requirements.txt doesn't change, this layer is reused even if code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Copy source ──────────────────────────────────────────────────────────────
# This layer changes on every code change, but that's after the slow pip layer.
COPY . .

# ── Run ─────────────────────────────────────────────────────────────────────
# --reload: uvicorn restarts when a .py file changes (needs the volume mount)
# --host 0.0.0.0: listen on all interfaces inside the container
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
