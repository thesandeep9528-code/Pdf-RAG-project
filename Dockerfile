# Dockerfile for Streamlit app
FROM python:3.10-slim

# Set working directory
WORKDIR /app

# Copy only the needed parts
COPY pdf-chatbot-rag/requirements.txt ./pdf-chatbot-rag/requirements.txt
COPY pdf-chatbot-rag/ ./pdf-chatbot-rag/
COPY .env ./.env

# Install dependencies
RUN pip install --no-cache-dir -r pdf-chatbot-rag/requirements.txt

# Expose the port Vercel assigns via $PORT
EXPOSE $PORT

# Run Streamlit
CMD ["sh", "-c", "streamlit run pdf-chatbot-rag/app.py --server.port $PORT --server.enableCORS false"]
