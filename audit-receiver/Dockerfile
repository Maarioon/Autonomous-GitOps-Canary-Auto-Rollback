FROM python:3.12-slim

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY gitops_audit_receiver.py .

RUN useradd --system --no-create-home app
USER app
EXPOSE 8000
CMD ["uvicorn", "gitops_audit_receiver:app", "--host", "0.0.0.0", "--port", "8000"]
