# Dockerfile for FastAPI backend
# Use slim Python image for small size
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install dependencies
COPY backend/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend source code
COPY backend/ ./

# Expose port (Vercel expects 8080 for Docker functions)
EXPOSE 8080

# Command to run the FastAPI app with uvicorn
# Vercel sets PORT env var, default to 8080
ENV PORT=8080
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "${PORT}" ]
