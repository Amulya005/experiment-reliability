FROM python:3.12-slim
WORKDIR /app
COPY requirements-core.txt ./requirements-core.txt
COPY backend/requirements.txt ./backend-requirements.txt
RUN pip install --no-cache-dir -r requirements-core.txt -r backend-requirements.txt
COPY src ./src
COPY backend/app ./backend/app
EXPOSE 8000
CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
