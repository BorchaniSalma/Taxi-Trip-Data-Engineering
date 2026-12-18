FROM python:3.11-slim

# Set work directory
WORKDIR /app

# Copy requirements.txt
COPY requirements.txt .

# Install dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY apache_beam_pipeline /app/apache_beam_pipeline

# The dataset is not baked into the image: docker-compose.yml mounts the
# host's data/ folder at /app/data (see scripts/download_data.sh).

# Create the index (waits until Elasticsearch is up), then run the pipeline
CMD ["sh", "-c", "python apache_beam_pipeline/create_index.py && python apache_beam_pipeline/pipeline.py"]
