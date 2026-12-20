FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --system --uid 10001 --create-home bharat
COPY --chown=bharat:bharat . .
RUN mkdir -p .state .cache && chown bharat:bharat .state .cache
USER 10001
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=8s --start-period=40s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:3000/health',timeout=5)"
CMD ["python","-m","uvicorn","main:app","--host","0.0.0.0","--port","3000"]
