# Hivatalos Python alap image (a "slim" változat kisebb)
FROM python:3.12-slim

# A Python ne írjon .pyc fájlokat, és ne pufferelje a kimenetet.
# Puffer nélkül a logok rögtön megjelennek a kubectl logs kimenetében.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_MODE=server

WORKDIR /app

# Először csak a függőségek jönnek, így a Docker ezt a réteget cache-eli
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Utána a forráskód
COPY app.py .

# Ne rootként fusson az alkalmazás
RUN useradd -u 10001 appuser
USER appuser

EXPOSE 5000

CMD ["python", "app.py"]
