FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 REGISTER_DATA=/data
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY manage.py docker-start.sh ./
COPY app app
COPY samples/legacy_projects.xlsx samples/
# The app runs without administrator rights and can write only to /data.
RUN useradd --uid 1000 register && mkdir /data && chown register /data && chmod -R a+rX /srv
USER register
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=15s --start-period=20s CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/healthz', timeout=4)"]
CMD ["sh", "docker-start.sh"]
