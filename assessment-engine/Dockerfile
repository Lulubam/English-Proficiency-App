FROM python:3.9-slim

WORKDIR /app

# Install system dependencies (Java + other tools)
RUN apt-get update && \
    apt-get install -y openjdk-21-jre-headless wget && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*


COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Set NLTK data path to a persistent location
ENV NLTK_DATA=/app/nltk_data

# Download all required NLTK data
RUN python -m nltk.downloader -d $NLTK_DATA punkt stopwords punkt_tab


COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]