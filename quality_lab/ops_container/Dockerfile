# Synthetic laboratory image only. Not an institutional release.
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY quality_lab/ops_container/requirements.txt /app/requirements.txt
RUN python -m pip install --no-cache-dir --no-deps -r /app/requirements.txt && python -m pip check
COPY quality_lab/*.py /app/quality_lab/
COPY qeu_monitoring.py /app/
RUN mkdir -p /lab/authority /lab/source /lab/auth-rpc /lab/feed-rpc /lab/gateway /lab/client /lab/run /lab/vault /lab/anchor /lab/recovery-keys && chown -R 10001:10001 /lab
USER 10001:10001
ENTRYPOINT ["python","-m","quality_lab.core_ops_lab"]
